import AVFoundation

final class DuplexAudio {
    private let engine = AVAudioEngine()
    private let speaker = AVAudioPlayerNode()
    private let input = AVAudioFormat(commonFormat: .pcmFormatInt16, sampleRate: 16000, channels: 1, interleaved: false)!
    private let output = AVAudioFormat(commonFormat: .pcmFormatFloat32, sampleRate: 24000, channels: 1, interleaved: false)!
    private var installed = false

    func start(processing:Bool = true, _ emit: @escaping (Data) -> Void) throws {
        let mic = engine.inputNode
        engine.attach(speaker)
        if processing { try mic.setVoiceProcessingEnabled(true) }
        engine.connect(speaker, to: engine.mainMixerNode, format: output)
        let source = mic.outputFormat(forBus: 0)
        guard source.sampleRate > 0, source.channelCount > 0,
              let converter = AVAudioConverter(from: source, to: input) else { throw Failure("Microphone unavailable") }
        let target = input
        mic.installTap(onBus: 0, bufferSize: AVAudioFrameCount(source.sampleRate * 0.02), format: source) { buffer, _ in
            let capacity = AVAudioFrameCount(Double(buffer.frameLength) * 16000 / source.sampleRate + 64)
            guard let dest = AVAudioPCMBuffer(pcmFormat: target, frameCapacity: capacity) else { return }
            var supplied = false
            var error: NSError?
            converter.convert(to: dest, error: &error) { _, status in
                guard !supplied else { status.pointee = .noDataNow; return nil }
                supplied = true; status.pointee = .haveData; return buffer
            }
            if error == nil, let channel = dest.int16ChannelData?[0], dest.frameLength > 0 {
                emit(Data(bytes: channel, count: Int(dest.frameLength) * 2))
            }
        }
        installed = true
        try engine.start()
    }

    func play(_ data: Data) {
        let n = data.count / 2
        guard engine.isRunning, n > 0, n <= 240000,
              let buffer = AVAudioPCMBuffer(pcmFormat: output, frameCapacity: AVAudioFrameCount(n)),
              let dest = buffer.floatChannelData?[0] else { return }
        data.withUnsafeBytes { raw in
            for i in 0..<n { dest[i] = Float(raw.loadUnaligned(fromByteOffset: 2*i, as: Int16.self)) / 32768 }
        }
        buffer.frameLength = AVAudioFrameCount(n)
        speaker.scheduleBuffer(buffer)
        if !speaker.isPlaying { speaker.play() }
    }
    func silence() { if speaker.engine != nil { speaker.stop() } }
    func stop() {
        if installed { engine.inputNode.removeTap(onBus: 0); installed = false }
        silence(); engine.stop()
    }
}
