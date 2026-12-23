import AppKit
import SwiftUI

/// Bossmouse's mark: a mouse pointer with two ears and a tail. The tip is the
/// action point: it sits at the middle of the rect and the body hangs down and
/// right. The same outline as the app icon (app/scripts/make_icon.swift).
public struct MouseShape: Shape {
    public enum Part: Sendable { case all, body, ears, tail }
    let part: Part
    let scale: CGFloat  // of the 100-unit drawing, per point of the rect's shorter side
    let whole: Bool  // true: the whole mark fills the rect instead
    public init(_ part: Part = .all, scale: CGFloat = 0.0105, whole: Bool = false) {
        self.part = part
        self.scale = scale
        self.whole = whole
    }

    private static let bodyPath: CGPath = {
        let corners: [(CGPoint, CGFloat)] = [(CGPoint(x: 50, y: 0), 7), (CGPoint(x: 84, y: 84), 9), (CGPoint(x: 50, y: 68), 10), (CGPoint(x: 16, y: 84), 9)]
        let m = CGMutablePath()
        m.move(to: CGPoint(x: 33, y: 42))
        for (n, c) in corners.enumerated() {
            m.addArc(tangent1End: c.0, tangent2End: corners[(n + 1) % corners.count].0, radius: c.1)
        }
        m.closeSubpath()
        return m
    }()
    private static let earsPath: CGPath = {
        let clear = bodyPath.union(bodyPath.copy(strokingWithWidth: 7, lineCap: .round, lineJoin: .round, miterLimit: 2))
        func ear(_ x: CGFloat) -> CGPath { CGPath(ellipseIn: CGRect(x: x - 17, y: 31, width: 34, height: 34), transform: nil) }
        return ear(17).union(ear(83)).subtracting(clear)
    }()
    private static let tailPath: CGPath = {
        let t = CGMutablePath()
        t.move(to: CGPoint(x: 50, y: 76))
        t.addCurve(to: CGPoint(x: 64, y: 100), control1: CGPoint(x: 50, y: 90), control2: CGPoint(x: 52, y: 100))
        return t.copy(strokingWithWidth: 5, lineCap: .round, lineJoin: .round, miterLimit: 1)
    }()
    private static let allPath = bodyPath.union(earsPath).union(tailPath)
    static let nose = CGPoint(x: 50, y: bodyPath.boundingBoxOfPath.minY)

    static func outline(_ part: Part) -> CGPath {
        switch part {
        case .all: allPath
        case .body: bodyPath
        case .ears: earsPath
        case .tail: tailPath
        }
    }

    /// The drawing placed for `rect`.
    public static func transform(in rect: CGRect, scale: CGFloat, whole: Bool) -> CGAffineTransform {
        var tilt = CGAffineTransform(rotationAngle: -.pi / 5.2)
        if whole {
            let box = outline(.all).copy(using: &tilt)!.boundingBoxOfPath
            let k = min(rect.width / box.width, rect.height / box.height)
            return tilt.concatenating(CGAffineTransform(translationX: -box.midX, y: -box.midY))
                .concatenating(CGAffineTransform(scaleX: k, y: k))
                .concatenating(CGAffineTransform(translationX: rect.midX, y: rect.midY))
        }
        let k = min(rect.width, rect.height) * scale
        return CGAffineTransform(translationX: -nose.x, y: -nose.y).concatenating(tilt)
            .concatenating(CGAffineTransform(scaleX: k, y: k))
            .concatenating(CGAffineTransform(translationX: rect.midX, y: rect.midY))
    }

    public static func cgPath(_ part: Part, in rect: CGRect, whole: Bool = true) -> CGPath {
        var t = transform(in: rect, scale: 0.0105, whole: whole)
        return outline(part).copy(using: &t)!
    }

    public func path(in rect: CGRect) -> Path {
        Path(Self.outline(part)).applying(Self.transform(in: rect, scale: scale, whole: whole))
    }
}

