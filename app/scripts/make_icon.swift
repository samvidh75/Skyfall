#!/usr/bin/env swift
// Draws Bossmouse's icon: a champagne-gold mouse pointer with two ears and a
// fine tail, on ink.
// Usage: swift app/scripts/make_icon.swift [output.icns] [preview.png]
// The same outline is `MouseShape` in app/Sources/SkyfallClient/UI/BuddyViews.swift.
import AppKit

let out = CommandLine.arguments.count > 1 ? CommandLine.arguments[1] : "app/Resources/AppIcon.icns"
let preview = CommandLine.arguments.count > 2 ? CommandLine.arguments[2] : nil
let space = CGColorSpace(name: CGColorSpace.sRGB)!

func rgb(_ hex: UInt32, _ a: CGFloat = 1) -> CGColor {
    CGColor(srgbRed: CGFloat((hex >> 16) & 255) / 255, green: CGFloat((hex >> 8) & 255) / 255, blue: CGFloat(hex & 255) / 255, alpha: a)
}
func p(_ x: CGFloat, _ y: CGFloat) -> CGPoint { CGPoint(x: x, y: y) }
func gradient(_ colors: [CGColor]) -> CGGradient { CGGradient(colorsSpace: space, colors: colors as CFArray, locations: nil)! }

// In a 100 x 100 box, y down, the tip straight up.
let body: CGPath = {
    let corners: [(CGPoint, CGFloat)] = [(p(50, 0), 7), (p(84, 84), 9), (p(50, 68), 10), (p(16, 84), 9)]
    let m = CGMutablePath()
    m.move(to: p(33, 42))
    for (n, c) in corners.enumerated() {
        m.addArc(tangent1End: c.0, tangent2End: corners[(n + 1) % corners.count].0, radius: c.1)
    }
    m.closeSubpath()
    return m
}()
func ears(gap: CGFloat) -> CGPath {
    let clear = body.union(body.copy(strokingWithWidth: gap, lineCap: .round, lineJoin: .round, miterLimit: 2))
    func ear(_ x: CGFloat) -> CGPath { CGPath(ellipseIn: CGRect(x: x - 17, y: 31, width: 34, height: 34), transform: nil) }
    return ear(17).union(ear(83)).subtracting(clear)
}
func tail(width: CGFloat) -> CGPath {
    let t = CGMutablePath()
    t.move(to: p(50, 76))
    t.addCurve(to: p(64, 100), control1: p(50, 90), control2: p(52, 100))
    return t.copy(strokingWithWidth: width, lineCap: .round, lineJoin: .round, miterLimit: 1)
}

func draw(_ px: Int) -> NSBitmapImageRep {
    let s = CGFloat(px), small = px < 64
    let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: px, pixelsHigh: px, bitsPerSample: 8, samplesPerPixel: 4,
                               hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
    let c = NSGraphicsContext(bitmapImageRep: rep)!.cgContext
    c.translateBy(x: 0, y: s)
    c.scaleBy(x: s / 1024, y: -s / 1024)

    let tile = CGPath(roundedRect: CGRect(x: 100, y: 100, width: 824, height: 824), cornerWidth: 186, cornerHeight: 186, transform: nil)
    c.saveGState()
    c.setShadow(offset: CGSize(width: 0, height: -s * 0.01), blur: s * 0.022, color: rgb(0x000000, 0.35))
    c.addPath(tile); c.setFillColor(rgb(0x100D16)); c.fillPath()
    c.restoreGState()
    c.saveGState()
    c.addPath(tile); c.clip()
    c.drawRadialGradient(gradient([rgb(0x2B2635), rgb(0x100D16)]), startCenter: p(400, 230), startRadius: 0,
                         endCenter: p(400, 230), endRadius: 860, options: .drawsAfterEndLocation)
    if !small {  // light on the top edge
        c.addPath(tile.copy(strokingWithWidth: 5, lineCap: .round, lineJoin: .round, miterLimit: 1)); c.clip()
        c.drawLinearGradient(gradient([rgb(0xFFFFFF, 0.24), rgb(0xFFFFFF, 0)]), start: p(512, 100), end: p(512, 560), options: [])
    }
    c.restoreGState()

    // Small sizes get a wider gap, a thicker tail and a larger mark.
    let parts = [ears(gap: small ? 10 : 7), tail(width: small ? 8 : 5), body]
    var tilt = CGAffineTransform(rotationAngle: -.pi / 5.2)
    let box = parts[0].union(parts[1]).union(body).copy(using: &tilt)!.boundingBoxOfPath
    let k = (small ? 660 : 570) / max(box.width, box.height)
    var place = tilt.concatenating(CGAffineTransform(translationX: -box.midX, y: -box.midY))
        .concatenating(CGAffineTransform(scaleX: k, y: k)).concatenating(CGAffineTransform(translationX: 512, y: 512))
    let colors: [[UInt32]] = [[0xF0B94A, 0xB9792A], [0xD79B3C, 0xD79B3C], [0xFFF6DF, 0xF2C15A]]
    if !small { c.setShadow(offset: CGSize(width: 0, height: -s * 0.008), blur: s * 0.022, color: rgb(0x000000, 0.4)) }
    c.beginTransparencyLayer(auxiliaryInfo: nil)
    for (path, tone) in zip(parts, colors) {
        let shape = path.copy(using: &place)!, b = shape.boundingBoxOfPath
        c.saveGState()
        c.addPath(shape); c.clip()
        c.drawLinearGradient(gradient(tone.map { rgb($0) }), start: p(b.minX, b.minY), end: p(b.minX + b.width * 0.6, b.maxY),
                             options: [.drawsBeforeStartLocation, .drawsAfterEndLocation])
        c.restoreGState()
    }
    c.endTransparencyLayer()
    return rep
}

let dir = URL(fileURLWithPath: NSTemporaryDirectory()).appendingPathComponent("Bossmouse-\(ProcessInfo.processInfo.processIdentifier).iconset")
try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
for pt in [16, 32, 128, 256, 512] {
    for scale in [1, 2] {
        let name = "icon_\(pt)x\(pt)\(scale == 2 ? "@" + "2x" : "").png"
        try draw(pt * scale).representation(using: .png, properties: [:])!.write(to: dir.appendingPathComponent(name))
    }
}
let tool = Process()
tool.executableURL = URL(fileURLWithPath: "/usr/bin/iconutil")
tool.arguments = ["-c", "icns", dir.path, "-o", out]
try tool.run(); tool.waitUntilExit()
if let preview { try draw(1024).representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: preview)) }
try? FileManager.default.removeItem(at: dir)
exit(tool.terminationStatus)
