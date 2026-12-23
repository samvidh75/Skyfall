import AppKit
import ApplicationServices
import SkyfallCore

/// What the user does themselves, for learning (Memory and Learning on): the
/// name of a button, menu item or tab they press, and shortcuts with ⌘ or ⌃.
/// Never typed text, fields, links, rows, positions or private windows.
enum UserActions {
    static let capability = "user.action"
    static let roles: Set<String> = ["AXButton", "AXMenuItem", "AXMenuBarItem", "AXMenuButton", "AXPopUpButton", "AXCheckBox",
                                     "AXRadioButton", "AXTab", "AXSwitch"]
    private static let codes: [UInt16: String] = [36: "return", 48: "tab", 49: "space", 51: "delete", 53: "escape",
                                                  123: "left", 124: "right", 125: "down", 126: "up"]

    /// "cmd+shift+e", or nil for anything that could be typing.
    static func shortcut(code: UInt16, characters: String?, flags: CGEventFlags) -> String? {
        guard flags.contains(.maskCommand) || flags.contains(.maskControl) else { return nil }
        guard let key = codes[code] ?? characters?.lowercased(), !key.isEmpty,
              key.count == 1 ? key.unicodeScalars.allSatisfy({ $0.isASCII && $0.value > 32 && $0.value < 127 }) : codes[code] != nil else { return nil }
        let held = [(CGEventFlags.maskCommand, "cmd"), (.maskControl, "control"), (.maskAlternate, "option"), (.maskShift, "shift")]
        return (held.filter { flags.contains($0.0) }.map(\.1) + [key]).joined(separator: "+")
    }

    private static func owner(_ pid: pid_t) -> String? {
        guard pid > 0, pid != ProcessInfo.processInfo.processIdentifier, let app = NSRunningApplication(processIdentifier: pid),
              app.activationPolicy == .regular else { return nil }
        return app.localizedName
    }

    static func pressed(at point: CGPoint) -> [String: String]? {
        guard AXIsProcessTrusted() else { return nil }
        let system = AXNode.systemWide
        AXUIElementSetMessagingTimeout(system.element, 0.3)
        guard var node = system.element(at: point), let app = owner(node.pid) else { return nil }
        for _ in 0..<4 {
            if node.isSecure || AXNode.textRoles.contains(node.role) { return nil }
            if roles.contains(node.role) { break }
            guard let up = node.parent else { return nil }
            node = up
        }
        guard roles.contains(node.role), !ChromeMenuClose.isPrivate(node.node(kAXWindowAttribute)?.title ?? "") else { return nil }
        let name = node.title.isEmpty ? node.label : node.title
        guard !name.isEmpty, name.count <= 40 else { return nil }
        return ["app": app, "role": node.role, "name": name]
    }

    static func used(_ keys: String) -> [String: String]? {
        guard let front = Apps.frontmost?.processIdentifier, let app = owner(front),
              !ChromeMenuClose.isPrivate(AXNode.application(pid: front).node(kAXFocusedWindowAttribute)?.title ?? "") else { return nil }
        return ["app": app, "keys": keys]
    }
}
