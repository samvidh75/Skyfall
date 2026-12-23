import AppKit

/// Answer only panel-relative identity questions. Keyboard focus can belong to
/// Finder even when another app fills the area beneath a nonactivating panel.
enum BehindPanel {
    static func matches(_ text: String) -> Bool {
        let question = text.lowercased().split(whereSeparator: { $0.isWhitespace }).joined(separator: " ")
        return question.range(of: #"^(?:what|which) (?:app|application|window) (?:is |can you see )(?:currently )?(?:visible |open )?(?:directly )?(?:behind|underneath|beneath) (?:the )?(?:(?:skyfall|boss ?mouse)(?: panel| window)?|this (?:panel|overlay))[?.!]?(?: answer only[;,.!]?)?(?: (?:do not|don't|don’t) click anything)?[.!?]?$"#, options: .regularExpression) != nil
    }

    struct Window {
        let pid: pid_t
        let frame: CGRect
        let layer: Int
    }

    // Rows are in front-to-back order. Require one unambiguous owner in
    // the middle of the panel, even on displays with negative coordinates.
    static func owner(panel: CGRect, below: [Window], own: pid_t) -> pid_t? {
        guard panel.width > 0, panel.height > 0 else { return nil }
        let area = panel.insetBy(dx: panel.width * 0.25, dy: panel.height * 0.25)
        for window in below where window.pid != own && window.frame.intersects(area) {
            guard window.layer == 0, window.pid > 0, window.frame.contains(area) else { return nil }
            return window.pid
        }
        return nil
    }

    @MainActor static func visibleName() -> String? {
        let panels = NSApp.windows.compactMap { $0 as? NotchPanel }.filter { $0.isVisible && !$0.isMiniaturized }
        guard panels.count == 1, let panel = panels.first, panel.windowNumber > 0,
              let rows = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID) as? [[String: Any]],
              let index = rows.firstIndex(where: { ($0[kCGWindowNumber as String] as? Int) == panel.windowNumber })
        else { return nil }
        func bounds(_ row: [String: Any]) -> CGRect? {
            guard let dict = row[kCGWindowBounds as String] as? NSDictionary else { return nil }
            return CGRect(dictionaryRepresentation: dict)
        }
        guard let frame = bounds(rows[index]) else { return nil }
        var windows: [Window] = []
        for row in rows.dropFirst(index + 1) {
            if let alpha = row[kCGWindowAlpha as String] as? Double, alpha == 0 { continue }
            guard let rect = bounds(row), let pid = row[kCGWindowOwnerPID as String] as? pid_t,
                  let layer = row[kCGWindowLayer as String] as? Int else { return nil }
            windows.append(Window(pid: pid, frame: rect, layer: layer))
        }
        guard let pid = owner(panel: frame, below: windows, own: ProcessInfo.processInfo.processIdentifier),
              let app = NSRunningApplication(processIdentifier: pid), !app.isTerminated,
              app.activationPolicy == .regular, let name = app.localizedName, !name.isEmpty else { return nil }
        return name
    }
}