/// The mark in its colours: champagne gold with an ink edge, readable on any page.
public struct MouseMark: View {
    var whole: Bool
    var line: CGFloat
    public init(whole: Bool = true, line: CGFloat = 1.6) {
        self.whole = whole
        self.line = line
    }
    public var body: some View {
        ZStack {
            MouseShape(whole: whole).stroke(Theme.Palette.stratos, style: StrokeStyle(lineWidth: line * 2, lineJoin: .round))
            MouseShape(whole: whole).fill(Theme.Palette.stratos)
            MouseShape(.ears, whole: whole).fill(Theme.Palette.goldDeep)
            MouseShape(.tail, whole: whole).fill(Theme.Palette.goldDeep)
            MouseShape(.body, whole: whole).fill(LinearGradient(colors: [Theme.Palette.ivory, Theme.Palette.cheese], startPoint: .topLeading, endPoint: .bottomTrailing))
        }
        .accessibilityHidden(true)
    }
}

/// Inner glyph: pause bars, check or "!".
struct BuddyGlyph: View {
    let state: BuddyState
    var body: some View {
        Group {
            switch state {
            case .paused, .waiting:
                HStack(spacing: 2.2) {
                    RoundedRectangle(cornerRadius: 0.8).frame(width: 2.2, height: 7)
                    RoundedRectangle(cornerRadius: 0.8).frame(width: 2.2, height: 7)
                }
            case .error:
                Text("!").font(.system(size: 10, weight: .heavy))
            case .done:
                Image(systemName: "checkmark").font(.system(size: 7.5, weight: .heavy))
            default:
                EmptyView()
            }
        }
        .foregroundStyle(.white)
        .padding(3)
        .background { if state == .paused || state == .waiting || state == .error || state == .done { Circle().fill(state.dot) } }
        .position(x: 34, y: 38)
        .transition(.scale.combined(with: .opacity))
    }
}

/// The companion with its state effects. 28 x 28; the nose, its action point,
/// is the centre (14, 14) and the body hangs out down and right.
public struct BuddyView: View {
    public let state: BuddyState
    public var micLevel: Double = 0
    public var time: Double = 0
    public var breath: Double = 0
    public var burst: Double? = nil  // seconds since a done burst started

    public init(state: BuddyState, micLevel: Double = 0, time: Double = 0, breath: Double = 0, burst: Double? = nil) {
        self.state = state
        self.micLevel = micLevel
        self.time = time
        self.breath = breath
        self.burst = burst
    }

    var glow: (Color, CGFloat, CGFloat) {
        switch state {
        case .waiting, .paused: return (Theme.Palette.hold.opacity(0.45), 7, 4)
        case .error: return (Theme.Palette.cutaway.opacity(0.4), 6, 4)
        case .working: return (Theme.Palette.cheese.opacity(0.55), 10, 6)
        default: return (Theme.Palette.cheese.opacity(0.40), 6, 4)
        }
    }

    public var body: some View {
        let reduce = Theme.Motion.reduce
        ZStack {
            if state == .listening {
                let lv = micLevel
                Circle().stroke(Theme.Palette.cheese, lineWidth: 1.6)
                    .frame(width: 22, height: 22)
                    .scaleEffect(reduce ? 1.3 : 1 + lv * 0.9)
                    .opacity(reduce ? 0.2 + lv * 0.5 : 0.55)
                    .position(x: 14, y: 14)
                if !reduce {
                    Circle().stroke(Theme.Palette.cheese, lineWidth: 1.2)
                        .frame(width: 22, height: 22)
                        .scaleEffect(1.3 + lv * 1.3)
                        .opacity(0.22)
                        .position(x: 14, y: 14)
                }
            }
            if let b = burst, b < 0.6 {
                Circle().stroke(Theme.Palette.landed, lineWidth: 2)
                    .frame(width: 22, height: 22)
                    .scaleEffect(0.6 + 1.6 * (b / 0.6))
                    .opacity(0.5 * (1 - b / 0.6))
                    .position(x: 14, y: 14)
            }
            MouseShape().stroke(.white.opacity(0.95), style: StrokeStyle(lineWidth: Theme.Accessibility.increaseContrast ? 6 : 4.4, lineJoin: .round))
            MouseMark(whole: false, line: 1.3)
            BuddyGlyph(state: state)
        }
        .frame(width: 28, height: 28)
        .compositingGroup()
        .shadow(color: glow.0, radius: glow.1, y: glow.2)
        .scaleEffect(1 + 0.035 * breath, anchor: UnitPoint(x: 0.5, y: 0.5))
        .animation(.easeInOut(duration: Theme.Duration.fast), value: state)
        .accessibilityHidden(true)
    }
}

