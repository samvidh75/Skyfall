import AppKit
import ApplicationServices
import SkyfallCore

/// Reads and presses an app's menu bar through Accessibility. Nothing opens on
/// the screen and the app does not come to the front.
enum AppMenu {
    /// Off the main thread: an app that hangs answers late.
    static func run(pid: pid_t, path: MenuPath, press: Bool) -> (ok: Bool, text: String) {
        let app = AXNode.application(pid: pid)
        AXUIElementSetMessagingTimeout(app.element, 1)
        guard let bar = app.node(kAXMenuBarAttribute) else { return (false, "this app shows no menu bar") }
        // The first menu belongs to the Mac itself (restart, shut down): left out.
        var nodes = Array(bar.children.dropFirst())
        for (depth, name) in path.names.enumerated() {
            let entries = nodes.map(entry)
            guard let at = MenuPath.find(name, in: entries) else {
                return (false, "there is no single entry “\(name)”. There are: " + MenuPath.text(entries))
            }
            if let below = items(of: nodes[at]) { nodes = below; continue }
            guard depth == path.names.count - 1 else { return (false, "“\(name)” opens no menu") }
            guard entries[at].enabled else { return (false, "“\(name)” is not available now") }
            guard press else { return (true, "“\(name)” is there and can be pressed") }
            return nodes[at].perform(kAXPressAction) ? (true, "pressed “\(name)”") : (false, "the app did not take “\(name)”")
        }
        return (true, MenuPath.text(nodes.map(entry)))
    }

    private static func items(of node: AXNode) -> [AXNode]? {
        node.children.first { $0.role == "AXMenu" }?.children
    }

    private static func entry(_ node: AXNode) -> MenuPath.Entry {
        MenuPath.Entry(title: node.title, enabled: node.enabled, marked: !(node.string(kAXMenuItemMarkCharAttribute) ?? "").isEmpty,
                       opensMenu: node.children.contains { $0.role == "AXMenu" })
    }
}
