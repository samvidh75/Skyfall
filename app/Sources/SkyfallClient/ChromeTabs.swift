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

    /// The word in the open tabs that sounds like a name no tab has: "gama"
    /// is Gamma. nil when nothing, or more than one word, comes close.
    static func heard(_ query: String, in names: [String]) -> String? {
        let key = NamedChromeTab.words(query).replacingOccurrences(of: " ", with: "")
        guard key.count >= 4, key.allSatisfy({ $0.isASCII && $0.isLetter }) else { return nil }
        // Doubled letters and vowels after the first letter are what is misheard.
        func sound(_ s: String) -> String {
            var out = ""
            for c in s where c != out.last && (out.isEmpty || !"aeiouy".contains(c)) { out.append(c) }
            return out
        }
        func distance(_ a: [Character], _ b: [Character]) -> Int {
            var row = Array(0...b.count)
            for i in 1...a.count {
                var last = row[0]
                row[0] = i
                for j in 1...b.count {
                    let next = min(row[j] + 1, row[j - 1] + 1, last + (a[i - 1] == b[j - 1] ? 0 : 1))
                    last = row[j]
                    row[j] = next
                }
            }
            return row[b.count]
        }
        let words = Set(names.flatMap { NamedChromeTab.words($0).split(separator: " ").map(String.init) })
        let near = words.filter { $0.count >= 4 && sound($0) == sound(key) && distance(Array(key), Array($0)) <= (key.count >= 7 ? 2 : 1) }
        return near.count == 1 ? near.first : nil
    }

    /// The name to look for: as said, or the one it sounds like.
    static func meant(_ query: String, in names: [String]) -> String {
        matches(query, in: names).isEmpty ? heard(query, in: names) ?? query : query
    }

    /// "Open: A • B", so the user can name one.
    static func inventory(_ names: [String]) -> String {
        let shown = names.filter { !$0.isEmpty }.prefix(6).map { String($0.prefix(32)) }
        return shown.isEmpty ? "" : " Open: " + shown.joined(separator: " • ") + (names.count > shown.count ? " and \(names.count - shown.count) more." : ".")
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
        let tabs = all(), names = tabs.map(\.name)
        return Self.matches(Self.meant(name, in: names), in: names).map { tabs[$0] }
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
        let names = tabs.map(\.name)
        let found = Self.matches(Self.meant(name, in: names), in: names)
        // "The YouTube tab" while a YouTube page is open: that page, not
        // another one that happens to be titled "YouTube".
        if let front, let current = tabs.first(where: { $0.selected && CFEqual($0.window.element, front.element) }),
           found.count > 1 || found.isEmpty || !CFEqual(tabs[found[0]].node.element, current.node.element),
           Self.confirms(Self.meant(name, in: names), title: current.name, host: Self.host(in: current.window)) { return (current, "") }
        if found.count == 1 { return (tabs[found[0]], "") }
        return (nil, found.isEmpty ? "No Chrome tab is called " + name + "." + Self.inventory(names) :
            "I found \(found.count) matching tabs. Please give a more specific title.")
    }

    // MARK: Acting

    @MainActor private func shows(_ tab: Tab) -> Bool {
        guard let front, CFEqual(front.element, tab.window.element) else { return false }
        return tab.selected || (!tab.name.isEmpty && front.title.hasPrefix(tab.name))
    }

    /// Select the tab, and look whether it is. While the user works in another
    /// app Chrome stays behind it: their screen does not change.
    @MainActor func show(_ tab: Tab) async -> Bool {
        if !browser.isActive {
            if !tab.selected, !tab.node.perform(kAXPressAction) { return false }
            for _ in 0..<15 {
                if tab.selected { return true }
                try? await Task.sleep(for: .milliseconds(60))
            }
            return false
        }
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

    /// Close a tab with its own close button. Chrome stays where it is, so the
    /// user's screen does not move. nil: this Chrome shows no such button.
    @MainActor private func closeBehind(_ tab: Tab, query: String?) async -> Bool? {
        let named = { (host: String?) in query.map { Self.confirms($0, title: tab.name, host: host) } ?? true }
        guard named(tab.selected ? Self.host(in: tab.window) : nil),
              let button = tab.node.children.first(where: { $0.role == "AXButton" }) else { return nil }
        let before = all().filter { $0.name == tab.name }.count
        guard before > 0, button.perform(kAXPressAction) else { return nil }
        for _ in 0..<12 {
            try? await Task.sleep(for: .milliseconds(60))
            if all().filter({ $0.name == tab.name }).count == before - 1 { return true }
        }
        return false
    }

    /// Close every tab, or every one but the page being looked at, and count
    /// what is really left. Chrome is not brought forward.
    @MainActor static func closeAll(keepingCurrent: Bool) async -> (closed: Int, left: Int)? {
        guard let chrome = Self() else { return nil }
        let front = chrome.front
        func targets() -> [Tab] {
            chrome.all().filter { t in !(keepingCurrent && t.selected && front.map { CFEqual($0.element, t.window.element) } ?? false) }
        }
        let start = targets().count
        guard start > 0 else { return nil }
        // A page can ask before it closes, and a tab strip redraws under the
        // pointer: look again and press what is still there.
        for _ in 0..<4 {
            let open = targets()
            if open.isEmpty { break }
            for tab in open.reversed() {
                _ = tab.node.children.first(where: { $0.role == "AXButton" })?.perform(kAXPressAction)
                try? await Task.sleep(for: .milliseconds(40))
            }
            for _ in 0..<10 where !targets().isEmpty { try? await Task.sleep(for: .milliseconds(80)) }
        }
        let left = targets().count
        return (start - left, left)
    }

    static func closedAll(_ r: (closed: Int, left: Int)?, keepingCurrent: Bool) -> String {
        guard let r else { return keepingCurrent ? "There are no other tabs to close." : "I couldn’t see any tabs in a normal Chrome window." }
        let count = "\(r.closed) tab" + (r.closed == 1 ? "" : "s")
        if r.left == 0 { return "Closed " + (keepingCurrent ? "the other " : "all ") + count + "." }
        return "Closed \(count). \(r.left) \(r.left == 1 ? "is" : "are") still open: a page may be asking whether to leave it."
    }

    /// Presses an item of Chrome's Tab menu.
    @MainActor private func press(menuItem title: String) -> Bool {
        guard let bar = app.node(kAXMenuBarAttribute) else { return false }
        for menu in bar.children {
            for item in menu.children.flatMap(\.children) where item.title == title { return item.perform(kAXPressAction) }
        }
        return false
    }

    /// Chrome's own Duplicate Tab on the current tab.
    @MainActor static func duplicate() async -> SystemControls.Outcome {
        guard let chrome = Self() else { return .init(done: false, say: "Open Chrome first.") }
        guard let front = chrome.front, let tab = tabs(in: front).first(where: \.selected) else {
            return .init(done: false, say: "I couldn’t see the current tab in a normal Chrome window.")
        }
        let before = tabs(in: front).count
        guard chrome.press(menuItem: "Duplicate Tab") else { return .init(done: false, say: "I couldn’t find Duplicate Tab in Chrome’s menu.") }
        for _ in 0..<20 {
            try? await Task.sleep(for: .milliseconds(75))
            if tabs(in: front).count == before + 1 {
                return .init(done: true, say: "Opened “" + String(tab.name.prefix(60)) + "” in another tab.")
            }
        }
        return .init(done: false, say: "Chrome didn’t open the second tab.")
    }

    /// Skip in the YouTube video of the selected tab with its own seek bar,
    /// and read the bar again: said only when it moved.
    enum SeekFrom { case now, start }

    @MainActor static func seek(_ amount: Int, from: SeekFrom = .now) async -> SystemControls.Outcome {
        let first = await seekOnce(amount, from: from)
        // A player that has just opened, or drew itself again, ignores the first try. To a
        // fixed moment a second try cannot go too far.
        guard !first.done, first.say == Self.notMoved, from == .start else { return first }
        try? await Task.sleep(for: .milliseconds(600))
        return await seekOnce(amount, from: from)
    }

    private static let notMoved = "The video didn’t move."

    @MainActor private static func seekOnce(_ amount: Int, from: SeekFrom) async -> SystemControls.Outcome {
        guard let chrome = Self() else { return .init(done: false, say: "Play a video in Chrome first.") }
        // Chrome describes a page to other apps only once it is asked to.
        SecureFieldMask.enableManualAccessibility(pid: chrome.app.pid)
        var windows = [chrome.front].compactMap { $0 }
        windows += chrome.app.allWindows.filter { w in !windows.contains { CFEqual($0.element, w.element) } }
        windows = windows.filter { !ChromeMenuClose.isPrivate($0.title) }
        var found = windows.lazy.compactMap(seekBar).first
        // The first time Chrome takes a little over two seconds to describe its page.
        for _ in 0..<35 where found == nil {
            try? await Task.sleep(for: .milliseconds(120))
            found = windows.lazy.compactMap(seekBar).first
        }
        guard let bar = found, let start = position(bar) else {
            return .init(done: false, say: "I can’t find a video I can skip in. This works in the YouTube tab that is showing in Chrome.")
        }
        let seconds = from == .now ? amount : amount - Int(start.rounded())
        if from == .start, abs(seconds) < 4 { return .init(done: true, say: "It is already there.") }
        // One step is what an arrow key does there: five seconds.
        for _ in 0..<min(2_000, max(1, Int((Double(abs(seconds)) / 5).rounded()))) {
            guard bar.perform(seconds > 0 ? kAXIncrementAction : kAXDecrementAction) else { break }
            try? await Task.sleep(for: .milliseconds(abs(seconds) > 600 ? 3 : 15))
        }
        for _ in 0..<12 {
            try? await Task.sleep(for: .milliseconds(80))
            // Playing on moves the bar too: a second or two is no skip.
            if let now = position(bar), seconds > 0 ? now - start >= 4 : start - now >= 2 || now < 1 {
                let moved = Int(abs(now - start).rounded())
                if from == .start { return .init(done: true, say: "Now at \(Int(now) / 60):" + String(format: "%02d", Int(now) % 60) + ".") }
                return .init(done: true, say: (seconds > 0 ? "Skipped ahead " : "Went back ") + "\(moved) seconds.")
            }
        }
        return .init(done: false, say: notMoved)
    }

    @MainActor private static func position(_ bar: AXNode) -> Double? {
        (bar.attr(kAXValueAttribute) as? NSNumber)?.doubleValue ?? bar.value.flatMap(Double.init)
    }

    private static func seekBar(in window: AXNode) -> AXNode? {
        // The player comes early in the page, deep inside it: depth first.
        var stack = Array(window.children.reversed())
        var left = 1500
        while let node = stack.popLast(), left > 0 {
            left -= 1
            if node.role == "AXSlider", (node.attr("AXDOMClassList") as? [String] ?? []).contains("ytp-progress-bar")
                || (node.label + " " + node.title).lowercased().contains("seek slider") { return node }
            stack += node.children.prefix(100).reversed()
        }
        return nil
    }

    /// Switch to the tab, or close it: behind the user's work when it can be,
    /// else with Chrome's own Close Tab once it is in front.
    @MainActor func perform(_ tab: Tab, focus: Bool, query: String? = nil, verified: () -> Void = {}) async -> String {
        let query = query.map { Self.meant($0, in: [tab.name]) }
        if !focus, let closed = await closeBehind(tab, query: query) {
            if closed { verified() }
            let more = closed ? query.map { named($0).count } ?? 0 : 0
            return closed ? "Closed “" + String(tab.name.prefix(60)) + "”." + (more > 0 ? " \(more) more \(more == 1 ? "is" : "are") open." : "") : "Chrome hasn’t confirmed the tab closed. Check for a save prompt."
        }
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
