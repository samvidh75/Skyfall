import AVFoundation
import Foundation
import Testing
@testable import SkyfallClient

/// Spoken replies: the on-device voice renders real audio for a `say` line.
/// Rendered to buffers with AVSpeechSynthesizer.write, never played.
/// SKYFALL_REPLY_WAV=<path> also writes the audio to a WAV there, so a
/// speech-to-text check can compare it with the reply text (README: Voice that stays on your Mac).
@Suite struct SpokenReplyTests {
    static let reply = "I typed hello"

    /// Renders `u` and returns (frames, sample rate, peak 0...1).
    static func render(_ u: AVSpeechUtterance, to path: String?) async -> (frames: Int, rate: Double, peak: Float) {
        let synth = AVSpeechSynthesizer()
        var frames = 0, rate = 0.0
        var peak: Float = 0
        var file: AVAudioFile?
        await withCheckedContinuation { (done: CheckedContinuation<Void, Never>) in
            var finished = false
            synth.write(u) { buffer in
                guard !finished else { return }
                guard let pcm = buffer as? AVAudioPCMBuffer, pcm.frameLength > 0 else {
                    finished = true  // an empty buffer marks the end
                    done.resume()
                    return
                }
                frames += Int(pcm.frameLength)
                rate = pcm.format.sampleRate
                if let ch = pcm.floatChannelData?[0] {
                    for i in 0..<Int(pcm.frameLength) { peak = max(peak, abs(ch[i])) }
                } else if let ch = pcm.int16ChannelData?[0] {
                    for i in 0..<Int(pcm.frameLength) { peak = max(peak, abs(Float(ch[i]) / 32768)) }
                }
                if let path {
                    if file == nil {
                        file = try? AVAudioFile(forWriting: URL(fileURLWithPath: path), settings: pcm.format.settings,
                                                commonFormat: pcm.format.commonFormat, interleaved: pcm.format.isInterleaved)
                    }
                    try? file?.write(from: pcm)
                }
            }
        }
        return (frames, rate, peak)
    }

    @Test func onDeviceVoiceRendersTheReply() async throws {
        let speech = SystemSpeech()
        #expect(speech.utterance("   ") == nil)  // a blank line is never spoken
        let u = try #require(speech.utterance("  \(Self.reply)\n"))
        #expect(u.speechString == Self.reply)
        let out = ProcessInfo.processInfo.environment["SKYFALL_REPLY_WAV"]
        let r = await Self.render(u, to: out)
        #expect(r.rate > 0)
        let seconds = Double(r.frames) / r.rate
        // Three words at normal speed: well under a second is silence or a
        // stub, several seconds a stuck voice.
        #expect(seconds > 0.4 && seconds < 5, "rendered \(seconds) s")
        #expect(r.peak > 0.05, "peak \(r.peak): the audio is not silent")
    }
}

@MainActor @Test func bufferedSystemSpeechKeepsWholeLinesAndDropsStoppedAudio() async throws {
    let speech = SystemSpeech()
    var clips = [Data]()
    speech.renderedForTest = { clips.append($0) }
    speech.speak("Ignore this sentence.")
    speech.stop()
    speech.speak("I found three matching results. The first one is ready to open in your browser.")
    speech.speak("All done.")
    for _ in 0..<160 where clips.count < 2 { try await Task.sleep(for: .milliseconds(50)) }
    try #require(clips.count == 2)
    let long = try AVAudioPlayer(data: clips[0])
    let short = try AVAudioPlayer(data: clips[1])
    #expect(long.duration > 3)
    #expect(short.duration > 0 && short.duration < long.duration)
    if let path = ProcessInfo.processInfo.environment["SKYFALL_BUFFER_TEST"] {
        try clips[0].write(to: URL(fileURLWithPath: path))
    }
}
