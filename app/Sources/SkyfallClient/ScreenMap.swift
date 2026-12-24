import CoreGraphics
import CoreImage
import CoreVideo
import Foundation
import SkyfallCore
import Vision

/// What is on the screen, as a list of its parts, kept up to date at the
/// speed of a video, on this Mac.
///
/// Reading every word of a screen takes about a tenth of a second; finding
/// where the lines and boxes are takes a few thousandths. So every picture is
/// only searched for its parts. A line whose pixels are the ones of a line
/// already read keeps its words, also after it moved (scrolling). What is new
/// is cut out, packed into one small picture and read next to the search. A
/// line not read yet says so (`words` nil): it is never guessed.
final class ScreenMap: @unchecked Sendable {
    struct Part: Equatable, Sendable {
        /// nil: a line of text not read yet. "": something without words, an icon or a picture.
        var words: String?
        /// Pixels of the picture, from the top left.
        var x: Int, y: Int, w: Int, h: Int
        var isBox = false
    }

    struct Reading: Sendable {
        var parts: [Part]
        var ms: Double
        /// Lines whose words were known already, and lines still to be read.
        var kept: Int, unread: Int
        /// The map as short lines a model can read, `text "Export PNG" @340,99 80x18`.
        var code: [String] {
            parts.map { p in
                let place = "@\(p.x + p.w / 2),\(p.y + p.h / 2) \(p.w)x\(p.h)"
                if p.isBox { return (p.w > 90 && p.h > 90 ? "picture " : "icon ") + place }
                return p.words.map { "text \"\($0.replacingOccurrences(of: "\"", with: "'"))\" \(place)" } ?? "text ? \(place)"
            }
        }
    }

    /// The pixels of a line that was read. No words: it is not text.
    private struct Known {
        var words: String
        var patch: Patch
        var used: Int
    }

    struct Patch: Sendable {
        var w: Int, h: Int
        var gray: [UInt8]
        /// How dark each of 16 columns is: tells most different lines apart at once.
        var sketch: [Int]
    }

    /// A picture as grey bytes.
    struct Gray: Sendable {
        var w: Int, h: Int
        var bytes: [UInt8]

        /// The green of each pixel: most of its brightness, without any arithmetic.
        init?(_ picture: CVPixelBuffer) {
            guard CVPixelBufferGetPixelFormatType(picture) == kCVPixelFormatType_32BGRA else { return nil }
            CVPixelBufferLockBaseAddress(picture, .readOnly)
            defer { CVPixelBufferUnlockBaseAddress(picture, .readOnly) }
            guard let base = CVPixelBufferGetBaseAddress(picture) else { return nil }
            let width = CVPixelBufferGetWidth(picture), height = CVPixelBufferGetHeight(picture), row = CVPixelBufferGetBytesPerRow(picture)
            w = width
            h = height
            bytes = [UInt8](unsafeUninitializedCapacity: width * height) { out, count in
                for y in 0..<height {
                    let from = base.advanced(by: y * row).assumingMemoryBound(to: UInt8.self), to = out.baseAddress! + y * width
                    for x in 0..<width { to[x] = from[x * 4 + 1] }
                }
                count = width * height
            }
        }

        func patch(_ x: Int, _ y: Int, _ pw: Int, _ ph: Int) -> Patch {
            var out = [UInt8]()
            out.reserveCapacity(pw * ph)
            for r in y..<(y + ph) { out.append(contentsOf: bytes[(r * w + x)..<(r * w + x + pw)]) }
            var sketch = [Int](repeating: 0, count: 16)
            for c in 0..<pw {
                var sum = 0
                var r = 0
                while r < ph { sum += Int(out[r * pw + c]); r += 2 }
                sketch[min(15, c * 16 / pw)] += sum
            }
            let per = max(1, pw / 16 * ((ph + 1) / 2))
            return Patch(w: pw, h: ph, gray: out, sketch: sketch.map { $0 / per })
        }

        /// Are the pixels of `p` here? The box may sit a pixel or two off, and
        /// the picture is compressed. One different digit is a cluster of
        /// clearly different pixels, which no compression makes.
        func shows(_ p: Patch, x: Int, y: Int) -> Bool {
            guard x >= 0, y >= 0, x + p.w <= w, y + p.h <= h else { return false }
            return bytes.withUnsafeBufferPointer { b in
                p.gray.withUnsafeBufferPointer { g in
                    // Different pixels in each stretch of 8 columns.
                    var bad = [Int](repeating: 0, count: p.w / 8 + 1)
                    for r in 0..<p.h {
                        let row = (y + r) * w + x, own = r * p.w
                        for c in 0..<p.w where abs(Int(b[row + c]) - Int(g[own + c])) > 48 {
                            bad[c / 8] += 1
                            if bad[c / 8] > 3 { return false }
                        }
                    }
                    return true
                }
            }
        }
    }

    static let maxKnown = 1200
    static let maxLines = 220
    private let lock = NSLock()
    private var known: [Known] = []
    private var tick = 0
    private var reading = false
    private var overlooked: [(words: String, x: Int, y: Int, patch: Patch)] = []
    private let reader = DispatchQueue(label: "skyfall.map.words", qos: .userInitiated)
    private let search = DispatchQueue(label: "skyfall.map.search", qos: .userInitiated, attributes: .concurrent)
    /// Called on a private queue when words that were missing are known.
    var onWords: (@Sendable () -> Void)?

    /// A picture held in memory as the screen capture gives it.
    static func picture(_ image: CGImage) -> CVPixelBuffer? {
        var made: CVPixelBuffer?
        CVPixelBufferCreate(nil, image.width, image.height, kCVPixelFormatType_32BGRA, [kCVPixelBufferIOSurfacePropertiesKey: [:]] as CFDictionary, &made)
        guard let made else { return nil }
        CVPixelBufferLockBaseAddress(made, [])
        defer { CVPixelBufferUnlockBaseAddress(made, []) }
        let c = CGContext(data: CVPixelBufferGetBaseAddress(made), width: image.width, height: image.height, bitsPerComponent: 8,
                          bytesPerRow: CVPixelBufferGetBytesPerRow(made), space: CGColorSpaceCreateDeviceRGB(),
                          bitmapInfo: CGImageAlphaInfo.premultipliedFirst.rawValue | CGBitmapInfo.byteOrder32Little.rawValue)
        c?.draw(image, in: CGRect(x: 0, y: 0, width: image.width, height: image.height))
        return c == nil ? nil : made
    }

    /// The parts of this picture. `complete`: also wait for the words of
    /// every line, else they come with a later picture.
    func read(_ image: CVPixelBuffer, complete: Bool = false) -> Reading? {
        let t0 = DispatchTime.now().uptimeNanoseconds
        var gray: Gray?
        var lines: [CGRect] = [], boxes: [CGRect] = []
        let group = DispatchGroup()
        let out = NSLock()
        search.async(group: group) {
            let g = Gray(image)
            let r = g.map(Self.shapes) ?? []
            out.withLock { gray = g; boxes = r }
        }
        lines = Self.lines(image)
        group.wait()
        guard let gray else { return nil }

        var parts: [Part] = []
        var missing: [(part: Int, patch: Patch)] = []
        var kept = 0
        lock.withLock {
            tick += 1
            // Lines the quick search overlooked and the thorough reading found.
            overlooked.removeAll { !gray.shows($0.patch, x: $0.x, y: $0.y) }
            for o in overlooked where !lines.contains(where: { $0.contains(CGPoint(x: o.x + o.patch.w / 2, y: o.y + o.patch.h / 2)) }) {
                parts.append(Part(words: o.words, x: o.x, y: o.y, w: o.patch.w, h: o.patch.h))
                kept += 1
            }
            for r in lines.prefix(Self.maxLines) {
                let x = Int(r.minX), y = Int(r.minY), w = Int(r.width), h = Int(r.height)
                guard w > 5, h > 5 else { continue }
                let patch = gray.patch(x, y, w, h)
                if let i = find(patch, in: gray, x: x, y: y) {
                    known[i].used = tick
                    kept += 1
                    if !known[i].words.isEmpty { parts.append(Part(words: known[i].words, x: x, y: y, w: w, h: h)) }
                } else {
                    missing.append((parts.count, patch))
                    parts.append(Part(words: nil, x: x, y: y, w: w, h: h))
                }
            }
        }
        var unread = missing.count
        if !missing.isEmpty {
            if complete {
                for (n, words) in learn(missing.map(\.patch)) { parts[missing[n].part].words = words }
                parts.removeAll { $0.words == "" }
                unread = 0
            } else if lock.withLock({ () -> Bool in defer { reading = true }; return !reading }) {
                let new = missing.map(\.patch)
                reader.async { [self] in
                    _ = learn(new)
                    lock.withLock { reading = false }
                    onWords?()
                }
            }
        }
        // A drawn shape is an icon or a picture, unless it is the letters of a line.
        let words = parts.map { CGRect(x: $0.x, y: $0.y, width: $0.w, height: $0.h) }
        for b in boxes where !words.contains(where: { $0.insetBy(dx: -3, dy: -3).contains(CGPoint(x: b.midX, y: b.midY)) || $0.intersection(b).width * $0.intersection(b).height > b.width * b.height * 0.3 }) {
            parts.append(Part(words: "", x: Int(b.minX), y: Int(b.minY), w: Int(b.width), h: Int(b.height), isBox: true))
        }
        parts.sort { ($0.y / 12, $0.x) < ($1.y / 12, $1.x) }
        return Reading(parts: parts, ms: Double(DispatchTime.now().uptimeNanoseconds - t0) / 1e6, kept: kept, unread: unread)
    }

    private func find(_ p: Patch, in gray: Gray, x: Int, y: Int) -> Int? {
        for i in known.indices.reversed() {
            let k = known[i].patch
            guard abs(k.w - p.w) <= 4, abs(k.h - p.h) <= 4 else { continue }
            var far = 0
            for c in 0..<16 { far += abs(k.sketch[c] - p.sketch[c]) }
            guard far < 16 * 14 else { continue }
            // The box is found a little differently each time.
            for dy in [0, -1, 1, -2, 2, -3, 3] {
                for dx in [0, -1, 1, -2, 2, -3, 3] where gray.shows(k, x: x + dx, y: y + dy) { return i }
            }
        }
        return nil
    }

    /// Reads the new lines, packed under each other in one picture.
    private func learn(_ patches: [Patch]) -> [Int: String] {
        var words: [Int: String] = [:]
        // A packed picture as wide as a screen, a few lines in each row.
        let pad = 10, width = max(700, (patches.map(\.w).max() ?? 0) + 2 * pad)
        var places: [CGRect] = []
        var x = pad, y = pad, row = 0
        for p in patches {
            if x + p.w + pad > width { x = pad; y += row + pad; row = 0 }
            places.append(CGRect(x: x, y: y, width: p.w, height: p.h))
            x += p.w + 4 * pad
            row = max(row, p.h)
        }
        let height = y + row + pad
        var sheet = [UInt8](repeating: 0, count: width * height)
        for (p, at) in zip(patches, places) {
            // The line's own background around it: its most common edge value.
            let edge = Self.edge(p)
            let ax = Int(at.minX), ay = Int(at.minY)
            for r in max(0, ay - pad / 2)..<min(height, ay + p.h + pad / 2) {
                for c in max(0, ax - pad)..<min(width, ax + p.w + pad) { sheet[r * width + c] = edge }
            }
            for r in 0..<p.h { for c in 0..<p.w { sheet[(ay + r) * width + ax + c] = p.gray[r * p.w + c] } }
        }
        guard let data = CGDataProvider(data: Data(sheet) as CFData),
              let image = CGImage(width: width, height: height, bitsPerComponent: 8, bitsPerPixel: 8, bytesPerRow: width, space: CGColorSpaceCreateDeviceGray(),
                                  bitmapInfo: CGBitmapInfo(rawValue: CGImageAlphaInfo.none.rawValue), provider: data, decode: nil, shouldInterpolate: false, intent: .defaultIntent),
              let found = TextReader.read(image) else { return [:] }
        for (n, at) in places.enumerated() {
            let here = found.filter { at.insetBy(dx: -4, dy: -4).contains(CGPoint(x: $0.x + $0.w / 2, y: $0.y + $0.h / 2)) }.sorted { $0.x < $1.x }
            words[n] = here.map(\.s).joined(separator: " ")
        }
        lock.withLock {
            for (n, p) in patches.enumerated() { known.append(Known(words: words[n] ?? "", patch: p, used: tick)) }
            if known.count > Self.maxKnown { known = Array(known.sorted { $0.used < $1.used }.suffix(Self.maxKnown * 3 / 4)) }
        }
        return words
    }

    private static func edge(_ p: Patch) -> UInt8 {
        var count = [Int](repeating: 0, count: 32)
        for c in 0..<p.w { count[Int(p.gray[c]) / 8] += 1; count[Int(p.gray[(p.h - 1) * p.w + c]) / 8] += 1 }
        return UInt8(min(255, (count.indices.max { count[$0] < count[$1] } ?? 0) * 8 + 4))
    }

    private static func pixels(_ b: CGRect, _ image: CVPixelBuffer, pad: Double) -> CGRect {
        let w = Double(CVPixelBufferGetWidth(image)), h = Double(CVPixelBufferGetHeight(image))
        return CGRect(x: b.minX * w - pad, y: (1 - b.maxY) * h - pad, width: b.width * w + 2 * pad, height: b.height * h + 2 * pad)
            .integral.intersection(CGRect(x: 0, y: 0, width: w, height: h))
    }

    private static func lines(_ image: CVPixelBuffer) -> [CGRect] {
        let r = VNDetectTextRectanglesRequest()
        try? VNImageRequestHandler(cvPixelBuffer: image).perform([r])
        return (r.results ?? []).map { pixels($0.boundingBox, image, pad: 4) }
    }

    /// Everything drawn that stands apart from its surroundings: connected
    /// small squares of the picture that are not one flat colour.
    static func shapes(_ g: Gray) -> [CGRect] {
        let cell = 4, cols = g.w / cell, rows = g.h / cell
        guard cols > 2, rows > 2 else { return [] }
        var drawn = [Bool](repeating: false, count: cols * rows)
        g.bytes.withUnsafeBufferPointer { b in
            for r in 0..<rows {
                for c in 0..<cols {
                    var low = 255, high = 0
                    for y in stride(from: r * cell, to: r * cell + cell, by: 1) {
                        let at = y * g.w + c * cell
                        // One pixel into the next square: an edge between two is found too.
                        for x in 0..<(c + 1 < cols ? cell + 1 : cell) { let v = Int(b[at + x]); low = min(low, v); high = max(high, v) }
                    }
                    drawn[r * cols + c] = high - low > 40
                }
            }
        }
        var out: [CGRect] = [], stack: [Int] = []
        for start in 0..<(cols * rows) where drawn[start] {
            drawn[start] = false
            stack.append(start)
            var minC = cols, maxC = 0, minR = rows, maxR = 0, n = 0
            while let i = stack.popLast() {
                let c = i % cols, r = i / cols
                minC = min(minC, c); maxC = max(maxC, c); minR = min(minR, r); maxR = max(maxR, r)
                n += 1
                for y in max(0, r - 1)...min(rows - 1, r + 1) {
                    for x in max(0, c - 1)...min(cols - 1, c + 1) where drawn[y * cols + x] { drawn[y * cols + x] = false; stack.append(y * cols + x) }
                }
            }
            let w = maxC - minC + 1, h = maxR - minR + 1
            // Not a speck, a line between two parts, or the outline of a card.
            guard w >= 3, h >= 3, w <= h * 8, h <= w * 8, n * 5 >= w * h else { continue }
            out.append(CGRect(x: minC * cell, y: minR * cell, width: w * cell, height: h * cell))
        }
        return Array(out.sorted { $0.width * $0.height > $1.width * $1.height }.prefix(100))
    }

    /// Reads the whole picture once, slowly, for lines the quick search did
    /// not find. For a screen that stands still for a moment.
    func lookAgain(_ picture: CVPixelBuffer) {
        guard let gray = Gray(picture), let image = CIContextHolder.shared.image(picture), let all = TextReader.read(image) else { return }
        let found = Self.lines(picture)
        let missed = all.filter { l in !found.contains { $0.contains(CGPoint(x: l.x + l.w / 2, y: l.y + l.h / 2)) } && l.w > 9 && l.h > 7 }
        lock.withLock {
            overlooked = missed.compactMap { l in
                guard l.x >= 0, l.y >= 0, l.x + l.w <= gray.w, l.y + l.h <= gray.h else { return nil }
                return (l.s, l.x, l.y, gray.patch(l.x, l.y, l.w, l.h))
            }
        }
    }
}

private final class CIContextHolder: @unchecked Sendable {
    static let shared = CIContextHolder()
    private let context = CIContext(options: [.cacheIntermediates: false])
    func image(_ p: CVPixelBuffer) -> CGImage? {
        let i = CIImage(cvPixelBuffer: p)
        return context.createCGImage(i, from: i.extent)
    }
}
