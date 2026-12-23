import Foundation

/// Element tables while the whole screen is shared in Background mode: which
/// app's controls may be listed, and which of them the screenshot shows.
/// Pure, so the privacy rule is testable without a window server.
///
/// With one shared app the table holds that app and nothing else. On the
/// whole screen there is no such app, so the table holds the app the agent
/// last acted in during this task, else the app in front, and only controls
/// that no other window covers: nothing the frame does not show.
public enum FrontElements {
    /// Sent in session.create: this client sends tables without a target app.
    public static let capability = "ax.elements.front"

    /// Only whole-screen Background sessions, and only with the setting on.
    /// Drive, Guide and Dry-run keep working from the screenshot.
    public static func applies(enabled: Bool, mode: InputMode, capture: CaptureMode, targetApp: String?) -> Bool {
        enabled && mode == .background && capture == .screen && targetApp == nil
    }

    /// One on-screen window (Quartz global points) and its process.
    public struct Window: Equatable, Sendable {
        public var pid: Int32
        public var x, y, w, h: Double
        public init(pid: Int32, x: Double, y: Double, w: Double, h: Double) {
            self.pid = pid
            self.x = x
            self.y = y
            self.w = w
            self.h = h
        }

        func contains(_ px: Double, _ py: Double) -> Bool { px >= x && px < x + w && py >= y && py < y + h }
    }

    /// The process owning the topmost window at a point. `windows` is front to back.
    public static func owner(_ px: Double, _ py: Double, windows: [Window]) -> Int32? {
        windows.first { $0.contains(px, py) }?.pid
    }

    /// The element's centre is on a window of `pid`, and no other app's window
    /// covers any part of it there. Partly covered elements are left out as
    /// well: the safety check names what a pixel click lands on from this
    /// table, and a click on the covered part lands in the other app. The part
    /// of an element outside its own window (a long document) does not count.
    public static func visible(frame: [Double], pid: Int32, windows: [Window]) -> Bool {
        guard frame.count == 4 else { return false }
        let cx = frame[0] + frame[2] / 2, cy = frame[1] + frame[3] / 2
        guard let i = windows.firstIndex(where: { $0.contains(cx, cy) }), windows[i].pid == pid else { return false }
        let own = windows[i]
        let x0 = max(frame[0], own.x), y0 = max(frame[1], own.y)
        let x1 = min(frame[0] + frame[2], own.x + own.w), y1 = min(frame[1] + frame[3], own.y + own.h)
        return !windows[..<i].contains { $0.pid != pid && $0.x < x1 && $0.x + $0.w > x0 && $0.y < y1 && $0.y + $0.h > y0 }
    }

    /// Whose controls to list, in order: the app the agent works in, then the
    /// app in front when none of the first one's controls show. Never Bossmouse.
    public static func order(working: Int32?, front: Int32?, own: Int32) -> [Int32] {
        var out: [Int32] = []
        for case let pid? in [working, front] where pid > 0 && pid != own && !out.contains(pid) { out.append(pid) }
        return out
    }

    /// The command ran in some app (`via` of its outcome), so that app is now
    /// the one the agent works in. A note, a drawing or a read moves nothing.
    public static func acted(via: String) -> Bool {
        !["none", "noop", "overlay", "dry-run", "ax-read", "clipboard"].contains(via)
    }
}
