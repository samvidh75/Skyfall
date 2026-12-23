import ApplicationServices
import CoreGraphics
import Foundation
import SkyfallCore

/// Where OS events go.
public enum PostTarget: Hashable, Sendable {
    /// The HID event stream (drive mode): moves the real pointer.
    case system
    /// One process (background mode): the real pointer does not move.
    case process(pid_t)
}

public protocol EventPoster: AnyObject {
    func post(_ e: OSEvent, to target: PostTarget) throws
}

public enum PostError: Error, CustomStringConvertible, Equatable {
    case createFailed(String)
    case noPostAccess
    public var description: String {
        switch self {
        case .createFailed(let k): return "could not create \(k) event"
        case .noPostAccess: return "no permission to post events (Accessibility)"
        }
    }
}

/// Records events instead of posting them (dry-run and tests).
public final class RecordingPoster: EventPoster {
    public private(set) var log: [(OSEvent, PostTarget)] = []
    public init() {}
    public func post(_ e: OSEvent, to target: PostTarget) throws { log.append((e, target)) }
    public func clear() { log.removeAll() }
}

/// Builds CGEvents tagged with `Skyfall.eventTag` and posts them.
public final class CGEventPoster: EventPoster {
    let source: CGEventSource?
    /// Last position we sent to each target, used for button events without coordinates.
    var lastPoint: [PostTarget: CGPoint] = [:]

    /// The window being worked in, when it is not simply the one on screen.
    var workWindow: WorkWindow?
    /// One number per press, so the app sees move, down and up as one gesture.
    private var gesture: Int64 = 0

    public init() {
        source = CGEventSource(stateID: .privateState)
        source?.userData = Skyfall.eventTag
        // Let our events through right after real user input.
        source?.localEventsSuppressionInterval = 0
    }

    public static var canPost: Bool { CGPreflightPostEventAccess() }

    /// The target app's on-screen window under `p`, else its frontmost normal window.
    public static func windowID(pid: pid_t, at p: CGPoint) -> CGWindowID? { window(pid: pid, at: p)?.id }

