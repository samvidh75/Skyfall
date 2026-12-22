import AVFoundation
import Foundation

/// Spoken replies: every `say` line is spoken as it arrives.
///
/// The default engine is the on-device voice (AVSpeechSynthesizer): no key,
/// no network. The optional cloud voice uses the OpenAI key the app already
/// keeps for the brain, streams PCM and starts playing on the first chunk.
/// It is off by default and falls back to the on-device voice without a key.
/// `stop()` silences either engine at once (talk shortcut, Esc).
public protocol SpeechEngine: AnyObject {
    var name: String { get }
    var suppressMic: Bool { get }
    /// Queue one line; lines play in order.
    func speak(_ text: String)
    /// Stop now and drop everything queued.
    func stop()
}

public extension SpeechEngine {
    var suppressMic: Bool { false }
}

/// What the user picked in Settings > Voice.
public struct SpeechSettings: Equatable, Sendable {
    public enum Engine: String, CaseIterable, Sendable {
        case gemini
        case system  // on-device, default
        case openai  // cloud, optional
    }

    /// Spoken replies are opt-in: off unless the user turned them on.
    public var enabled = false
    public var engine: Engine = .system
    /// On-device: an AVSpeechSynthesisVoice identifier (nil = the system
    /// voice for the user's language). Cloud: an OpenAI voice name.
    public var voice: String?
    /// 0...1, 0.5 is normal speed.
    public var rate: Double = 0.5

    public init(enabled: Bool = false, engine: Engine = .system, voice: String? = nil, rate: Double = 0.5) {
        self.enabled = enabled
        self.engine = engine
        self.voice = voice
        self.rate = rate
    }

    public static let cloudVoices = ["alloy", "ash", "coral", "echo", "fable", "nova", "onyx", "sage", "shimmer"]
}

public enum Speech {
    /// The engine for these settings, or nil when voice is off. The cloud
    /// voice needs an OpenAI key; without one the on-device voice speaks.
    public static func make(_ s: SpeechSettings, openAIKey: () -> String?, geminiKey: () -> String? = { nil }) -> SpeechEngine? {
        guard s.enabled else { return nil }
        if s.engine == .gemini {
            guard let key = geminiKey(), !key.isEmpty else { return nil }
            return GeminiSpeech(key:key, voice:s.voice, rate:s.rate)
        }
        let local = SystemSpeech(voice: s.engine == .system ? s.voice : nil, rate: s.rate)
        if s.engine == .openai, let key = openAIKey()?.trimmingCharacters(in: .whitespacesAndNewlines), !key.isEmpty {
            let voice = s.voice.flatMap { SpeechSettings.cloudVoices.contains($0) ? $0 : nil } ?? "alloy"
            return OpenAISpeech(key: key, voice: voice, rate: s.rate, fallback: local)
        }
        return local
    }
}

// MARK: - On-device

// Build one complete mono WAV in memory. No temporary recordings, and
// no dependency on the microphone's device or sample rate.
struct ReplyBuffer {
    var samples = Data()
    var rate = 0
    var valid = true
    mutating func append(_ pcm: AVAudioPCMBuffer) {
        let hz = Int(pcm.format.sampleRate)
        guard pcm.format.channelCount == 1, hz > 0, rate == 0 || rate == hz,
              samples.count < 16_000_000 else { valid = false; return }
        rate = hz
        let count = Int(pcm.frameLength)
        if let ch = pcm.int16ChannelData?[0] {
            samples.append(Data(bytes: ch, count: count * 2))
        } else if let ch = pcm.floatChannelData?[0] {
            var values = [Int16](repeating: 0, count: count)
            for i in 0..<count {
                values[i] = ch[i].isFinite ? Int16(max(-1, min(1, ch[i])) * 32767) : 0
            }
            values.withUnsafeBytes { samples.append(contentsOf: $0) }
        } else { valid = false }
    }
    func wav() -> Data? {
        guard valid, rate > 0, !samples.isEmpty else { return nil }
        var data = Data()
        func write<T: FixedWidthInteger>(_ v: T) {
            var value = v.littleEndian
            withUnsafeBytes(of: &value) { data.append(contentsOf: $0) }
        }
        data.append(contentsOf: "RIFF".utf8)
        write(UInt32(36 + samples.count))
        data.append(contentsOf: "WAVEfmt ".utf8)
        write(UInt32(16)); write(UInt16(1)); write(UInt16(1))
        write(UInt32(rate)); write(UInt32(rate * 2)); write(UInt16(2)); write(UInt16(16))
        data.append(contentsOf: "data".utf8)
        write(UInt32(samples.count))
        data.append(samples)
        return data
    }
}

public final class SystemSpeech: NSObject, SpeechEngine, AVAudioPlayerDelegate, AVSpeechSynthesizerDelegate {
    public let name = "system"
    private let echoLock = NSLock()
    private var echo = false
    public var suppressMic: Bool { echoLock.withLock { echo } }
    private var synth = AVSpeechSynthesizer()
    private var player: AVAudioPlayer?
    private var pending = [String]()
    private var active: UUID?
    private var fallback: AVSpeechUtterance?
    private var retried = false
    var renderedForTest: ((Data) -> Void)?

