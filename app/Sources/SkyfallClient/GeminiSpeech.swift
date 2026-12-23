import Foundation
import AVFoundation

/// Google receives only the reply. No microphone audio, images or session history.
public final class GeminiSpeech: NSObject, SpeechEngine, AVAudioPlayerDelegate {
    public let name = "gemini"
    public static let voices = ["Sulafat", "Kore", "Aoede", "Zephyr"]
    private let key: String
    private let voice: String
    private let rate: Float
    private var queue = [String]()
    private var streamPlayer: VoicePlayer?
    private var player: AVAudioPlayer?
    private var task: Task<Void, Never>?
    private var generation = UUID()
    private let echoLock = NSLock()
    // Let synthesis overlap recognition, but avoid playing over the next request.
    private var waitUntil: TimeInterval = 0
    func observeLiveAudio(_ pcm: Data) {
        let loud = pcm.withUnsafeBytes { bytes in
            bytes.bindMemory(to: Int16.self).filter { $0.magnitude > 350 }.count
        }
        if loud >= max(4, pcm.count / 80) {
            echoLock.withLock { waitUntil = ProcessInfo.processInfo.systemUptime + 0.65 }
        }
    }
    var waitingForPause: Bool {
        echoLock.withLock { ProcessInfo.processInfo.systemUptime < waitUntil }
    }
    private var quietUntil: TimeInterval = 0
    public var suppressMic: Bool { echoLock.withLock { ProcessInfo.processInfo.systemUptime < quietUntil } }
    private func quiet(for seconds: TimeInterval) {
        echoLock.withLock { quietUntil = ProcessInfo.processInfo.systemUptime + seconds }
    }
    public var onStatus: ((String) -> Void)?

    public init(key: String, voice: String?, rate: Double) {
        self.key = key
        self.voice = voice.flatMap { Self.voices.contains($0) ? $0 : nil } ?? "Sulafat"
        self.rate = Float(pow(2, min(1, max(0,rate)) - 0.5))
    }

    static func request(_ text: String, voice: String, key: String, legacy: Bool) throws -> URLRequest {
        let route = legacy ? "models/gemini-3.1-flash-tts-preview:generateContent" : "interactions"
        var request = URLRequest(url: URL(string:"https://generativelanguage.googleapis.com/v1beta/"+route)!)
        request.httpMethod = "POST"
        request.timeoutInterval = 18
        request.setValue(key, forHTTPHeaderField: "x-goog-api-key")
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        let body: [String:Any]
        if legacy {
            body = ["contents":[["parts":[["text":"Read this aloud clearly and warmly, verbatim.\n"+text]]]],
                    "generationConfig":["responseModalities":["AUDIO"],"speechConfig":["voiceConfig":["prebuiltVoiceConfig":["voiceName":voice]]]]]
        } else {
            let part:[String:Any] = ["type":"text","text":text,"annotations":[["type":"speech_metadata","style":"Warm, clear, natural conversational speech with a steady pace."]]]
            body = ["model":"gemini-3.8-flash-tts","store":false,"input":[["type":"user_input","content":[part]]],
                    "response_format":["type":"audio"],"generation_config":["speech_config":[["voice":voice]]]]
        }
        request.httpBody = try JSONSerialization.data(withJSONObject: body)
        return request
    }

    static func audio(_ response: Data) throws -> Data {
        guard let obj = try JSONSerialization.jsonObject(with:response) as? [String:Any] else { throw URLError(.cannotDecodeContentData) }
        let steps = obj["steps"] as? [[String:Any]] ?? []
        var parts = steps.filter { $0["type"] as? String == "model_output" }.flatMap { $0["content"] as? [[String:Any]] ?? [] }.filter { $0["type"] as? String == "audio" }
        if let candidates = obj["candidates"] as? [[String:Any]], let content = candidates.first?["content"] as? [String:Any],
           let values = content["parts"] as? [[String:Any]] {
            parts = values.compactMap { $0["inlineData"] as? [String:Any] }
        }
        var pcm = ReplyBuffer()
        pcm.rate = 24000
        for part in parts {
            guard let data = part["data"] as? String, let bytes = Data(base64Encoded:data), !bytes.isEmpty else { throw URLError(.cannotDecodeContentData) }
            if bytes.starts(with: Data("RIFF".utf8)) && parts.count == 1 { return bytes }
            guard bytes.count % 2 == 0, pcm.samples.count + bytes.count < 24000000 else { throw URLError(.dataLengthExceedsMaximum) }
            pcm.samples.append(bytes)
        }
        guard let wav = pcm.wav() else { throw URLError(.cannotDecodeContentData) }
        return wav
    }

