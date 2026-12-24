import AppKit
import CoreVideo
import SkyfallCore
import XCTest
@testable import SkyfallClient

final class ScreenMapTests: XCTestCase {
    private func page(_ lines: [(String, Int, Int)], icon: CGRect? = nil) -> CVPixelBuffer {
        let c = CGContext(data: nil, width: 1200, height: 700, bitsPerComponent: 8, bytesPerRow: 0, space: CGColorSpaceCreateDeviceRGB(),
                          bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
        NSGraphicsContext.saveGraphicsState()
        NSGraphicsContext.current = NSGraphicsContext(cgContext: c, flipped: false)
        NSColor.white.setFill()
        NSRect(x: 0, y: 0, width: 1200, height: 700).fill()
        for (t, x, y) in lines { (t as NSString).draw(at: NSPoint(x: x, y: 700 - y - 20), withAttributes: [.font: NSFont.systemFont(ofSize: 17), .foregroundColor: NSColor.black]) }
        if let icon { NSColor.red.setFill(); NSBezierPath(ovalIn: NSRect(x: icon.minX, y: 700 - icon.maxY, width: icon.width, height: icon.height)).fill() }
        NSGraphicsContext.restoreGraphicsState()
        return ScreenMap.picture(c.makeImage()!)!
    }

    func testScrolledLinesKeepTheirWordsAndAChangedNumberIsReadAgain() throws {
        let map = ScreenMap()
        let first = try XCTUnwrap(map.read(page([("Balance 1041", 60, 100), ("Export the picture", 60, 300)]), complete: true))
        XCTAssertEqual(first.parts.compactMap(\.words), ["Balance 1041", "Export the picture"])
        let scrolled = try XCTUnwrap(map.read(page([("Balance 1041", 60, 60), ("Export the picture", 60, 260)])))
        XCTAssertEqual(scrolled.unread, 0)
        XCTAssertEqual(scrolled.parts.compactMap(\.words), ["Balance 1041", "Export the picture"])
        // Never the old words for new pixels.
        let changed = try XCTUnwrap(map.read(page([("Balance 1047", 60, 60), ("Export the picture", 60, 260)])))
        XCTAssertFalse(changed.parts.contains { $0.words == "Balance 1041" })
        let read = try XCTUnwrap(map.read(page([("Balance 1047", 60, 60), ("Export the picture", 60, 260)]), complete: true))
        XCTAssertTrue(read.parts.contains { $0.words == "Balance 1047" })
    }

    func testAnIconWithoutWordsIsAPart() throws {
        let r = try XCTUnwrap(ScreenMap().read(page([("Send", 60, 100)], icon: CGRect(x: 500, y: 400, width: 30, height: 30)), complete: true))
        let icon = try XCTUnwrap(r.parts.first { $0.isBox })
        XCTAssertEqual(Double(icon.x + icon.w / 2), 515, accuracy: 6)
        XCTAssertEqual(Double(icon.y + icon.h / 2), 415, accuracy: 6)
    }

    func testAPasswordFieldIsBlackBeforeAnythingReadsIt() throws {
        let area = DisplayGeometry(id: 1, x: 0, y: 0, widthPt: 1200, heightPt: 700, scale: 1)
        let hidden = try XCTUnwrap(ScreenCapturer.blackened(page([("hunter2 secret", 60, 100), ("Sign in", 60, 300)]), fields: [CGRect(x: 40, y: 80, width: 300, height: 60)], area: area))
        XCTAssertEqual(try XCTUnwrap(ScreenMap().read(hidden, complete: true)).parts.compactMap { $0.isBox ? nil : $0.words }, ["Sign in"])
    }
}
