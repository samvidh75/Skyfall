import AppKit
import os
import SkyfallCore

/// Reading and scrolling a page that lies behind another window.
///
/// The two methods come from Cua Driver (`platform-macos/src/ax/enablement.rs`
/// and `reveal_scroll.rs`, MIT, Copyright (c) 2025 Cua AI, Inc.; see
/// Native/Resources/Notices/Cua-and-yabai.txt), written again in Swift.
enum CoveredPage {
    /// Chromium passes what changed in a page on when it draws, and a covered
    /// window is not drawn: after a click its controls read as they were
    /// before it. Asking what is at a point changes nothing in the page and
    /// makes it send what is waiting, so the next reading is true.
    static func refresh(_ pid: pid_t, windows: [AXNode]? = nil) {
        guard SecureFieldMask.isChromium(pid) else { return }
        SecureFieldMask.enableManualAccessibility(pid: pid)  // asked for once per process
        let app = AXNode.application(pid: pid)
        AXUIElementSetMessagingTimeout(app.element, 0.25)
        var main = true  // the front window of this browser
        for window in (windows ?? app.allWindows).prefix(4) {
            guard let f = window.frame, f.width > 80, f.height > 80 else { continue }
            let page = window.first(maxNodes: 400) { $0.role == "AXWebArea" }
            let shown = page?.frame?.intersection(f) ?? f
            let at = shown.isNull || shown.width < 1 ? f : shown
            let hit = app.element(at: CGPoint(x: at.midX, y: at.midY))
            // A browser that is not in front can answer with its menu bar: then
            // the page was not asked. To bring the page itself into view moves
            // nothing, as it already fills its place, and reaches it as well.
            if let page, hit == nil || hit?.role == "AXMenuBar", ChromeDraw.frozen(pid) {
                if page.perform("AXScrollToVisible") { usleep(60_000) }
            }
            if main { blanks.withLock { if page == nil { $0.insert(pid) } else { $0.remove(pid) } }; main = false }
            if page?.children.isEmpty ?? true {  // roles only: nothing of the page
                log.notice("no page listed: area \(page != nil, privacy: .public), at its middle \(hit?.role ?? "nothing", privacy: .public) with \(hit?.children.count ?? 0, privacy: .public)")
            }
        }
    }

    private static let blanks = OSAllocatedUnfairLock(initialState: Set<pid_t>())
    /// At the last reading the front window listed no page: Chrome says what
    /// is on a page only once that page was drawn, so not on one opened behind.
    static func blank(_ pid: pid_t) -> Bool { blanks.withLock { $0.contains(pid) } }

    private static let log = Logger(subsystem: "ai.skyfall.desktop", category: "pages")

    enum Way { case down, up, right, left }

    static func way(dx: Int, dy: Int) -> Way? {
        if abs(dy) >= abs(dx), dy != 0 { return dy > 0 ? .down : .up }
        return dx == 0 ? nil : dx > 0 ? .right : .left
    }

    /// The one to bring into view so that the content moves about `distance`:
    /// of those past the edge, the one whose far side is nearest to it. Rows
    /// that Chromium squeezes flat against the edge are counted instead, in
    /// page order, by the height of the rows on show.
    static func pick(_ rects: [CGRect], in view: CGRect, _ way: Way, distance: Double) -> Int? {
        func past(_ r: CGRect) -> Double {
            switch way {
            case .down: r.maxY - view.maxY
            case .up: view.minY - r.minY
            case .right: r.maxX - view.maxX
            case .left: view.minX - r.minX
            }
        }
        let vertical = way == .down || way == .up
        func length(_ r: CGRect) -> Double { vertical ? r.height : r.width }
        let room = length(view)
        let real = rects.indices.filter { rects[$0].width > 2 && rects[$0].height > 2 && length(rects[$0]) <= room && past(rects[$0]) > 1 }
        if let best = real.min(by: { abs(past(rects[$0]) - distance) < abs(past(rects[$1]) - distance) }) { return best }
        let flat = rects.indices.filter { length(rects[$0]) <= 2 && abs(past(rects[$0])) <= 2 }
        guard !flat.isEmpty else { return nil }
        let shown = rects.filter { length($0) > 8 && length($0) < room / 2 && view.contains($0) }.map(length).sorted()
        let row = shown.isEmpty ? 24 : shown[shown.count / 2]
        let steps = min(flat.count - 1, max(0, Int(distance / row) - 1))
        return way == .down || way == .right ? flat[steps] : flat[flat.count - 1 - steps]
    }

    /// Scroll what lies under `point` by bringing something further on into
    /// view. No event is sent and no window moves. True when it moved.
    static func scroll(_ pid: pid_t, at point: CGPoint, dx: Int, dy: Int, points: Double) -> Bool {
        guard let way = way(dx: dx, dy: dy) else { return false }
        let app = AXNode.application(pid: pid)
        AXUIElementSetMessagingTimeout(app.element, 0.25)
        let end = Date().addingTimeInterval(2.5)
        var node = app.elementOrDeepest(at: point), climbed = 0
        while let n = node, climbed < 80, Date() < end {
            climbed += 1
            if ["AXScrollArea", "AXWebArea"].contains(n.role), var view = n.frame {
                if let w = n.node(kAXWindowAttribute)?.frame { view = view.intersection(w) }
                if !view.isNull, view.width > 40, view.height > 40, reveal(in: n, view: view, way, points, until: end) { return true }
            }
            node = n.parent
        }
        return false
    }

    private static func reveal(in area: AXNode, view: CGRect, _ way: Way, _ distance: Double, until end: Date) -> Bool {
        var found: [(AXNode, CGRect)] = [], stack = area.children.reversed() as [AXNode], seen = 0
        while let n = stack.popLast(), seen < 4000, Date() < end {
            seen += 1
            if ["AXScrollBar", "AXSplitter", "AXGrowArea", "AXValueIndicator"].contains(n.role) { continue }
            if let f = n.frame { found.append((n, f)) }
            stack.append(contentsOf: n.children.reversed())
        }
        // Something on show, to see whether it moved.
        let marks = found.filter { $0.1.height > 4 && $0.1.height < view.height && view.contains($0.1) }.map { ($0.0, $0.1) }.suffix(6)
        for _ in 0..<2 {
            guard let i = pick(found.map(\.1), in: view, way, distance: distance) else { return false }
            let (target, before) = found[i]
            if target.perform("AXScrollToVisible") {
                for wait in [80, 120, 150, 200] as [UInt32] {
                    usleep(wait * 1000)
                    refresh(area.pid)  // else the old places are read
                    func moved(_ n: AXNode, _ old: CGRect) -> Bool {
                        n.frame.map { abs($0.minY - old.minY) > 1 || abs($0.minX - old.minX) > 1 } ?? false
                    }
                    if moved(target, before) || marks.contains(where: { moved($0.0, $0.1) }) { return true }
                }
            }
            found.remove(at: i)
        }
        return false
    }
}