    static func retryable(_ code: Int) -> Bool {
        [404,405,408,429,500,502,503,504].contains(code)
    }

    /// Google shuts the preview voice down on 30 January 2027. Once it says the
    /// model is gone, go straight to its successor instead of asking twice per reply.
    static func gone(_ code: Int) -> Bool { code == 404 || code == 410 }
    @MainActor private static var previewGone = false

    private static func synthesize(_ text:String, voice:String, key:String) async throws -> Data {
        let session = URLSession(configuration:.ephemeral)
        defer { session.invalidateAndCancel() }
        for legacy in await previewGone ? [false] : [true,false] {
            try Task.checkCancellation()
            let req = try request(text,voice:voice,key:key,legacy:legacy)
            let (data,reply) = try await session.data(for:req)
            let code = (reply as? HTTPURLResponse)?.statusCode ?? 0
            if legacy && gone(code) { await MainActor.run { previewGone = true } }
            if legacy && (Self.retryable(code) || gone(code)) { continue }
            guard code == 200 else { throw OpenAISpeech.FetchError.status(code) }
            do { return try audio(data) }
            catch {
                // A successful HTTP response can still contain no audio.
                guard legacy, let json = try? JSONSerialization.jsonObject(with: data) as? [String:Any],
                      let first = (json["candidates"] as? [[String:Any]])?.first,
                      ["STOP", "OTHER"].contains(first["finishReason"] as? String ?? "") else { throw error }
            }
        }
        throw URLError(.badServerResponse)
    }

    static func streamPCM(_ line: String) throws -> Data? {
        guard line.hasPrefix("data:") else { return nil }
        let data = Data(line.dropFirst(5).utf8)
        guard let json = try JSONSerialization.jsonObject(with:data) as? [String:Any],
              json["error"] == nil else { throw URLError(.badServerResponse) }
        guard let candidate = (json["candidates"] as? [[String:Any]])?.first,
              let content = candidate["content"] as? [String:Any],
              let parts = content["parts"] as? [[String:Any]] else { return nil }
        var pcm = Data()
        for part in parts {
            guard let audio = part["inlineData"] as? [String:Any] else { continue }
            guard let encoded = audio["data"] as? String, let bytes = Data(base64Encoded:encoded),
                  bytes.count % 2 == 0, !bytes.starts(with: Data("RIFF".utf8)) else {
                throw URLError(.cannotDecodeContentData)
            }
            pcm.append(bytes)
        }
        return pcm.isEmpty ? nil : pcm
    }