    let voice: AVSpeechSynthesisVoice?
    let rate: Float

    public init(voice: String? = nil, rate: Double = 0.5) {
        self.voice = voice.flatMap { AVSpeechSynthesisVoice(identifier: $0) }
        // AVSpeechUtterance's own scale: 0...1, default 0.5.
        let lo = Double(AVSpeechUtteranceMinimumSpeechRate), hi = Double(AVSpeechUtteranceMaximumSpeechRate)
        self.rate = Float(lo + (hi - lo) * min(1, max(0, rate)))
    }

    /// The utterance `speak` plays for a line; nil for a blank one.
    public func utterance(_ text: String) -> AVSpeechUtterance? {
        let t = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !t.isEmpty else { return nil }
        let u = AVSpeechUtterance(string: t)
        u.voice = voice
        u.rate = rate
        return u
    }

    public func speak(_ text: String) {
        guard Thread.isMainThread else {
            DispatchQueue.main.async { [weak self] in self?.speak(text) }
            return
        }
        guard !text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else { return }
        pending.append(text)
        playNext()
    }

    private func playNext() {
        guard active == nil, !pending.isEmpty else { return }
        let line = pending.removeFirst()
        guard let u = utterance(line) else { playNext(); return }
        let token = UUID()
        active = token
        retried = false
        var audio = ReplyBuffer()
        synth.write(u) { [weak self] buffer in
            if let pcm = buffer as? AVAudioPCMBuffer, pcm.frameLength > 0 {
                audio.append(pcm)
                return
            }
            let wav = audio.wav()
            DispatchQueue.main.async {
                guard let self, self.active == token, self.player == nil, self.fallback == nil else { return }
                if let wav, let inspect = self.renderedForTest {
                    inspect(wav)
                    self.finished()
                    return
                }
                if let wav, let output = try? AVAudioPlayer(data: wav) {
                    output.delegate = self
                    self.player = output
                    self.echoLock.withLock { self.echo = true }
                    if output.play() { return }
                    self.player = nil
                }
                self.direct(line)
            }
        }
        // Some installed voices do not support writing audio buffers.
        DispatchQueue.main.asyncAfter(deadline: .now() + max(3, Double(line.count) / 40)) { [weak self] in
            guard let self, self.active == token, self.player == nil, self.fallback == nil else { return }
            self.direct(line)
        }
    }

    private func direct(_ line: String) {
        guard renderedForTest == nil, let u = utterance(line) else { finished(); return }
        fallback = u
        synth.stopSpeaking(at: .immediate)
        synth = AVSpeechSynthesizer()
        synth.delegate = self
        echoLock.withLock { echo = true }
        synth.speak(u)
    }

    public func audioPlayerDidFinishPlaying(_ output: AVAudioPlayer, successfully flag: Bool) {
        guard player === output else { return }
        if !flag, !retried, output.currentTime > 0, output.currentTime < output.duration {
            retried = true
            if output.play() { return }
        }
        finished()
    }

    public func speechSynthesizer(_ synthesizer: AVSpeechSynthesizer, didFinish utterance: AVSpeechUtterance) {
        if fallback === utterance { finished() }
    }

    private func finished() {
        player = nil
        fallback = nil
        echoLock.withLock { echo = false }
        active = nil
        playNext()
    }

    public func stop() {
        guard Thread.isMainThread else {
            DispatchQueue.main.async { [weak self] in self?.stop() }
            return
        }
        pending.removeAll()
        guard active != nil else { return }
        echoLock.withLock { echo = false }
        active = nil
        fallback = nil
        player?.stop()
        player = nil
        synth.stopSpeaking(at: .immediate)
        synth = AVSpeechSynthesizer()
    }

    /// Installed voices for the Settings picker: (identifier, "Name (language)").
    public static var voices: [(id: String, name: String)] {
        AVSpeechSynthesisVoice.speechVoices()
            .sorted { ($0.language, $0.name) < ($1.language, $1.name) }
            .map { ($0.identifier, "\($0.name) (\($0.language))") }
    }
}

// MARK: - Cloud (OpenAI), streamed

/// Where streamed PCM16 24 kHz mono audio goes. `VoicePlayer` plays it.
public protocol PCMSink: AnyObject {
    func play(_ pcm: Data)
    func flush()
}

extension VoicePlayer: PCMSink {}

public final class OpenAISpeech: SpeechEngine {
    public let name = "openai"
    public static let endpoint = URL(string: "https://api.openai.com/v1/audio/speech")!
    public static let model = "gpt-4o-mini-tts"
    /// 100 ms of PCM16 at 24 kHz: the first chunk played, and each after it.
    static let chunkBytes = 4_800

    /// Bytes of the response body as they arrive; throws on a non-2xx status.
    public typealias Fetch = (URLRequest) -> AsyncThrowingStream<Data, Error>

