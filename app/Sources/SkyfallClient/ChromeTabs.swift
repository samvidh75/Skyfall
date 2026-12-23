import AppKit
import ApplicationServices

/// Chrome's tabs through Accessibility alone: read their names, switch and
/// close, by pressing what a person would press. Used when macOS has not
/// allowed Automation for Chrome, so that nothing needs a second permission.
/// Incognito and Guest windows are left out.
struct ChromeTabs {
    struct Tab {
        let window: AXNode
        let node: AXNode
        let name: String
        var selected: Bool { node.value == "1" }
    }

    let browser: NSRunningApplication

    static var available: Bool { AXIsProcessTrusted() }

    init?(_ browser: NSRunningApplication? = NSRunningApplication.runningApplications(withBundleIdentifier: "com.google.Chrome").first) {
        guard Self.available, let browser, !browser.isTerminated else { return nil }
        self.browser = browser
    }

    // MARK: Names

    /// Chrome adds what a tab is doing to its accessible name.
    static func clean(_ name: String) -> String {
        name.replacingOccurrences(of: #" - (?:Memory usage - .*|Audio (?:playing|muted)|Camera recording|Microphone recording|Part of (?:the )?group .*|Pinned|Unread|High memory usage.*)$"#,
                                  with: "", options: .regularExpression)
    }