    @MainActor private func stream(_ text: String, id: UUID) async throws {
        guard !Self.previewGone else { throw URLError(.resourceUnavailable) }
        var req = try Self.request(text,voice:voice,key:key,legacy:true)
        req.url = URL(string:"https://generativelanguage.googleapis.com/v1beta/models/gemini-3.1-flash-tts-preview:streamGenerateContent?alt=sse")
        let session = URLSession(configuration:.ephemeral)
        defer { session.invalidateAndCancel() }
        let (events,response) = try await session.bytes(for:req)
        let code = (response as? HTTPURLResponse)?.statusCode ?? 0
        if Self.gone(code) { Self.previewGone = true }
        guard code == 200 else { throw URLError(.badServerResponse) }
        var pending = Data()
        var end = 0.0
        var count = 0
        func play() async throws {
            guard !pending.isEmpty else { return }
            if streamPlayer == nil {
                let deadline = ProcessInfo.processInfo.systemUptime + 1.2
                while waitingForPause && ProcessInfo.processInfo.systemUptime < deadline {
                    try await Task.sleep(nanoseconds:40_000_000)
                }
                guard !waitingForPause else { throw CancellationError() }
                let output = VoicePlayer()
                output.playbackRate = rate
                streamPlayer = output
            }
            guard generation == id, !Task.isCancelled, let output = streamPlayer else { throw CancellationError() }
            let now = ProcessInfo.processInfo.systemUptime
            end = max(now, end) + Double(pending.count) / (48000 * Double(rate))
            quiet(for:end - now + 0.3)
            let first = !output.started
            output.play(pending)
            guard output.started else { throw URLError(.cannotDecodeContentData) }
            if first { onStatus?("Playing Gemini · " + voice) }
            pending.removeAll(keepingCapacity:true)
        }
        for try await line in events.lines {
            try Task.checkCancellation()
            guard generation == id else { throw CancellationError() }
            guard let pcm = try Self.streamPCM(line) else { continue }
            count += pcm.count
            guard count < 24000000 else { throw URLError(.dataLengthExceedsMaximum) }
            pending.append(pcm)
            if pending.count >= (streamPlayer == nil ? 9600 : 3840) { try await play() }
        }
        guard count > 0 else { throw URLError(.cannotDecodeContentData) }
        try await play()
        while ProcessInfo.processInfo.systemUptime < end + 0.25 {
            try await Task.sleep(nanoseconds:40_000_000)
        }
    }

    public func speak(_ text: String) {
        let clean = text.trimmingCharacters(in:.whitespacesAndNewlines)
        guard !clean.isEmpty else { return }
        queue.append(String(clean.prefix(4000)))
        next()
    }
    private func next() {
        guard task == nil, player == nil, !queue.isEmpty else { return }
        let text = queue.removeFirst(), id = generation
        onStatus?("Preparing Gemini · " + voice)
        task = Task { @MainActor [weak self, key, voice] in
            do {
                guard let engine = self, engine.generation == id else { return }
                do {
                    try await engine.stream(text, id:id)
                    guard engine.generation == id else { return }
                    engine.streamPlayer?.stop()
                    engine.streamPlayer = nil
                    engine.task = nil
                    engine.onStatus?("Gemini · " + voice)
                    engine.next()
                    return
                } catch {
                    guard engine.generation == id, !Task.isCancelled else { return }
                    // Never replay an answer that has already started.
                    if engine.streamPlayer != nil || error is CancellationError {
                        engine.streamPlayer?.stop()
                        engine.streamPlayer = nil
                        engine.task = nil
                        engine.onStatus?(error is CancellationError ? "Listening · reply shown on screen" : "Playback interrupted")
                        engine.next()
                        return
                    }
                }
                let bytes = try await Self.synthesize(text,voice:voice,key:key)
                guard let self, self.generation == id, !Task.isCancelled else { return }
                let deadline = ProcessInfo.processInfo.systemUptime + 1.2
                while self.waitingForPause && ProcessInfo.processInfo.systemUptime < deadline {
                    try await Task.sleep(nanoseconds: 40_000_000)
                }
                guard self.generation == id, !Task.isCancelled else { return }
                let audio = try AVAudioPlayer(data:bytes)
                audio.delegate = self
                audio.enableRate = true
                audio.rate = self.rate
                self.player = audio
                self.quiet(for: audio.duration / Double(self.rate) + 0.25)
                guard audio.play() else { throw URLError(.cannotDecodeContentData) }
                self.task = nil
                self.onStatus?("Playing Gemini · " + voice)
            } catch {
                guard let self, self.generation == id else { return }
                self.task = nil
                self.player = nil
                self.quiet(for: 0)
                self.onStatus?("Gemini voice unavailable · " + OpenAISpeech.describe(error))
                self.next()
            }
        }
    }
    public func audioPlayerDidFinishPlaying(_ audio:AVAudioPlayer, successfully flag:Bool) {
        guard player === audio else { return }
        player = nil
        quiet(for: 0.25)
        onStatus?(flag ? "Gemini · " + voice : "Playback interrupted")
        next()
    }
    public func stop() {
        generation = UUID()
        task?.cancel()
        task = nil
        streamPlayer?.stop()
        streamPlayer = nil
        player?.stop()
        quiet(for: 0)
        player = nil
        queue.removeAll()
    }
    deinit { task?.cancel() }
}