/// Capsule under the buddy: state dot, word, stop button.
public struct LabelPill: View {
    public let state: BuddyState
    public let text: String
    public var time: Double = 0
    public var onStop: () -> Void

    public init(state: BuddyState, text: String, time: Double = 0, onStop: @escaping () -> Void) {
        self.state = state
        self.text = text
        self.time = time
        self.onStop = onStop
    }

    public var body: some View {
        HStack(spacing: 7) {
            Circle().fill(state.dot).frame(width: 6, height: 6)
                .opacity(state == .listening ? 0.55 + 0.45 * cos(2 * .pi * time / 1.2) : 1)
            labelText
            Button(action: onStop) {
                ZStack {
                    Circle().fill(Theme.Palette.ink.opacity(0.10))
                    RoundedRectangle(cornerRadius: 1.5).fill(Theme.Palette.ink).frame(width: 7, height: 7)
                }
                .frame(width: 18, height: 18)
            }
            .buttonStyle(.plain)
            .accessibilityLabel("Stop task")
        }
        .padding(.leading, 10)
        .padding(.trailing, 4)
        .frame(height: 26)
        .floatingSurface(Capsule(), material: .ultraThinMaterial)
        .fixedSize()
        .accessibilityElement(children: .combine)
        .accessibilityLabel("Bossmouse, \(text)")
    }

    @ViewBuilder var labelText: some View {
        let t = Text(text).font(Theme.Typography.label).foregroundStyle(Theme.Palette.ink)
        if state == .thinking && !Theme.Motion.reduce {
            let phase = time.truncatingRemainder(dividingBy: 1.1) / 1.1
            t.overlay(
                LinearGradient(stops: [.init(color: .clear, location: max(0, phase - 0.25)),
                                       .init(color: Theme.Palette.sky, location: phase),
                                       .init(color: .clear, location: min(1, phase + 0.25))],
                               startPoint: .leading, endPoint: .trailing)
                    .mask(t)
            )
        } else {
            t.contentTransition(.interpolate)
        }
    }
}

/// Countdown ring + summary + Cancel / Now. Replaces the label pill.
public struct ConfirmPill: View {
    public let summary: String
    public let remaining: Double
    public let total: Double
    public var hovering = false
    public var onApprove: (BuddyModel.ConfirmSource) -> Void
    public var onCancel: () -> Void

    public init(summary: String, remaining: Double, total: Double, hovering: Bool = false,
                onApprove: @escaping (BuddyModel.ConfirmSource) -> Void, onCancel: @escaping () -> Void)
    {
        self.summary = summary
        self.remaining = remaining
        self.total = total
        self.hovering = hovering
        self.onApprove = onApprove
        self.onCancel = onCancel
    }

    public var body: some View {
        let secs = Int(remaining.rounded(.up))
        HStack(spacing: 8) {
            ZStack {
                Circle().stroke(hovering ? Theme.Palette.hold.opacity(0.2) : Theme.Palette.ink.opacity(0.12), lineWidth: 2.2)
                Circle().trim(from: 0, to: total > 0 ? remaining / total : 0)
                    .stroke(Theme.Palette.hold, style: StrokeStyle(lineWidth: 2.2, lineCap: .round))
                    .rotationEffect(.degrees(-90))
                Text("\(secs)").font(Theme.Typography.monoStrong).foregroundStyle(Theme.Palette.ink)
            }
            .frame(width: 22, height: 22)
            Text(summary).font(Theme.Typography.label).foregroundStyle(Theme.Palette.ink).lineLimit(1)
            Text("Expires in \(secs) s").font(Theme.Typography.callout.monospacedDigit()).foregroundStyle(Theme.Palette.ink2)
            Rectangle().fill(Theme.Palette.hairlineStrong).frame(width: 0.5, height: 18)
            Button("Cancel", action: onCancel)
                .buttonStyle(PillTextButton(color: Theme.Palette.ink, filled: true))
                .keyboardShortcut(.cancelAction)
            // No Return shortcut: a Return still on its way from the agent's
            // own typed line must never approve. Esc still cancels.
            Button("Approve") { onApprove(Self.buttonSource()) }
                .buttonStyle(PillTextButton(color: Theme.Palette.cheese, filled: false))
        }
        .padding(.leading, 6)
        .padding(.trailing, 6)
        .frame(height: 34)
        .floatingSurface(Capsule(), material: .ultraThinMaterial)
        .fixedSize()
        .accessibilityElement(children: .contain)
        .accessibilityLabel("Bossmouse wants to \(summary.lowercased()). Approval expires in \(secs) seconds")
        .accessibilityAction(named: "Cancel", onCancel)
        .accessibilityAction(named: "Do it now") { onApprove(.accessibility) }
    }