    /// The tabs a spoken name can mean: the exact title first, then whole words in it.
    static func matches(_ query: String, in names: [String]) -> [Int] {
        let key = NamedChromeTab.words(query.replacingOccurrences(of: #"\.(?:com|org|net|io|in|co)\b"#, with: "", options: .regularExpression))
        guard key.count >= 2 else { return [] }
        let words = names.map(NamedChromeTab.words)
        let exact = words.indices.filter { words[$0] == key }
        if !exact.isEmpty { return exact }
        let shape = titleShapes[key]
        return names.indices.filter { i in
            (" " + words[i] + " ").contains(" " + key + " ") || shape.map { names[i].range(of: $0, options: .regularExpression) != nil } ?? false
        }
    }

    /// Sites whose pages do not say their name in the title: "owner/repo: what
    /// it is", "Fix it · Pull Request #12 · owner/repo". Such a tab is only
    /// closed once its address was read (`perform`).
    static let titleShapes = [
        "github": #"^[\w.-]+/[\w.-]+(?:$|: | at | · )| · [\w.-]+/[\w.-]+$"#,
        "git hub": #"^[\w.-]+/[\w.-]+(?:$|: | at | · )| · [\w.-]+/[\w.-]+$"#,
    ]

    /// Every tab the name can mean, for "close both".
    func named(_ name: String) -> [Tab] {
        let tabs = all()
        return Self.matches(name, in: tabs.map(\.name)).map { tabs[$0] }
    }

    /// The page's own address, read once the tab is in front.
    private static func host(in window: AXNode) -> String? {
        var queue = window.children.map { ($0, 1) }
        var seen = 0
        while !queue.isEmpty, seen < 400 {
            let (node, depth) = queue.removeFirst()
            seen += 1
            if node.role == "AXWebArea" { return (node.attr("AXURL") as? URL)?.host?.lowercased() }
            if depth < 12 { queue += node.children.map { ($0, depth + 1) } }
        }
        return nil
    }

    /// The title names the site, or the address does.
    static func confirms(_ query: String, title: String, host: String?) -> Bool {
        let key = NamedChromeTab.words(query.replacingOccurrences(of: #"\.(?:com|org|net|io|in|co)\b"#, with: "", options: .regularExpression))
        if (" " + NamedChromeTab.words(title) + " ").contains(" " + key + " ") { return true }
        guard let host else { return false }
        return (" " + NamedChromeTab.words(host) + " ").contains(" " + key.replacingOccurrences(of: " ", with: "") + " ")
    }

    /// Where "next", "last" or "3" leads from the tab at `current`. nil: no such tab.
    static func index(_ value: String, count: Int, current: Int) -> Int? {
        guard count > 0 else { return nil }
        switch value {
        case "next": return (current + 1) % count
        case "previous": return (current + count - 1) % count
        case "last": return count - 1
        default:
            guard let n = Int(value), String(n) == value, (1...count).contains(n) else { return nil }
            return n - 1
        }
    }

    // MARK: Reading

    private var app: AXNode {
        let app = AXUIElementCreateApplication(browser.processIdentifier)
        AXUIElementSetMessagingTimeout(app, 0.5)
        return AXNode(app)
    }

    private var front: AXNode? { app.node(kAXFocusedWindowAttribute) ?? app.node(kAXMainWindowAttribute) }

    /// The window's own tab strip, never anything inside a page.
    private static func tabs(in window: AXNode) -> [Tab] {
        guard !ChromeMenuClose.isPrivate(window.title) else { return [] }
        var queue = window.children.map { ($0, 1) }
        var seen = 0
        while !queue.isEmpty, seen < 300 {
            let (node, depth) = queue.removeFirst()
            seen += 1
            let role = node.role
            if role == "AXWebArea" { continue }
            if role == "AXTabGroup" {
                return node.children.filter { $0.role == "AXRadioButton" }
                    .map { Tab(window: window, node: $0, name: clean($0.title.isEmpty ? $0.label : $0.title)) }
            }
            if depth < 8 { queue += node.children.map { ($0, depth + 1) } }
        }
        return []
    }

    func all() -> [Tab] { app.allWindows.flatMap(Self.tabs) }

    /// The one tab with this name, or why there is none.
    func only(_ name: String) -> (Tab?, String) {
        let tabs = all()
        if tabs.isEmpty { return (nil, "I couldn’t see any tabs in a normal Chrome window.") }
        let found = Self.matches(name, in: tabs.map(\.name))
        if found.count == 1 { return (tabs[found[0]], "") }
        return (nil, found.isEmpty ? "No Chrome tab is called " + name + "." :
            "I found \(found.count) matching tabs. Please give a more specific title.")
    }

    // MARK: Acting

    @MainActor private func shows(_ tab: Tab) -> Bool {
        guard let front, CFEqual(front.element, tab.window.element) else { return false }
        return tab.selected || (!tab.name.isEmpty && front.title.hasPrefix(tab.name))
    }

    /// Bring the tab to the front, and look whether it is there.
    @MainActor func show(_ tab: Tab) async -> Bool {
        if tab.window.attr(kAXMinimizedAttribute) as? Bool == true { tab.window.set(kAXMinimizedAttribute, kCFBooleanFalse) }
        tab.window.perform(kAXRaiseAction)
        if !tab.selected, !tab.node.perform(kAXPressAction) { return false }
        browser.activate()
        for _ in 0..<15 {
            if browser.isActive, shows(tab) { return true }
            try? await Task.sleep(for: .milliseconds(60))
        }
        return false
    }

    @MainActor static func select(_ value: String) async -> String {
        guard let chrome = Self(), let front = chrome.front else { return "Open a normal Chrome window first." }
        let tabs = Self.tabs(in: front)
        guard !tabs.isEmpty else { return "Select a normal Chrome window first." }
        guard let index = Self.index(value, count: tabs.count, current: tabs.firstIndex(where: \.selected) ?? 0) else {
            return "No such tab in the front Chrome window."
        }
        return await chrome.show(tabs[index]) ? "Selected Chrome tab \(index + 1)." : "Couldn’t verify the Chrome tab."
    }

    /// Switch to the tab, or close it with Chrome's own Close Tab once it is in front.
    @MainActor func perform(_ tab: Tab, focus: Bool, query: String? = nil, verified: () -> Void = {}) async -> String {
        guard await show(tab) else { return "I couldn’t confirm that Chrome is showing “" + String(tab.name.prefix(60)) + "”." }
        if !focus, let query, !Self.confirms(query, title: tab.name, host: Self.host(in: tab.window)) {
            return "“" + String(tab.name.prefix(60)) + "” may not be on " + query + ". I left it open."
        }
        if focus { verified(); return "Switched to “" + String(tab.name.prefix(60)) + "”." }
        guard let close = ChromeMenuClose(browser) else { return "The tab in front changed. I left it open." }
        return await close.close(verified: verified)
    }

    static func list() -> String? {
        guard let chrome = Self() else { return nil }
        let names = chrome.all().map(\.name).filter { !$0.isEmpty }
        return names.isEmpty ? nil : "\(names.count) tabs. " + names.prefix(10).map { String($0.prefix(48)) }.joined(separator: " • ")
    }
}
