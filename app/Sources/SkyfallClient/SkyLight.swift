import AppKit
import CoreGraphics
import Foundation

/// The window server calls that let a click reach an app behind the user's
/// own: the event is delivered to one process and one window, the app counts
/// the window as active, and nothing is raised, no Space changes and the real
/// pointer stays where it is.
///
/// Method and event fields from Cua Driver (MIT, Copyright (c) 2025 Cua AI,
/// Inc., https://github.com/trycua/cua), whose focus records come from yabai
/// (MIT). See Native/Resources/Notices. These calls are not public: each one is
/// looked up while running, and without them the public route is used.
enum SkyLight {
    private typealias PostFn = @convention(c) (pid_t, CGEvent) -> Void
    private typealias LocationFn = @convention(c) (CGEvent, Double, Double) -> Void
    private typealias FieldFn = @convention(c) (CGEvent, UInt32, Int64) -> Void
    private typealias RecordFn = @convention(c) (UnsafeRawPointer, UnsafePointer<UInt8>) -> Int32
    private typealias FrontFn = @convention(c) (UnsafeMutableRawPointer) -> Int32
    private typealias AuthFn = @convention(c) (CGEvent, UnsafeMutableRawPointer) -> Void
    private typealias MessageFn = @convention(c) (AnyClass, Selector, UnsafeMutableRawPointer, Int32, UInt32) -> UnsafeMutableRawPointer?
    private typealias ProcessFn = @convention(c) (pid_t, UnsafeMutableRawPointer) -> Int32

    private static let library: UnsafeMutableRawPointer? =
        dlopen("/System/Library/PrivateFrameworks/SkyLight.framework/SkyLight", RTLD_LAZY | RTLD_GLOBAL)

    private static func symbol<T>(_ names: String..., as type: T.Type) -> T? {
        _ = library
        for name in names {
            // -2 is RTLD_DEFAULT: every loaded library.
            if let p = dlsym(UnsafeMutableRawPointer(bitPattern: -2), name) { return unsafeBitCast(p, to: type) }
        }
        return nil
    }

    private static let postFn = symbol("SLEventPostToPid", as: PostFn.self)
    private static let locationFn = symbol("CGEventSetWindowLocation", as: LocationFn.self)
    private static let fieldFn = symbol("SLEventSetIntegerValueField", as: FieldFn.self)
    private static let recordFn = symbol("SLPSPostEventRecordTo", as: RecordFn.self)
    private static let frontFn = symbol("_SLPSGetFrontProcess", "SLPSGetFrontProcess", as: FrontFn.self)
    private static let processFn = symbol("GetProcessForPID", as: ProcessFn.self)

    private static let authFn = symbol("SLEventSetAuthenticationMessage", as: AuthFn.self)
    private static let messageFn = symbol("objc_msgSend", as: MessageFn.self)
    private static let messageMaker = NSSelectorFromString("messageWithEventRecord:pid:version:")
    /// macOS 15 and later: Chromium takes a posted key only with this message.
    private static let messageClass: AnyClass? = {
        _ = library
        guard let c: AnyClass = NSClassFromString("SLSEventAuthenticationMessage"), let meta: AnyClass = object_getClass(c),
              class_respondsToSelector(meta, messageMaker) else { return nil }
        return c
    }()

    static var available: Bool { postFn != nil }
    static var canFocusWithoutRaise: Bool { recordFn != nil && processFn != nil }

    /// Chromium ignores events posted the public way: they skip the window
    /// server's activity tracking.
    static func post(_ event: CGEvent, to pid: pid_t) {
        if let postFn { postFn(pid, event) } else { event.postToPid(pid) }
    }

    static func postKey(_ event: CGEvent, to pid: pid_t) {
        guard let postFn else { return event.postToPid(pid) }
        if let messageClass, let messageFn, let authFn {
            // The event's own record: {CFRuntimeBase, uint32, record *}.
            let raw = UnsafeRawPointer(Unmanaged.passUnretained(event).toOpaque())
            if let record = raw.loadUnaligned(fromByteOffset: 24, as: UnsafeMutableRawPointer?.self),
               let message = messageFn(messageClass, messageMaker, record, pid, 0) {
                authFn(event, message)
            }
        }
        postFn(pid, event)
    }

    static func set(_ event: CGEvent, field: UInt32, _ value: Int64) {
        if let fieldFn { fieldFn(event, field, value) } else if let f = CGEventField(rawValue: field) { event.setIntegerValueField(f, value: value) }
    }

    static func set(_ event: CGEvent, windowPoint p: CGPoint) { locationFn?(event, p.x, p.y) }

    /// The record AppKit reads as "this app became active" or "inactive",
    /// for one window. It goes to that process only.
    static func record(window: CGWindowID, active: Bool) -> [UInt8] {
        var b = [UInt8](repeating: 0, count: 0xF8)
        b[0x04] = 0xF8
        b[0x08] = 0x0D
        withUnsafeBytes(of: window.littleEndian) { for (i, v) in $0.enumerated() { b[0x3C + i] = v } }
        b[0x8A] = active ? 0x01 : 0x02
        return b
    }

