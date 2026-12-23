import AppKit
import SkyfallCore
import XCTest
@testable import SkyfallClient

final class TextReaderTests: XCTestCase {
    /// A drawn toolbar, as a canvas shows it: no control exists for these words.
    private func toolbar() -> CGImage {
        let image = NSImage(size: NSSize(width: 900, height: 200), flipped: true) { r in
            NSColor(white: 0.17, alpha: 1).setFill()
            r.fill()
            for (i, t) in ["Remove background", "Export PNG", "Crop"].enumerated() {
                (t as NSString).draw(at: NSPoint(x: 40 + i * 300, y: 90), withAttributes: [.font: NSFont.systemFont(ofSize: 15), .foregroundColor: NSColor.white])
            }
            return true
        }
        return image.cgImage(forProposedRect: nil, context: nil, hints: nil)!
    }

    func testWordsOfADrawnToolbarAreReadWhereTheyAre() throws {
        let image = toolbar()
        let lines = try XCTUnwrap(TextReader.read(image))
        let k = Double(image.width) / 900
        let export = try XCTUnwrap(lines.first { $0.s == "Export PNG" }, "\(lines)")
        XCTAssertEqual(Double(export.x) / k, 340, accuracy: 8)
        XCTAssertEqual(Double(export.y + export.h / 2) / k, 99, accuracy: 8)
        XCTAssertTrue(lines.contains { $0.s == "Remove background" })
    }

    func testNothingWaitsBeforeTheReaderIsReady() {
        let began = Date()
        XCTAssertNil(TextReader().start(Data([1, 2, 3])).wait(5))
        XCTAssertLessThan(Date().timeIntervalSince(began), 1)
    }

    func testTextTravelsWithTheTable() throws {
        let sent = AXElements(table: "t", frameSeq: 1, frame: [10, 10], elements: nil, unchanged: true, text: [SeenText(s: "Crop", x: 1, y: 2, w: 3, h: 4)])
        let json = String(decoding: try JSONEncoder().encode(sent), as: UTF8.self)
        XCTAssertTrue(json.contains("\"text\"") && json.contains("Crop"))
    }
}
