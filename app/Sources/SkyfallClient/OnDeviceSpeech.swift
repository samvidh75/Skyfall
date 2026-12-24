import AVFoundation
import Foundation
import Speech

/// Push to talk's last speech path: Apple's speech recognizer, on this Mac
/// only. The brain tries the configured speech-to-text, then a speech model
/// downloaded on this computer. When neither can transcribe (no key, voice
/// kept local, model not ready, the service failed), its `audio` error carries
/// `speech_fallback`, and the app transcribes its own copy of the recording
/// here. `requiresOnDeviceRecognition` is always set, and a language macOS
/// cannot recognize on device is never sent to Apple's servers instead: the
/// original error stands.
public protocol OnDeviceRecognizer: AnyObject {
    /// macOS can recognize `locale` on this Mac without the network.
    func supportsOnDevice(_ locale: Locale) -> Bool
    /// Speech Recognition is allowed (asks macOS once when undecided).
    func authorize() async -> Bool
    /// 24 kHz mono PCM16 (what push to talk records) to text, on device.
    func transcribe(_ pcm: Data, locale: Locale) async throws -> String
}

public enum SpeechFallback {
    /// What push to talk does after the brain's own speech paths failed.
    public enum Choice: Equatable {
        case appleOnDevice
        /// Nothing on this Mac can transcribe it: show the brain's message,
        /// which names what to set up.
        case setUp
    }

    /// The paths in the order they are tried. The first two run in the brain.
    public enum Path: String, CaseIterable {
        case configured, downloadedLocal, appleOnDevice, setUp
    }

    public static let order: [Path] = [.configured, .downloadedLocal, .appleOnDevice, .setUp]

    /// Said once per session the first time Apple's speech is used.
    public static let notice = "Using Apple's on-device speech until your speech setting works (Settings > Voice)."

    /// The most audio kept for the fallback: the brain's own cap (120 s at
    /// 24 kHz PCM16).
    public static let maxBytes = 120 * 24_000 * 2

    public static func choose(brainAsked: Bool, recognizer: OnDeviceRecognizer?, locale: Locale,
                              hasAudio: Bool) async -> Choice {
        guard brainAsked, hasAudio, let r = recognizer, r.supportsOnDevice(locale) else { return .setUp }
        return await r.authorize() ? .appleOnDevice : .setUp
    }

    /// The language to recognize. English follows the Mac's own region (an
    /// Indian or British accent), else US English.
    public static func locale(voiceLanguage: String) -> Locale {
        guard voiceLanguage.isEmpty || voiceLanguage == "en" else { return Locale(identifier: voiceLanguage) }
        return Locale.current.language.languageCode?.identifier == "en" ? Locale.current : Locale(identifier: "en-US")
    }
}

public enum OnDeviceSpeechError: Error, Equatable {
    case notOnDevice
    case noAudio
    case nothingHeard
}

/// The real recognizer. Tests use a fake: nothing here touches the microphone,
/// and recognition only runs on audio push to talk already recorded.
public final class AppleOnDeviceSpeech: OnDeviceRecognizer {
    public init() {}

    public func supportsOnDevice(_ locale: Locale) -> Bool {
        SFSpeechRecognizer(locale: locale)?.supportsOnDeviceRecognition ?? false
    }

    public func authorize() async -> Bool {
        switch SFSpeechRecognizer.authorizationStatus() {
        case .authorized: return true
        case .notDetermined:
            return await withCheckedContinuation { c in
                SFSpeechRecognizer.requestAuthorization { c.resume(returning: $0 == .authorized) }
            }
        default: return false
        }
    }

    /// Never a server request: on device, final result only.
    public static func request() -> SFSpeechAudioBufferRecognitionRequest {
        let r = SFSpeechAudioBufferRecognitionRequest()
        r.requiresOnDeviceRecognition = true
        r.contextualStrings = ["Bossmouse", "YouTube", "Samay Raina", "India’s Got Latent",
                               "Google Chrome", "Stickies", "TextEdit", "Hyderabad", "in the background",
                               "GitHub", "Netflix", "SpaceX", "Starship", "Canva", "Adobe Photoshop",
                               "Photoshop", "Gemini", "Gmail", "Claude", "Anthropic", "NVIDIA",
                               "Alphabet Class A", "GOOGL", "MrBeast", "Codex", "ChatGPT",
                               "switch back to", "close this tab", "read it aloud", "custom size"]
        r.shouldReportPartialResults = false
        return r
    }

