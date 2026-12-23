import CoreGraphics
import Foundation
import ImageIO
import SkyfallCore
import Vision

/// Reads the words in a picture on this Mac, with where each line is. The
/// picture is the one the model gets, password fields already blacked out, so
/// nothing new leaves the Mac. A canvas (a design tool, a game, a photo
/// editor on the web) names no controls: this is how its buttons get a place.
final class TextReader: @unchecked Sendable {
    static let shared = TextReader()
    /// The controls never wait longer than this for the words.
    static let patience = 0.35
    static let limit = 120

    /// One reading under way.
    final class Reading: @unchecked Sendable {
        private let done = DispatchSemaphore(value: 0)
        private let lock = NSLock()
        private var lines: [SeenText]?
        func finish(_ l: [SeenText]?) {
            lock.withLock { lines = l }
            done.signal()
        }
        /// nil: not ready in time, or not read.
        func wait(_ seconds: Double) -> [SeenText]? {
            guard done.wait(timeout: .now() + seconds) == .success else { return nil }
            done.signal()
            return lock.withLock { lines }
        }
    }

    private let queue = DispatchQueue(label: "skyfall.text", qos: .userInitiated)
    private let lock = NSLock()
    private var warm = false
    private var last: (picture: Data, lines: [SeenText])?
    private var newest: Reading?

    /// The first use after an install or a system update builds the reader
    /// for this Mac's chip, which took 25 s once. It happens ahead of time,
    /// at low priority, and until then nothing waits for it.
    func prepare() {
        DispatchQueue.global(qos: .utility).async { [self] in
            guard let ctx = CGContext(data: nil, width: 320, height: 80, bitsPerComponent: 8, bytesPerRow: 0, space: CGColorSpaceCreateDeviceGray(),
                                      bitmapInfo: CGImageAlphaInfo.none.rawValue), let blank = ctx.makeImage() else { return }
            _ = Self.read(blank)
            lock.withLock { warm = true }
        }
    }

    func start(_ jpeg: Data) -> Reading {
        let reading = Reading()
        let ready = lock.withLock { () -> Bool in
            newest = reading
            return warm
        }
        guard ready else {
            reading.finish(nil)
            return reading
        }
        queue.async { [self] in
            // A newer picture is waiting: this one is no longer needed.
            guard lock.withLock({ newest === reading }) else { return reading.finish(nil) }
            if let last = lock.withLock({ last }), last.picture == jpeg { return reading.finish(last.lines) }
            guard let source = CGImageSourceCreateWithData(jpeg as CFData, nil), let image = CGImageSourceCreateImageAtIndex(source, 0, nil) else {
                return reading.finish(nil)
            }
            let lines = Self.read(image)
            if let lines { lock.withLock { last = (jpeg, lines) } }
            reading.finish(lines)
        }
        return reading
    }

    /// Lines in reading order, in the picture's pixels. nil: could not read.
    static func read(_ image: CGImage) -> [SeenText]? {
        let request = VNRecognizeTextRequest()
        request.recognitionLevel = .accurate
        request.usesLanguageCorrection = false  // names and codes stay as written
        guard (try? VNImageRequestHandler(cgImage: image).perform([request])) != nil else { return nil }
        let w = Double(image.width), h = Double(image.height)
        let found = (request.results ?? []).compactMap { o -> SeenText? in
            guard let best = o.topCandidates(1).first, best.confidence >= 0.3 else { return nil }
            let words = best.string.trimmingCharacters(in: .whitespacesAndNewlines)
            guard words.count > 1 || words.first?.isNumber == true else { return nil }
            let b = o.boundingBox  // from the bottom left, 0 to 1
            return SeenText(s: String(words.prefix(100)), x: Int(b.minX * w), y: Int((1 - b.maxY) * h), w: max(1, Int(b.width * w)), h: max(1, Int(b.height * h)))
        }
        return Array(found.sorted { ($0.y / 12, $0.x) < ($1.y / 12, $1.x) }.prefix(limit))
    }
}
