import AppKit
import SkyfallCore

/// Reads the target app's element table (`ax.elements`) with the same walk
/// `ax.query` uses (`AXSearch`), and re-reads one element before acting.
///
/// Privacy: with a target app only the app the capture is bound to (pid plus
/// start time) is read, never another app; without one, `front` reads the app
/// in use and lists only what no other window covers. Password fields and what is under them are never
/// listed; elements whose top-left is not on the frame are skipped.
public enum ElementReader {
    /// Roles the model acts on directly (listed first).
    static let actionable: Set<String> = AXNode.textRoles.union(AXNode.pressRoles).union(["AXCell", "AXRow"])

    public static func snapshot(_ n: AXNode) -> ElementSnapshot? {
        let role = n.role
        guard !role.isEmpty, let f = n.frame else { return nil }  // gone, or not on screen
        let name = [n.title, n.label, n.string("AXPlaceholderValue") ?? "", n.identifier].joined(separator: "\u{1F}")
        return ElementSnapshot(role: role, name: name, frame: [Double(f.minX), Double(f.minY), Double(f.width), Double(f.height)],
                               enabled: n.enabled, pid: n.pid)
    }

    /// The numbered table for one frame: actionable and enabled first, at most `limit`.
    /// `visible`: leaves out elements it refuses (whole-screen sessions).
    public static func table(of app: NSRunningApplication?, mapping: Mapping?, limit: Int = ElementOrdering.defaultLimit,
                             visible: (ElementSnapshot) -> Bool = { _ in true })
        -> (entries: [ElementEntry<AXNode>], truncated: Bool)
    {
        let (_, found) = AXSearch.collect(of: app, mapping: mapping, limit: limit * 3, maxNodes: 4000)
        let entries: [ElementEntry<AXNode>] = found.compactMap { node, info in
            guard let snap = snapshot(node), visible(snap) else { return nil }
            return ElementEntry(info: info, actionable: actionable.contains(info.role), snapshot: snap, ref: node)
        }
        let (numbered, cut) = ElementOrdering.numbered(entries, limit: limit)
        return (numbered, cut || found.count >= limit * 3)
    }

    /// Whole-screen Background mode: the table of the first of `pids` with a
    /// control on show (`FrontElements`).
    public static func front(_ pids: [pid_t], mapping: Mapping?) -> (entries: [ElementEntry<AXNode>], truncated: Bool) {
        let windows = onScreenWindows()
        for pid in pids where windows.contains(where: { $0.pid == pid }) {
            guard let app = NSRunningApplication(processIdentifier: pid), !app.isTerminated else { continue }
            let read = table(of: app, mapping: mapping) {
                FrontElements.visible(frame: $0.frame, pid: pid, windows: windows)
            }
            if !read.entries.isEmpty { return read }
        }
        return ([], false)
    }

    /// Every window that can hide a control, front to back. Bossmouse's own
    /// windows are left out (they are not in the frames), and so are
    /// transparent ones and the Dock's and window server's: those keep
    /// see-through windows the size of the display above every app.
    static func onScreenWindows() -> [FrontElements.Window] {
        let own = ProcessInfo.processInfo.processIdentifier
        let info = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID) as? [[String: Any]] ?? []
        return info.compactMap { w in
            guard let pid = (w[kCGWindowOwnerPID as String] as? NSNumber)?.int32Value, pid != own,
                  let b = w[kCGWindowBounds as String] as? [String: CGFloat],
                  let width = b["Width"], let height = b["Height"], width > 1, height > 1 else { return nil }
            if let alpha = (w[kCGWindowAlpha as String] as? NSNumber)?.doubleValue, alpha <= 0 { return nil }
            if SecureFieldMask.isSystemNonFocusOwner(name: w[kCGWindowOwnerName as String] as? String, pid: pid,
                                                     path: SecureFieldMask.processPath) { return nil }
            return FrontElements.Window(pid: pid, x: Double(b["X"] ?? 0), y: Double(b["Y"] ?? 0),
                                        w: Double(width), h: Double(height))
        }
    }
}

extension ElementReader {
    // Local, read-only inspection. Never request field values or walk other windows.
    static func controls(pid: pid_t) -> String {
        guard AXIsProcessTrusted() else { return "Allow Accessibility for Bossmouse to inspect controls." }
        let root = AXNode.application(pid: pid)
        guard let value = root.attr(kAXFocusedWindowAttribute),
              CFGetTypeID(value) == AXUIElementGetTypeID() else { return "No focused window found." }
        let window = AXNode(value as! AXUIElement)
        guard let bounds = window.frame else { return "Window bounds unavailable." }
        var stack = [window], labels = [String]()
        let deadline = ProcessInfo.processInfo.systemUptime + 1.2
        let roles: Set<String> = ["AXButton","AXMenuButton","AXPopUpButton","AXCheckBox","AXRadioButton","AXSwitch","AXTab"]
        for _ in 0..<650 {
            guard let item = stack.popLast(), labels.count < 12,
                  ProcessInfo.processInfo.systemUptime < deadline else { break }
            guard item.pid == pid else { continue }
            let role = item.role
            if AXSearch.isSecure(role: role, subrole: item.subrole) || AXNode.textRoles.contains(role) { continue }
            if roles.contains(role), item.enabled, let rect = item.frame, bounds.intersects(rect) {
                let name = [item.title,item.label].first { !$0.isEmpty } ?? ""
                if !name.isEmpty, name.count <= 45, !name.contains("@"), !name.contains("\n"),
                   !labels.contains(name) { labels.append(name) }
            }
            stack.append(contentsOf: item.children.prefix(100).reversed())
        }
        guard let current = root.attr(kAXFocusedWindowAttribute), CFEqual(current, value) else {
            return "Window changed during inspection."
        }
        return labels.isEmpty ? "No named controls exposed in this window." : "Available controls include " + labels.joined(separator: ", ") + "."
    }
}