    /// Push to talk's PCM16 as a buffer the recognizer takes.
    public static func buffer(_ pcm: Data) -> AVAudioPCMBuffer? {
        let frames = pcm.count / 2
        guard frames > 0,
              let format = AVAudioFormat(commonFormat: .pcmFormatInt16, sampleRate: 24_000, channels: 1, interleaved: true),
              let b = AVAudioPCMBuffer(pcmFormat: format, frameCapacity: AVAudioFrameCount(frames)),
              let dst = b.int16ChannelData?[0] else { return nil }
        b.frameLength = AVAudioFrameCount(frames)
        pcm.withUnsafeBytes { raw in
            for i in 0..<frames { dst[i] = Int16(littleEndian: raw.loadUnaligned(fromByteOffset: i * 2, as: Int16.self)) }
        }
        return b
    }

    public func transcribe(_ pcm: Data, locale: Locale) async throws -> String {
        guard let recognizer = SFSpeechRecognizer(locale: locale), recognizer.supportsOnDeviceRecognition else {
            throw OnDeviceSpeechError.notOnDevice
        }
        guard let buffer = Self.buffer(pcm) else { throw OnDeviceSpeechError.noAudio }
        let request = Self.request()
        request.append(buffer)
        request.endAudio()
        let once = Once()
        return try await withCheckedThrowingContinuation { c in
            _ = recognizer.recognitionTask(with: request) { result, error in
                if let error {
                    if once.take() { c.resume(throwing: error) }
                } else if let result, result.isFinal {
                    let text = result.bestTranscription.formattedString
                    if once.take() {
                        if text.isEmpty { c.resume(throwing: OnDeviceSpeechError.nothingHeard) } else { c.resume(returning: text) }
                    }
                }
            }
        }
    }
}

/// Resumes a continuation once, whichever callback comes first.
final class Once: @unchecked Sendable {
    private let lock = NSLock()
    private var done = false
    func take() -> Bool {
        lock.lock()
        defer { lock.unlock() }
        if done { return false }
        done = true
        return true
    }
}

/// One recognition task consumes successive PCM buffers until the utterance
/// ends. Partial words are for feedback only. The server owns command commits.
final class LiveDecoder: @unchecked Sendable {
    private let queue = DispatchQueue(label: "skyfall.live.decoder")
    private var request: SFSpeechAudioBufferRecognitionRequest?
    private var recognizer: SFSpeechRecognizer?
    private var task: SFSpeechRecognitionTask?
    private var generation = 0
    private var last = ""
    private var started = 0.0
    private var retryAt = 0.0
    private var locale: Locale?
    private var callback: ((String) -> Void)?

    static func streamingRequest() -> SFSpeechAudioBufferRecognitionRequest {
        let r = AppleOnDeviceSpeech.request()
        r.shouldReportPartialResults = true
        return r
    }
    func enable(_ locale: Locale, onText: @escaping (String) -> Void) {
        queue.async {
            self.reset()
            self.locale = locale
            self.callback = onText
            self.retryAt = 0
        }
    }
    func disable() {
        queue.async {
            self.locale = nil
            self.callback = nil
            self.reset()
        }
    }
    private func reset() {
        generation += 1
        request?.endAudio()
        task?.cancel()
        request = nil
        task = nil
        recognizer = nil
        last = ""
    }
    func append(_ pcm: Data, muted: Bool) {
        queue.async {
            guard let locale = self.locale else { return }
            if muted {
                if self.request != nil { self.reset() }
                return
            }
            let now = ProcessInfo.processInfo.systemUptime
            guard now >= self.retryAt else { return }
            if self.request != nil && now - self.started > 50 { self.reset() }
            if self.request == nil {
                guard SFSpeechRecognizer.authorizationStatus() == .authorized,
                      let engine = SFSpeechRecognizer(locale: locale), engine.supportsOnDeviceRecognition,
                      engine.isAvailable else { self.retryAt = now + 2; return }
                let token = self.generation
                let r = Self.streamingRequest()
                self.request = r
                self.recognizer = engine
                self.started = now
                self.task = engine.recognitionTask(with:r) { [weak self] result,error in
                    let words = result?.bestTranscription.formattedString ?? ""
                    let finished = result?.isFinal == true || error != nil
                    let failed = error != nil
                    self?.consume(token,words,finished,failed)
                }
            }
            if let buffer = AppleOnDeviceSpeech.buffer(pcm) { self.request?.append(buffer) }
        }
    }
    private func consume(_ token: Int, _ words: String, _ finished: Bool, _ failed: Bool) {
        queue.async {
            guard self.generation == token else { return }
            if !words.isEmpty && words != self.last {
                self.last = words
                self.callback?(String(words.suffix(120)))
            }
            if finished {
                self.reset()
                if failed { self.retryAt = ProcessInfo.processInfo.systemUptime + 1 }
            }
        }
    }
    deinit { task?.cancel() }
}