    /// A click, or a key on the focused button (full keyboard access).
    static func buttonSource() -> BuddyModel.ConfirmSource {
        switch (NSApp as NSApplication?)?.currentEvent?.type {
        case .keyDown?, .keyUp?: return .key
        default: return .click
        }
    }
}

struct PillTextButton: ButtonStyle {
    let color: Color
    let filled: Bool
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(Theme.Typography.label)
            .foregroundStyle(color)
            .padding(.horizontal, 9)
            .frame(height: 22)
            .background(Capsule().fill(filled ? Theme.Palette.ink.opacity(configuration.isPressed ? 0.14 : 0.07) : .clear))
            .contentShape(Capsule())
    }
}

/// Rounded bubble with a tail toward the buddy.
public struct BubbleShape: Shape {
    public var tailOnLeft: Bool
    public func path(in r: CGRect) -> Path {
        let tail: CGFloat = 8
        let rect = CGRect(x: tailOnLeft ? r.minX + tail : r.minX, y: r.minY, width: r.width - tail, height: r.height)
        var p = Path(roundedRect: rect, cornerRadius: min(Theme.Radius.bubble, rect.height / 2), style: .continuous)
        let cy = r.midY
        if tailOnLeft {
            p.move(to: CGPoint(x: rect.minX + 1, y: cy - 5))
            p.addQuadCurve(to: CGPoint(x: r.minX, y: cy), control: CGPoint(x: rect.minX - 2, y: cy - 1))
            p.addQuadCurve(to: CGPoint(x: rect.minX + 1, y: cy + 5), control: CGPoint(x: rect.minX - 2, y: cy + 1))
        } else {
            p.move(to: CGPoint(x: rect.maxX - 1, y: cy - 5))
            p.addQuadCurve(to: CGPoint(x: r.maxX, y: cy), control: CGPoint(x: rect.maxX + 2, y: cy - 1))
            p.addQuadCurve(to: CGPoint(x: rect.maxX - 1, y: cy + 5), control: CGPoint(x: rect.maxX + 2, y: cy + 1))
        }
        return p
    }
}

public struct SpeechBubble: View {
    public let bubble: BuddyModel.Bubble
    public let time: Double
    public let tailOnLeft: Bool

    public var body: some View {
        let shown = String(bubble.text.prefix(bubble.visible(at: time)))
        HStack(spacing: 1) {
            Text(shown)
                .font(Theme.Typography.bubble)
                .foregroundStyle(bubble.style == .transcript ? Theme.Palette.ink2 : Theme.Palette.ink)
            if bubble.style == .transcript {
                Rectangle().fill(Theme.Palette.cheese).frame(width: 1.5, height: 15)
                    .opacity(time.truncatingRemainder(dividingBy: 1) < 0.5 ? 1 : 0)
            }
        }
        .lineLimit(4)
        .frame(maxWidth: 240 - 24, alignment: .leading)
        .fixedSize(horizontal: false, vertical: true)
        .padding(.vertical, 9)
        .padding(.leading, 12 + (tailOnLeft ? 8 : 0))
        .padding(.trailing, 12 + (tailOnLeft ? 0 : 8))
        .floatingSurface(BubbleShape(tailOnLeft: tailOnLeft), material: .regularMaterial)
        .opacity(bubble.opacity(at: time))
        .offset(y: -4 * (1 - bubble.opacity(at: time)))
        .accessibilityHidden(true)
    }
}