    let key: String
    let voice: String
    let speed: Double
    let sink: PCMSink
    let fetch: Fetch
    let fallback: SpeechEngine?
    /// Plain-words errors (never the key), for the client log.
    public var onError: ((String) -> Void)?

    private let lock = NSLock()
    private var queue: [String] = []
    private var worker: Task<Void, Never>?
    private var generation = 0
    private var echoUntil: TimeInterval = 0
    public var suppressMic: Bool {
        lock.withLock { ProcessInfo.processInfo.systemUptime < echoUntil } || fallback?.suppressMic == true
    }
    private func enqueuePCM(_ bytes: Data) {
        lock.withLock {
            let now = ProcessInfo.processInfo.systemUptime
            echoUntil = max(now + 0.2, echoUntil) + Double(bytes.count) / 48000
        }
        sink.play(bytes)
    }

    public init(key: String, voice: String = "alloy", rate: Double = 0.5, sink: PCMSink = VoicePlayer(),
                fallback: SpeechEngine? = nil, fetch: @escaping Fetch = OpenAISpeech.urlSessionFetch) {
        self.key = key
        self.voice = voice
        // 0.5 -> 1x; 0 -> 0.5x; 1 -> 2x (the API takes 0.25...4).
        self.speed = pow(2, (min(1, max(0, rate)) - 0.5) * 2)
        self.sink = sink
        self.fallback = fallback
        self.fetch = fetch
    }

    public func request(for text: String) -> URLRequest {
        var r = URLRequest(url: Self.endpoint)
        r.httpMethod = "POST"
        r.timeoutInterval = 20
        r.setValue("Bearer \(key)", forHTTPHeaderField: "Authorization")
        r.setValue("application/json", forHTTPHeaderField: "Content-Type")
        let body: [String: Any] = ["model": Self.model, "input": text, "voice": voice, "response_format": "pcm",
                                   "speed": (speed * 100).rounded() / 100]
        r.httpBody = try? JSONSerialization.data(withJSONObject: body, options: [.sortedKeys])
        return r
    }

    public func speak(_ text: String) {
        let t = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !t.isEmpty else { return }
        lock.lock()
        queue.append(String(t.prefix(4_000)))
        let start = worker == nil
        let gen = generation
        if start { worker = Task { [weak self] in await self?.drain(gen) } }
        lock.unlock()
    }

    public func stop() {
        lock.lock()
        generation += 1
        echoUntil = 0
        queue.removeAll()
        worker?.cancel()
        worker = nil
        lock.unlock()
        sink.flush()
        fallback?.stop()
    }

    func next(_ gen: Int) -> String? {
        lock.lock()
        defer { lock.unlock() }
        guard gen == generation, !queue.isEmpty else {
            if gen == generation { worker = nil }
            return nil
        }
        return queue.removeFirst()
    }

    func current(_ gen: Int) -> Bool {
        lock.lock()
        defer { lock.unlock() }
        return gen == generation && !Task.isCancelled
    }

    /// One line at a time; each line's audio is scheduled while it streams,
    /// so the player starts on the first chunk and lines stay in order.
    func drain(_ gen: Int) async {
        while let text = next(gen) {
            var pending = Data()
            var played = false
            do {
                for try await bytes in fetch(request(for: text)) {
                    guard current(gen) else { return }
                    pending.append(bytes)
                    while pending.count >= Self.chunkBytes {
                        enqueuePCM(pending.prefix(Self.chunkBytes))
                        pending.removeFirst(Self.chunkBytes)
                        played = true
                    }
                }
                guard current(gen) else { return }
                let even = pending.count - pending.count % 2
                if even > 0 { enqueuePCM(pending.prefix(even)); played = true }
            } catch {
                guard current(gen) else { return }
                onError?("cloud voice failed: \(Self.describe(error)); using the on-device voice")
                if !played { fallback?.speak(text) }
            }
        }
    }

    public enum FetchError: Error, Equatable { case status(Int) }

    static func describe(_ error: Error) -> String {
        if case FetchError.status(let code) = error { return "HTTP \(code)" }
        return (error as? URLError).map { "network error \($0.code.rawValue)" } ?? "error"
    }

    /// URLSession streaming: yields the body in pieces as they arrive.
    public static func urlSessionFetch(_ request: URLRequest) -> AsyncThrowingStream<Data, Error> {
        AsyncThrowingStream { continuation in
            let task = Task {
                do {
                    let (bytes, response) = try await URLSession.shared.bytes(for: request)
                    if let http = response as? HTTPURLResponse, !(200..<300).contains(http.statusCode) {
                        throw FetchError.status(http.statusCode)
                    }
                    var buf = Data()
                    buf.reserveCapacity(chunkBytes)
                    for try await b in bytes {
                        buf.append(b)
                        if buf.count >= chunkBytes {
                            continuation.yield(buf)
                            buf = Data()
                            buf.reserveCapacity(chunkBytes)
                        }
                    }
                    if !buf.isEmpty { continuation.yield(buf) }
                    continuation.finish()
                } catch {
                    continuation.finish(throwing: error)
                }
            }
            continuation.onTermination = { _ in task.cancel() }
        }
    }
}
