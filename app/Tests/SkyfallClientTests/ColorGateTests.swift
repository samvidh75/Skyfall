import Testing
@testable import SkyfallClient

@Test func equalBrightnessStatusChange() {
    func grid(_ pixel: [UInt8], color: Bool) -> [UInt8] {
        pixel.withUnsafeBytes {
            FrameGate.grid(bytes: $0.baseAddress!, width: 1, height: 1, bytesPerRow: 4, color: color)
        }
    }
    let red: [UInt8] = [0,0,150,255], green: [UInt8] = [0,77,0,255]
    #expect(grid(red, color: false) == grid(green, color: false))
    var gate = FrameGate()
    _ = gate.feed(grid(red, color: true), width: 256, height: 160)
    #expect(gate.feed(grid(green, color: true), width: 256, height: 160) == [0,0,256,160])
    #expect(gate.feed(grid(green, color: true), width: 256, height: 160) == nil)
}