    private static func serial(_ pid: pid_t) -> [UInt32]? {
        var psn: [UInt32] = [0, 0]
        guard let processFn, processFn(pid, &psn) == 0 else { return nil }
        return psn
    }

    /// Let `pid` count `window` as active without raising it. The user's app
    /// is told nothing, so their typing keeps going to it.
    @discardableResult
    static func focusWithoutRaise(pid: pid_t, window: CGWindowID, active: Bool = true) -> Bool {
        guard let recordFn, let psn = serial(pid) else { return false }
        return recordFn(psn, record(window: window, active: active)) == 0
    }

    /// Does the window server have `pid` in front? nil: it cannot say.
    static func isFront(_ pid: pid_t) -> Bool? {
        var front: [UInt32] = [0, 0]
        guard let frontFn, frontFn(&front) == 0, let psn = serial(pid) else { return nil }
        return front == psn
    }
}

/// The window Bossmouse works in, when it is not simply what is on screen.
public struct WorkWindow: Equatable, Sendable {
    public var pid: pid_t
    public var id: CGWindowID
    /// Quartz points.
    public var frame: CGRect
    public init(pid: pid_t, id: CGWindowID, frame: CGRect) {
        self.pid = pid
        self.id = id
        self.frame = frame
    }

    struct Listed {
        var id: CGWindowID
        var pid: pid_t
        var frame: CGRect
        var onScreen: Bool
        var title: String
    }

    /// Every normal window, front to back, in every Space.
    static func all() -> [Listed] {
        guard let info = CGWindowListCopyWindowInfo([.optionAll, .excludeDesktopElements], kCGNullWindowID) as? [[String: Any]] else { return [] }
        return info.compactMap { w in
            guard (w[kCGWindowLayer as String] as? Int) == 0, let id = w[kCGWindowNumber as String] as? CGWindowID,
                  let pid = w[kCGWindowOwnerPID as String] as? pid_t, (w[kCGWindowAlpha as String] as? Double ?? 1) > 0,
                  let b = w[kCGWindowBounds as String] as? NSDictionary, let r = CGRect(dictionaryRepresentation: b as CFDictionary)
            else { return nil }
            return Listed(id: id, pid: pid, frame: r, onScreen: w[kCGWindowIsOnscreen as String] as? Bool ?? false,
                          title: w[kCGWindowName as String] as? String ?? "")
        }
    }

    /// The window of `pid` to work in: the one on screen, else the main one
    /// of another Space. Helper strips and leftovers are too small to be it.
    static func main(of pid: pid_t, in windows: [Listed]) -> WorkWindow? {
        let mine = windows.filter { $0.pid == pid && $0.frame.width >= 200 && $0.frame.height >= 150 }
        let best = mine.first(where: \.onScreen)
            ?? mine.filter { !$0.title.isEmpty }.max { $0.frame.width * $0.frame.height < $1.frame.width * $1.frame.height }
            ?? mine.max { $0.frame.width * $0.frame.height < $1.frame.width * $1.frame.height }
        return best.map { WorkWindow(pid: pid, id: $0.id, frame: $0.frame) }
    }

    /// Nothing of another app lies over it and it is in the Space on screen,
    /// so a picture of the display shows it whole.
    static func inFullView(_ window: WorkWindow, in windows: [Listed]) -> Bool {
        guard let at = windows.firstIndex(where: { $0.id == window.id }), windows[at].onScreen else { return false }
        return !windows[..<at].contains { $0.onScreen && $0.pid != window.pid && $0.frame.intersection(window.frame).width > 8
            && $0.frame.intersection(window.frame).height > 8 }
    }
}

/// Keeps the user's app in front while Bossmouse acts behind it. Some apps
/// come forward by themselves when they are clicked: then the user's app is
/// brought back, unless the user made the switch.
final class FrontKeeper {
    private let user: NSRunningApplication?
    private let began = Date()
    /// Seconds since the user last pressed a mouse button or a key.
    var userInputAge: () -> Double = {
        [CGEventType.leftMouseDown, .rightMouseDown, .keyDown, .flagsChanged]
            .map { CGEventSource.secondsSinceLastEventType(.hidSystemState, eventType: $0) }.min() ?? 99
    }
    init(front: NSRunningApplication? = NSWorkspace.shared.frontmostApplication) { user = front }

    static func shouldReturn(user: pid_t, acted: pid_t, front: pid_t, userInputAge: Double, elapsed: Double) -> Bool {
        user != acted && front == acted && userInputAge > elapsed
    }

    /// Look for a moment after acting on `pid`; put the user's app back once.
    func keep(whileActingOn pid: pid_t, for seconds: Double = 0.6) {
        guard let user, user.processIdentifier != pid else { return }
        let deadline = Date().addingTimeInterval(seconds)
        DispatchQueue.global(qos: .userInteractive).async { [self] in
            while Date() < deadline {
                let front = SkyLight.isFront(pid) ?? (NSWorkspace.shared.frontmostApplication?.processIdentifier == pid)
                if front {
                    if Self.shouldReturn(user: user.processIdentifier, acted: pid, front: pid, userInputAge: userInputAge(),
                                         elapsed: Date().timeIntervalSince(began)) {
                        DispatchQueue.main.async { user.activate() }
                    }
                    return
                }
                usleep(15_000)
            }
        }
    }
}