    static func window(pid: pid_t, at p: CGPoint) -> WorkWindow? {
        guard let info = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID) as? [[String: Any]] else {
            return nil
        }
        var fallback: WorkWindow?
        for w in info {
            guard (w[kCGWindowOwnerPID as String] as? pid_t) == pid, (w[kCGWindowLayer as String] as? Int) == 0,
                let id = w[kCGWindowNumber as String] as? CGWindowID,
                let b = w[kCGWindowBounds as String] as? [String: CGFloat]
            else { continue }
            let r = CGRect(x: b["X"] ?? 0, y: b["Y"] ?? 0, width: b["Width"] ?? 0, height: b["Height"] ?? 0)
            let found = WorkWindow(pid: pid, id: id, frame: r)
            if r.contains(p) { return found }
            if fallback == nil { fallback = found }
        }
        return fallback
    }

    func tag(_ ev: CGEvent, flags: UInt64) {
        ev.setIntegerValueField(.eventSourceUserData, value: Skyfall.eventTag)
        ev.flags = CGEventFlags(rawValue: flags)
    }

    func deliver(_ ev: CGEvent, _ target: PostTarget) {
        switch target {
        case .system: ev.post(tap: .cghidEventTap)
        case .process(let pid):
            if ev.type == .keyDown || ev.type == .keyUp { SkyLight.postKey(ev, to: pid) } else { SkyLight.post(ev, to: pid) }
        }
    }

    /// What the window server writes on a real mouse event for a window.
    /// Events posted to a process skip its hit test, so it is written here.
    private func address(_ ev: CGEvent, pid: pid_t, window: WorkWindow, at p: CGPoint, phase: Int64, button: MouseButton) {
        SkyLight.set(ev, field: 0, phase)
        SkyLight.set(ev, field: 3, button == .left ? 0 : button == .right ? 1 : 2)
        SkyLight.set(ev, field: 40, Int64(pid))
        for field: UInt32 in [51, 91, 92] { SkyLight.set(ev, field: field, Int64(window.id)) }
        SkyLight.set(ev, field: 58, gesture)
        SkyLight.set(ev, windowPoint: p.x < 0 ? p : CGPoint(x: p.x - window.frame.minX, y: p.y - window.frame.minY))
    }

    /// Before the first press in an app behind the user's: let it count its
    /// window as active, and give Chromium the harmless press outside the
    /// page that it wants before it believes a click (Cua Driver's recipe).
    private func prepare(pid: pid_t, window: WorkWindow, at p: CGPoint, button: MouseButton) {
        gesture = Int64(DispatchTime.now().uptimeNanoseconds % 1_000_000_000)
        guard SkyLight.available else { return }
        if SkyLight.isFront(pid) != true, SkyLight.focusWithoutRaise(pid: pid, window: window.id) { usleep(50_000) }
        guard button == .left, SecureFieldMask.isChromium(pid) else { return }
        let steps: [(CGEventType, CGPoint, Int64, Int64, useconds_t)] = [
            (.mouseMoved, p, 2, 0, 15_000), (.leftMouseDown, CGPoint(x: -1, y: -1), 1, 1, 1_000),
            (.leftMouseUp, CGPoint(x: -1, y: -1), 2, 1, 100_000),
        ]
        for (type, at, phase, count, rest) in steps {
            guard let ev = CGEvent(mouseEventSource: source, mouseType: type, mouseCursorPosition: at, mouseButton: .left) else { return }
            ev.setIntegerValueField(.mouseEventClickState, value: count)
            ev.setIntegerValueField(.mouseEventSubtype, value: 3)
            address(ev, pid: pid, window: window, at: at, phase: phase, button: .left)
            tag(ev, flags: 0)
            SkyLight.post(ev, to: pid)
            usleep(rest)
        }
    }

    func workingWindow(_ pid: pid_t, at p: CGPoint) -> WorkWindow? {
        if let workWindow, workWindow.pid == pid { return workWindow }
        return Self.window(pid: pid, at: p)
    }

    func mouseTypes(_ b: MouseButton) -> (down: CGEventType, up: CGEventType, drag: CGEventType, cg: CGMouseButton) {
        switch b {
        case .left: return (.leftMouseDown, .leftMouseUp, .leftMouseDragged, .left)
        case .right: return (.rightMouseDown, .rightMouseUp, .rightMouseDragged, .right)
        case .middle: return (.otherMouseDown, .otherMouseUp, .otherMouseDragged, .center)
        }
    }

    func currentPoint(_ target: PostTarget) -> CGPoint {
        if let p = lastPoint[target] { return p }
        return CGEvent(source: nil)?.location ?? .zero
    }

    private var downStrokes: [String: KeyStroke] = [:]

    public func post(_ e: OSEvent, to target: PostTarget) throws {
        let point = (e.x != nil && e.y != nil) ? CGPoint(x: e.x!, y: e.y!) : currentPoint(target)
        switch e.kind {
        case .sleep:
            if e.ms > 0 { usleep(useconds_t(e.ms) * 1000) }
        case .mouseMove, .mouseDown, .mouseUp, .mouseDrag:
            let t = mouseTypes(e.button)
            let type: CGEventType
            switch e.kind {
            case .mouseMove: type = .mouseMoved
            case .mouseDown: type = t.down
            case .mouseUp: type = t.up
            default: type = t.drag
            }
            guard let ev = CGEvent(mouseEventSource: source, mouseType: type, mouseCursorPosition: point, mouseButton: t.cg) else {
                throw PostError.createFailed(e.kind.rawValue)
            }
            if e.kind == .mouseDown || e.kind == .mouseUp {
                ev.setIntegerValueField(.mouseEventClickState, value: Int64(e.clickState))
            }
            if case .process(let pid) = target, let window = workingWindow(pid, at: point) {
                if e.kind == .mouseDown, e.clickState <= 1 { prepare(pid: pid, window: window, at: point, button: e.button) }
                if e.button == .left, e.kind != .mouseDrag, SecureFieldMask.isChromium(pid) { ev.setIntegerValueField(.mouseEventSubtype, value: 3) }
                address(ev, pid: pid, window: window, at: point, phase: e.kind == .mouseMove ? 2 : 3, button: e.button)
            }
            tag(ev, flags: e.flags)
            deliver(ev, target)
            lastPoint[target] = point
        case .keyDown, .keyUp:
            // Character keys follow the user's layout (AZERTY code 0 is "q").
            guard let key = e.key, let stroke = downStrokes[key] ?? KeyboardLayout.shared.resolveStroke(key),
                let ev = CGEvent(keyboardEventSource: source, virtualKey: CGKeyCode(stroke.code), keyDown: e.kind == .keyDown)
            else { throw PostError.createFailed(e.kind.rawValue) }
            tag(ev, flags: e.flags | stroke.flags)
            deliver(ev, target)
            downStrokes[key] = e.kind == .keyDown ? stroke : nil
        case .unicode:
            let units = Array((e.text ?? "").utf16)
            for down in [true, false] {
                guard let ev = CGEvent(keyboardEventSource: source, virtualKey: 0, keyDown: down) else {
                    throw PostError.createFailed("unicode")
                }
                units.withUnsafeBufferPointer { ev.keyboardSetUnicodeString(stringLength: units.count, unicodeString: $0.baseAddress) }
                tag(ev, flags: e.flags)
                deliver(ev, target)
            }
        case .scroll:
            guard let ev = CGEvent(scrollWheelEvent2Source: source, units: .line, wheelCount: 2, wheel1: Int32(e.dy), wheel2: Int32(e.dx), wheel3: 0) else {
                throw PostError.createFailed("scroll")
            }
            ev.location = point
            if case .process(let pid) = target, let window = workingWindow(pid, at: point) {
                address(ev, pid: pid, window: window, at: point, phase: 0, button: .left)
            }
            tag(ev, flags: e.flags)
            deliver(ev, target)
        }
    }
}
