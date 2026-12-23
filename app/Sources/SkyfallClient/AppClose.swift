import AppKit
import Carbon
import ApplicationServices

/// Hold the matched running instances across confirmation. Never retarget
/// a replacement process or send a global shortcut. Only "force quit" forces
/// an exit, and that is always confirmed (QuitPreference never allows it).
struct AppClose {
    let targets: [NSRunningApplication]
    let failure: String
    let window: Bool
    private let force: Bool
    private var tab: ChromeCloseTarget? = nil
    private var menu: ChromeMenuClose? = nil
    private var stripAll: (ChromeTabs, [ChromeTabs.Tab], String)? = nil
    private var stripQuery: String? = nil
    private var strip: (ChromeTabs, ChromeTabs.Tab, Bool)? = nil  // without Automation: the tab, and whether to only show it
    private var named: (NamedChromeTab, NSRunningApplication, String, Bool)? = nil
    private var several: ([NamedChromeTab], NSRunningApplication, String)? = nil
    private(set) var closesVisibleTab = false
    var available: Bool { several != nil || strip != nil || named != nil || menu != nil || tab != nil || !targets.isEmpty }
    var summary: String {
        if let several { return "Close \(several.0.count) Chrome tabs: " + several.0.map(\.host).joined(separator: ", ") }
        if menu != nil { return "Close the Chrome tab in front" }
        if let strip { return "Close Chrome tab “" + String(strip.1.name.prefix(80)) + "”" }
        if let named { return "Close Chrome tab “" + named.0.display + "”" }
        if let tab { return "Close the " + tab.host + " tab in Chrome" }
        if force {
            return "Force quit " + targets.compactMap(\.localizedName).joined(separator: ", ") + ". Unsaved work in it is lost"
        }
        return (window ? "Close one window of " : "Quit ") + targets.compactMap(\.localizedName).joined(separator: ", ")
    }

    static func key(_ name: String) -> String {
        name.lowercased().filter { !$0.isWhitespace }
    }

    init(names: [String], action: String, running: [NSRunningApplication] = NSWorkspace.shared.runningApplications) {
        force = action == "forceQuit"
        let front = NSWorkspace.shared.frontmostApplication
        let browserItem = action == "frontItem" && front?.bundleIdentifier == "com.google.Chrome"
        window = action == "window" || action == "frontWindow" || (action == "frontItem" && !browserItem)
        if action == "frontTab" || browserItem {
            targets = []
            guard let browser = front, browser.bundleIdentifier == "com.google.Chrome" else {
                failure = "Chrome isn’t in front. Select the tab and try again."
                return
            }
            var reason = "The selected tab changed. I left it open."
            guard let selected = NamedChromeTab.current(in:browser, reason:&reason) else {
                // The user is looking at the tab: Chrome's own Close Tab closes
                // exactly that one, through Accessibility.
                if [NamedChromeTab.noAccess, NamedChromeTab.unmatched].contains(reason), let own = ChromeMenuClose(browser) {
                    menu = own
                    closesVisibleTab = true
                    failure = ""
                    return
                }
                failure = reason
                return
            }
            named = (selected, browser, "current", false)
            closesVisibleTab = true
            failure = ""
            return
        }
        if ["frontApp", "frontWindow", "frontItem"].contains(action) {
            guard let app = front, app.activationPolicy == .regular, !app.isTerminated,
                  let bundle = app.bundleIdentifier, !["com.apple.finder","ai.skyfall.desktop"].contains(bundle),
                  app.processIdentifier != ProcessInfo.processInfo.processIdentifier else {
                targets = []
                failure = "I couldn’t identify a foreground app to close."
                return
            }
            targets = [app]
            failure = ""
            return
        }
        if action == "visibleClose", names.count == 1 {
            if let browser = NSWorkspace.shared.frontmostApplication,
               browser.bundleIdentifier == "com.google.Chrome",
               let selected = NamedChromeTab.selected(), selected.matchesVisibleName(names[0]) {
                named = (selected,browser,NamedChromeTab.heardAdobe(names[0]) ? "Adobe Photoshop" : names[0],false)
                closesVisibleTab = true
                targets = []
                failure = ""
                return
            }
            if NamedChromeTab.heardAdobe(names[0]) {
                targets = []
                failure = "I couldn’t confirm Photoshop is the active Chrome tab."
                return
            }
            if ["it","this","that"].contains(Self.key(names[0])) {
                targets = []
                failure = "Please name the tab you want me to close."
                return
            }
        }
        if action == "namedTabs", names.count == 1 {
            targets = []
            guard let browser = NSRunningApplication.runningApplications(withBundleIdentifier:"com.google.Chrome").first,
                  let rows = NamedChromeTab.read() else {
                if let chrome = ChromeTabs() {
                    let found = chrome.named(names[0])
                    if (1...10).contains(found.count) { stripAll = (chrome, found, names[0]) }
                    failure = found.isEmpty ? "I can’t see a " + names[0] + " tab in Chrome." :
                        found.count > 10 ? "I found " + String(found.count) + " matching tabs. That is too many to close at once." : ""
                    return
                }
                failure = "I couldn’t read Chrome’s tabs, so I closed none. Check Chrome and Automation access."
                return
            }
            let name = NamedChromeTab.meant(names[0], in: rows)
            let matches = NamedChromeTab.all(name, in: rows)
            guard (1...10).contains(matches.count) else {
                failure = matches.isEmpty ? "No matching web tab in normal Chrome windows." :
                    "I found " + String(matches.count) + " matching tabs. That is too many to close at once."
                return
            }
            several = (matches, browser, name)
            failure = ""
            return
        }
        if (action == "namedTab" || action == "focusTab"), names.count == 1 {
            targets = []
            guard let browser = NSRunningApplication.runningApplications(withBundleIdentifier:"com.google.Chrome").first,
                  let rows = NamedChromeTab.read() else {
                if let chrome = ChromeTabs() {  // no Automation: press it like a person
                    let (tab, why) = chrome.only(names[0])
                    if let tab { strip = (chrome, tab, action == "focusTab"); stripQuery = names[0] }
                    failure = why
                    return
                }
                failure = "I couldn’t read Chrome’s tabs. Check Chrome and Automation access."
                return
            }
            let name = NamedChromeTab.meant(names[0], in: rows)
            let matches = rows.filter { $0.matches(name) }
            // The page in front counts first, then the only one with the name.
            let current = matches.count > 1 ? NamedChromeTab.selected().flatMap { s in matches.first { $0.id == s.id } } : nil
            guard let match = current ?? (matches.count == 1 ? matches.first : nil) else {
                failure = matches.isEmpty ? "No Chrome tab is called " + names[0] + "." + ChromeTabs.inventory(rows.map(\.title)) :
                    "I found " + String(matches.count) + " matching tabs. Please give a more specific title or domain."
                return
            }
            named = (match,browser,name,action == "focusTab")
            failure = ""
            return
        }
        if action == "tab", names.count == 1 {
            targets = []
            tab = ChromeCloseTarget.find(names[0])
            // Not the selected tab: the one tab with that name, wherever it is.
            if tab == nil, let match = Self.onlyTab(named: names[0]) { named = (match.0, match.1, names[0], false) }
            if tab == nil, named == nil, !ChromeAccess.granted, let chrome = ChromeTabs() {
                let (found, why) = chrome.only(names[0])
                if let found { strip = (chrome, found, false); stripQuery = names[0] }
                failure = why
                return
            }
            failure = "Select the " + names[0] + " tab in a normal Chrome window and check Bossmouse’s Chrome Automation access. No tabs closed."
            return
        }
        var found = [NSRunningApplication]()
        var missing = [String]()
        guard (action == "quit" || action == "visibleClose" || force || window), (1...5).contains(names.count), !window || names.count == 1 else {
            targets = []; failure = "Name up to five apps or one app window."; return
        }
        for name in names {
            let key = Self.key(name)
            let matches = running.filter { app in
                guard !key.isEmpty, !app.isTerminated, app.activationPolicy == .regular,
                      app.processIdentifier != ProcessInfo.processInfo.processIdentifier,
                      let bundle = app.bundleIdentifier, !["com.apple.finder","ai.skyfall.desktop"].contains(bundle)
                else { return false }
                return [app.localizedName, app.bundleURL?.deletingPathExtension().lastPathComponent]
                    .compactMap { $0 }.contains { Self.key($0) == key }
            }
            if matches.count == 1, let app = matches.first {
                if !found.contains(app) { found.append(app) }
            } else { missing.append(name) }
        }
        // "Close BBC": no app has that name, but one tab may.
        if action == "visibleClose", names.count == 1, found.isEmpty, let match = Self.onlyTab(named: names[0]) {
            targets = []
            named = (match.0, match.1, names[0], false)
            failure = ""
            return
        }
        if action == "visibleClose", names.count == 1, found.isEmpty, !ChromeAccess.granted,
           let chrome = ChromeTabs(), let match = chrome.only(names[0]).0 {
            targets = []
            strip = (chrome, match, false)
            stripQuery = names[0]
            failure = ""
            return
        }
        targets = found
        failure = missing.isEmpty ? "" : "No unique running app matched " + missing.joined(separator: ", ") + "."
    }

    private static func onlyTab(named name: String) -> (NamedChromeTab, NSRunningApplication)? {
        guard let browser = NSRunningApplication.runningApplications(withBundleIdentifier:"com.google.Chrome").first,
              let matches = NamedChromeTab.read()?.filter({ $0.matches(name) }), matches.count == 1 else { return nil }
        return (matches[0], browser)
    }

    private func windows(_ app: NSRunningApplication) -> [AXUIElement]? {
        var value: CFTypeRef?
        let element = AXUIElementCreateApplication(app.processIdentifier)
        AXUIElementSetMessagingTimeout(element, 0.5)
        guard AXUIElementCopyAttributeValue(element, kAXWindowsAttribute as CFString, &value) == .success else { return nil }
        return value as? [AXUIElement]
    }

    @MainActor func perform(verified: () -> Void = {}) async -> String {
        if let several {
            var closed = 0
            for tab in several.0 {
                if Task.isCancelled { break }
                var done = false
                _ = await tab.apply(in:several.1, query:several.2, focus:false, among:several.0) { done = true }
                if done { closed += 1 }
            }
            let label = several.2.prefix(1).uppercased() + several.2.dropFirst()
            if closed == several.0.count {
                verified()
                return closed == 1 ? "Closed the " + label + " tab." : "Closed \(closed) " + label + " tabs."
            }
            return "Closed \(closed) of \(several.0.count) " + label + " tabs. Check Chrome for the rest."
        }
        if let stripAll {
            var closed = 0
            for tab in stripAll.1 {
                if Task.isCancelled { break }
                var done = false
                _ = await stripAll.0.perform(tab, focus:false, query:stripAll.2) { done = true }
                if done { closed += 1 }
            }
            if closed == stripAll.1.count { verified(); return closed == 1 ? "Closed the " + stripAll.2 + " tab." : "Closed \(closed) " + stripAll.2 + " tabs." }
            return "Closed \(closed) of \(stripAll.1.count) " + stripAll.2 + " tabs. Check Chrome for the rest."
        }
        if let strip { return await strip.0.perform(strip.1, focus:strip.2, query:stripQuery, verified:verified) }
        if let named { return await named.0.apply(in:named.1, query:named.2, focus:named.3, requireSelected:closesVisibleTab, verified:verified) }
        if let menu { return await menu.close(verified:verified) }
        if let tab { return tab.close(verified:verified) }
        if window, let app = targets.first {
            let name = app.localizedName ?? "app"
            guard !app.isTerminated, let list = windows(app), list.count == 1, let target = list.first else {
                return "I need exactly one accessible window in " + name + "."
            }
            var button: CFTypeRef?
            guard AXUIElementCopyAttributeValue(target, kAXCloseButtonAttribute as CFString, &button) == .success,
                  let button, CFGetTypeID(button) == AXUIElementGetTypeID(),
                  AXUIElementPerformAction(button as! AXUIElement, kAXPressAction as CFString) == .success else {
                return "Couldn’t close the window in " + name + "."
            }
            for _ in 0..<20 {
                try? await Task.sleep(nanoseconds: 100_000_000)
                if app.isTerminated || windows(app)?.contains(target) == false { verified(); return "Closed the window in " + name + "." }
            }
            return "Couldn’t verify the window closed. Check " + name + " for a save prompt."
        }
        let apps = targets.map { ($0, $0.localizedName ?? "App") }
        for (app, _) in apps where !app.isTerminated { _ = force ? app.forceTerminate() : app.terminate() }
        for _ in 0..<60 {
            if Task.isCancelled || apps.allSatisfy({ $0.0.isTerminated }) { break }
            try? await Task.sleep(nanoseconds: 100_000_000)
        }
        let results = apps.map { app, name in
            app.isTerminated ? name + " is closed." : name + " is still running. Check for a save or quit prompt."
        }
        if !apps.isEmpty && failure.isEmpty && apps.allSatisfy({ $0.0.isTerminated }) { verified() }
        return (results + [failure]).filter { !$0.isEmpty }.joined(separator: " ")
    }
}

/// Whether macOS lets Bossmouse control Chrome.
enum ChromeAccess {
    static var granted: Bool { ChromePermission.shared.allowed() }
    /// macOS was never asked, so asking helps.
    static var undecided: Bool { ChromePermission.shared.status() == ChromePermission.notAsked }

    /// Lets macOS ask when it never has. Off the main thread: it waits for the
    /// answer, but not for ever, so the command behind it still runs.
    static func ensure() async -> Bool {
        guard undecided else { return granted }
        return await withCheckedContinuation { done in
            DispatchQueue.global(qos:.userInitiated).async {
                done.resume(returning: ChromePermission.shared.status(ask:true,wait:60) == noErr)
            }
        }
    }
}

/// Closes the tab in front with Chrome's own menu item for ⌘W, pressed through
/// Accessibility. It goes to Chrome only, whatever app has the keyboard.
struct ChromeMenuClose {
    let browser: NSRunningApplication
    private let window: AXUIElement
    private let title: String

    private static func value(_ element: AXUIElement, _ name: String) -> CFTypeRef? {
        var out: CFTypeRef?
        return AXUIElementCopyAttributeValue(element,name as CFString,&out) == .success ? out : nil
    }

    private static func children(_ element: AXUIElement) -> [AXUIElement] {
        value(element,kAXChildrenAttribute) as? [AXUIElement] ?? []
    }

    private static func app(_ browser: NSRunningApplication) -> AXUIElement {
        let app = AXUIElementCreateApplication(browser.processIdentifier)
        AXUIElementSetMessagingTimeout(app,0.5)
        return app
    }

    private static func front(_ browser: NSRunningApplication) -> AXUIElement? {
        guard let ref = value(app(browser),kAXFocusedWindowAttribute), CFGetTypeID(ref) == AXUIElementGetTypeID() else { return nil }
        return (ref as! AXUIElement)
    }

    static func isPrivate(_ title: String) -> Bool {
        title.range(of:#"\((?:Incognito|Guest)\)\s*$"#,options:[.regularExpression,.caseInsensitive]) != nil
    }

    /// ⌘W alone. ⇧⌘W closes the whole window.
    static func isCloseTab(key: String?, modifiers: Int?) -> Bool { key?.uppercased() == "W" && modifiers == 0 }

    init?(_ browser: NSRunningApplication) {
        guard browser.isActive, !browser.isTerminated, let window = Self.front(browser),
              let title = Self.value(window,kAXTitleAttribute) as? String, !Self.isPrivate(title) else { return nil }
        self.browser = browser
        self.window = window
        self.title = title
    }

    private func item() -> AXUIElement? {
        guard let ref = Self.value(Self.app(browser),kAXMenuBarAttribute), CFGetTypeID(ref) == AXUIElementGetTypeID() else { return nil }
        for menu in Self.children(ref as! AXUIElement).prefix(5) {
            for entry in Self.children(menu).flatMap(Self.children)
            where Self.isCloseTab(key:Self.value(entry,kAXMenuItemCmdCharAttribute) as? String,
                                  modifiers:Self.value(entry,kAXMenuItemCmdModifiersAttribute) as? Int) { return entry }
        }
        return nil
    }

    /// The tabs in the window's own tab strip, never anything inside a page.
    private func tabs() -> Int? {
        var queue = Self.children(window).map { ($0,1) }
        var seen = 0
        while !queue.isEmpty, seen < 300 {
            let (element,depth) = queue.removeFirst()
            seen += 1
            let role = Self.value(element,kAXRoleAttribute) as? String
            if role == "AXWebArea" { continue }
            if role == "AXTabGroup" {
                return Self.children(element).filter { Self.value($0,kAXRoleAttribute) as? String == "AXRadioButton" }.count
            }
            if depth < 8 { queue += Self.children(element).map { ($0,depth+1) } }
        }
        return nil
    }

    @MainActor func close(verified: () -> Void = {}) async -> String {
        let before = tabs()
        guard browser.isActive, let now = Self.front(browser), CFEqual(now,window),
              Self.value(now,kAXTitleAttribute) as? String == title else { return "The tab in front changed. I left it open." }
        guard let item = item(), AXUIElementPerformAction(item,kAXPressAction as CFString) == .success else {
            return "Chrome didn’t take Close Tab. Check Bossmouse’s Accessibility permission."
        }
        for _ in 0..<12 {
            try? await Task.sleep(for:.milliseconds(80))
            let after = Self.value(window,kAXTitleAttribute) as? String
            // The window went with its last tab, it has one tab fewer, or it shows another page.
            if browser.isTerminated || after == nil { verified(); return "Closed the tab." }
            if let before, before > 0, let left = tabs() {
                if left < before { verified(); return "Closed the tab." }
            } else if after != title { verified(); return "Closed the tab." }
        }
        return "Chrome hasn’t confirmed the tab closed. Check for a save prompt."
    }
}

/// Match only the selected normal tab. Bind confirmation to this browser
/// instance, tab ID and origin, without passing URLs to the model.
struct ChromeCloseTarget {
    static let hosts = ["netflix":"netflix.com","youtube":"youtube.com","github":"github.com",
                        "gmail":"mail.google.com","primevideo":"primevideo.com","canva":"canva.com",
                        "googledocs":"docs.google.com","googledrive":"drive.google.com"]
    let host: String
    let id: String
    let browser: NSRunningApplication

    static func script(host: String, approved: String? = nil) -> String? {
        guard hosts.values.contains(host) else { return nil }
        let operation: String
        if let approved {
            guard approved.range(of: #"\A[0-9]{1,20}\z"#, options:.regularExpression) != nil else { return nil }
            operation = """
            if (id of t as text) is not "\(approved)" then return "changed"
            close (first tab of w whose id is \(approved))
            repeat 8 times
                if not (exists (first tab of w whose id is \(approved))) then return "closed"
                delay 0.05
            end repeat
            return "pending"
            """
        } else { operation = "return (id of t as text)" }
        return """
        with timeout of 2 seconds
            tell application id "com.google.Chrome"
                if (count of windows) is 0 then return "missing"
                set w to front window
                if mode of w is not "normal" then return "private"
                set t to active tab of w
                set u to URL of t as text
                if u does not start with "https://\(host)/" and u does not start with "https://www.\(host)/" then return "changed"
                \(operation)
            end tell
        end timeout
        """
    }
    static func run(_ code: String) -> String? {
        guard ChromePermission.shared.allowed() else { return nil }
        var error: NSDictionary?
        let result = NSAppleScript(source:code)?.executeAndReturnError(&error).stringValue
        return error == nil ? result : nil
    }
    static func find(_ name: String) -> Self? {
        guard let host = hosts[name], let app = NSRunningApplication.runningApplications(withBundleIdentifier:"com.google.Chrome").first,
              let code = script(host:host), let id = run(code), script(host:host, approved:id) != nil else { return nil }
        return Self(host:host,id:id,browser:app)
    }
    func close(verified: () -> Void = {}) -> String {
        guard !browser.isTerminated, let code = Self.script(host:host,approved:id),
              Self.run(code) == "closed" else { return "Couldn’t verify that Chrome closed the " + host + " tab." }
        verified(); return "Closed the " + host + " tab."
    }
}

/// Metadata stays here. No page content, model call or tab-index shortcut.
struct NamedChromeTab: Equatable {
    let id: String
    let title: String
    let url: String
    var host: String { URL(string:url)?.host?.lowercased() ?? "" }
    var display: String { String(title.prefix(80)) + " (" + host + ")" }

    static func words(_ s: String) -> String {
        s.folding(options:[.caseInsensitive,.diacriticInsensitive],locale:Locale(identifier:"en_US_POSIX"))
            .components(separatedBy:CharacterSet.alphanumerics.inverted).filter { !$0.isEmpty }.joined(separator:" ")
    }

    func matches(_ query: String) -> Bool {
        let key = Self.words(query)
        guard key.count >= 2, let parsed = URL(string:url), ["http","https"].contains(parsed.scheme),
              parsed.user == nil, !host.isEmpty, !title.isEmpty,
              id.range(of:#"\A[0-9]{1,20}\z"#,options:.regularExpression) != nil else { return false }
        let domain = query.lowercased()
        if domain.contains(".") { return host == domain || host.hasSuffix("." + domain) }
        return [host,title].contains { (" " + Self.words($0) + " ").contains(" " + key + " ") }
    }

    /// The name to look for: as said, or the one word in the open tabs it sounds like.
    static func meant(_ query: String, in rows: [Self]) -> String {
        rows.contains { $0.matches(query) } ? query : ChromeTabs.heard(query, in: rows.flatMap { [$0.title, $0.host] }) ?? query
    }

    /// Every tab of the site the user named. A page that only mentions the name,
    /// such as a search for it, counts only when no tab is on the site itself.
    static func all(_ query: String, in rows: [Self]) -> [Self] {
        let found = rows.filter { $0.matches(query) }
        let site = found.filter { (" " + words($0.host) + " ").contains(" " + words(query) + " ") }
        return site.isEmpty ? found : site
    }

    // Match the foreground page by its product name, never by words in a
    // search result. Keep explicit app/window requests on the app route.
    static func heardAdobe(_ query: String) -> Bool {
        words(query).range(of: #"^(?:that door|the door|a dobe|a dough be) photo ?shop$"#, options:.regularExpression) != nil
    }

    func matchesVisibleName(_ query: String) -> Bool {
        let key = Self.words(query)
        guard !host.isEmpty, URL(string:url)?.scheme == "https", key.count >= 2,
              !["it","this","that","chrome","google chrome","browser","all","everything"].contains(key)
              else { return false }
        if Self.heardAdobe(query) || ["photoshop","adobe photoshop","photo shop","adobe photo shop"].contains(key) {
            return host == "photoshop.adobe.com"
        }
        return key == Self.words(title) || key == Self.words(host) ||
            (host.split(separator:".").dropLast().last.map(String.init) == key && matches(query))
    }

    var canCloseCurrent: Bool {
        guard let page = URL(string:url), page.user == nil, !host.isEmpty, Int32(id) != nil else { return false }
        return ["http","https"].contains(page.scheme) || url == "chrome://newtab/"
    }

    static let selectionSource = """
    with timeout of 2 seconds
        tell application id "com.google.Chrome"
            if not frontmost then return "inactive"
            if (count of windows) is 0 then return "missing"
            set w to front window
            if mode of w is not "normal" then return "private"
            set i to active tab index of w
            set tabKey to id of tab i of w as text
            set tabName to title of tab i of w as text
            set tabAddress to URL of tab i of w as text
            if (id of active tab of front window as text) is not tabKey then return "changed"
            return {tabKey, tabName, tabAddress}
        end tell
    end timeout
    """
    private static let selectionScript = NSAppleScript(source:selectionSource)

    static func selected() -> Self? {
        guard let browser = NSWorkspace.shared.frontmostApplication,
              browser.bundleIdentifier == "com.google.Chrome" else { return nil }
        var reason = ""
        return current(in:browser, reason:&reason)
    }

    static func recover(_ tabs: [Self], window: String, document: String?) -> Self? {
        let matches = tabs.filter { $0.canCloseCurrent &&
            visibleMatch(title:$0.title, url:$0.url, window:window, document:document) }
        return matches.count == 1 ? matches.first : nil
    }

    static let noAccess = "Check Bossmouse’s Chrome access in System Settings → Privacy & Security → Automation."
    static let unmatched = "I couldn’t match the visible page to one Chrome tab. Try its title."

    static func current(in browser:NSRunningApplication, reason:inout String) -> Self? {
        guard ChromePermission.shared.allowed() else {
            reason = noAccess
            return nil
        }
        var error: NSDictionary?
        if let row = selectionScript?.executeAndReturnError(&error), error == nil {
            if row.descriptorType != typeAEList {
                switch row.stringValue {
                case "private": reason = "I left the private Chrome window alone."
                case "missing": reason = "Chrome has no open window."
                default: reason = "Chrome’s selection changed. I left it open."
                }
                return nil
            }
            if row.numberOfItems == 3, let id = row.atIndex(1)?.stringValue,
               let title = row.atIndex(2)?.stringValue, let url = row.atIndex(3)?.stringValue {
                let tab = Self(id:id,title:title,url:url)
                if tab.canCloseCurrent { return tab }
                reason = "I can close web pages and new tabs, but I left this Chrome page open."
                return nil
            }
        }
        // AX is independent of the AppleScript active-tab selector. Never use
        // a lone inventory row as proof of selection or issue a global Cmd-W.
        guard let (window,document) = focusedPage(in:browser), let tabs = read(),
              let match = recover(tabs,window:window,document:document) else {
            reason = unmatched
            return nil
        }
        return match
    }

    static let inventory = """
    with timeout of 2 seconds
        tell application id "com.google.Chrome"
            set rowsFound to {}
            repeat with w in windows
                if mode of w is "normal" then
                    set idsFound to id of every tab of w
                    set titlesFound to title of every tab of w
                    set urlsFound to URL of every tab of w
                    if idsFound is not equal to (id of every tab of w) then error "changed"
                    repeat with i from 1 to count of idsFound
                        set end of rowsFound to {item i of idsFound as text, item i of titlesFound, item i of urlsFound}
                    end repeat
                end if
            end repeat
            return rowsFound
        end tell
    end timeout
    """

    // Arguments are Apple event values. Neither title nor URL is code.
    static let removal = """
    on removeapproved(tabKey, oldTitle, oldURL, shouldFocus, requireSelected)
        with timeout of 2 seconds
            tell application id "com.google.Chrome"
                repeat with w in windows
                    if mode of w is "normal" then
                        if exists (first tab of w whose id is tabKey) then
                            set t to first tab of w whose id is tabKey
                            considering case
                                if (URL of t as text) is not oldURL then return "changed"
                                if (title of t as text) is not oldTitle and oldTitle is not "" then return "changed"
                            end considering
                            if shouldFocus then
                                set tabIDs to id of every tab of w
                                repeat with i from 1 to count of tabIDs
                                    if (item i of tabIDs as text) is (tabKey as text) then
                                        set active tab index of w to i
                                        if minimized of w then set minimized of w to false
                                        if (index of w) is not 1 then set index of w to 1
                                        if not frontmost then activate
                                        if (id of active tab of front window as text) is (tabKey as text) then return "selected"
                                        return "changed"
                                    end if
                                end repeat
                                return "missing"
                            end if
                            if requireSelected then
                                if not frontmost then return "changed"
                                if mode of front window is not "normal" then return "changed"
                                if (id of active tab of front window as text) is not (tabKey as text) then return "changed"
                            end if
                            close (first tab of w whose id is tabKey)
                            return "requested"
                        end if
                    end if
                end repeat
            end tell
        end timeout
        return "missing"
    end removeapproved
    """

    // Reuse the compiled scripts on the main thread, never their tab data.
    private static let inventoryScript = NSAppleScript(source: inventory)
    private static let actionScript = NSAppleScript(source: removal)

    static func read() -> [Self]? {
        guard ChromePermission.shared.allowed() else { return nil }
        var error: NSDictionary?
        guard let result = inventoryScript?.executeAndReturnError(&error),
              error == nil, result.descriptorType == typeAEList else { return nil }
        var rows = [Self]()
        for index in 0..<result.numberOfItems {
            guard let item = result.atIndex(index+1), let id = item.atIndex(1)?.stringValue,
                  let title = item.atIndex(2)?.stringValue, let url = item.atIndex(3)?.stringValue else { return nil }
            rows.append(Self(id:id,title:title,url:url))
        }
        return rows
    }

    // A script can report its own selection before Chrome paints the new
    // document. Independently check the focused window after the event returns.
    static func visibleMatch(title expected: String, url: String, window: String, document: String?) -> Bool {
        // Chrome can append its audio state to the window but not the tab title.
        guard !expected.isEmpty, ["", " 🔊", " 🔇"].contains(where: { suffix in
            let label = expected + suffix
            return window == label || window.hasPrefix(label + " - Google Chrome")
                || window.hasPrefix(label + " – Google Chrome")
        }) else { return false }
        guard let document, !document.isEmpty else { return true }
        return document == url || (url.hasSuffix("/") && String(url.dropLast()) == document)
    }

    static func focusedPage(in browser: NSRunningApplication) -> (String,String?)? {
        guard browser.isActive, !browser.isTerminated else { return nil }
        let app = AXUIElementCreateApplication(browser.processIdentifier)
        AXUIElementSetMessagingTimeout(app, 0.12)
        var ref: CFTypeRef?
        guard AXUIElementCopyAttributeValue(app,kAXFocusedWindowAttribute as CFString,&ref) == .success,
              let ref, CFGetTypeID(ref) == AXUIElementGetTypeID() else { return nil }
        let win = ref as! AXUIElement
        AXUIElementSetMessagingTimeout(win, 0.12)
        var value: CFTypeRef?
        guard AXUIElementCopyAttributeValue(win,kAXTitleAttribute as CFString,&value) == .success,
              let window = value as? String else { return nil }
        var doc: CFTypeRef?
        AXUIElementCopyAttributeValue(win,kAXDocumentAttribute as CFString,&doc)
        return (window,(doc as? URL)?.absoluteString ?? doc as? String)
    }

    @MainActor func isVisible(in browser: NSRunningApplication) -> Bool {
        guard let (window,document) = Self.focusedPage(in:browser) else { return false }
        return Self.visibleMatch(title:title,url:url,window:window,document:document)
    }

    @MainActor func apply(in browser: NSRunningApplication, query: String, focus: Bool, requireSelected: Bool = false, among: [Self] = [], verified: () -> Void = {}) async -> String {
        guard !browser.isTerminated, let numeric = Int32(id),
              focus || (requireSelected && browser.isActive && (query == "current" ? canCloseCurrent : matchesVisibleName(query))) || (!requireSelected && (among.contains(self) ? Self.read()?.contains(self) == true : Self.read()?.filter({ $0.matches(query) }) == [self])) else {
            return "That tab changed or disappeared. I left Chrome alone."
        }
        let event = NSAppleEventDescriptor(eventClass:AEEventClass(kASAppleScriptSuite),eventID:AEEventID(kASSubroutineEvent),targetDescriptor:nil,returnID:AEReturnID(kAutoGenerateReturnID),transactionID:AETransactionID(kAnyTransactionID))
        event.setParam(NSAppleEventDescriptor(string:"removeapproved"), forKeyword:AEKeyword(keyASSubroutineName))
        let args = NSAppleEventDescriptor.list()
        args.insert(NSAppleEventDescriptor(int32:numeric),at:1)
        args.insert(NSAppleEventDescriptor(string:requireSelected && query == "current" ? "" : title),at:2)
        args.insert(NSAppleEventDescriptor(string:url),at:3)
        args.insert(NSAppleEventDescriptor(boolean:focus),at:4)
        args.insert(NSAppleEventDescriptor(boolean:requireSelected),at:5)
        event.setParam(args,forKeyword:AEKeyword(keyDirectObject))
        var error: NSDictionary?
        guard Self.actionScript?.executeAppleEvent(event,error:&error).stringValue == (focus ? "selected" : "requested"),
              error == nil else { return "Chrome didn’t confirm the tab action." }
        let label = query.prefix(1).uppercased() + query.dropFirst()
        if focus {
            var seen = false
            for attempt in 0..<7 {
                if attempt > 0 {
                    do { try await Task.sleep(for: .milliseconds(55)) } catch { break }
                }
                let current = isVisible(in: browser)
                // Two frames can have the same visible title. Confirm the selected
                // Chrome identity independently before reporting success.
                if current && seen && Self.selected()?.id == id {
                    verified()
                    return "Switched to the " + label + " tab."
                }
                seen = current
            }
            return "I couldn’t confirm that Chrome is showing " + label + "."
        }
        for _ in 0..<6 {
            guard !Task.isCancelled, !browser.isTerminated else { break }
            if let after = Self.read(), !after.contains(where: { $0.id == id }) {
                verified()
                return "Closed the " + label + " tab."
            }
            try? await Task.sleep(for:.milliseconds(80))
        }
        return "Chrome hasn’t confirmed the tab closed. Check for a save prompt."
    }
}

/// Stored outside the bundle, shared by onboarding, Settings and native dispatch.
public enum QuitPreference {
    public static let key = "skyfall.allowSingleAppQuit"
    public static let windows = "skyfall.allowWindowClose"
    public static let groups = "skyfall.allowNamedGroupQuit"
    public static let reviewed = "skyfall.reviewedCloseChoices"
    public static func canSkipSetup(_ granted: Bool, store: UserDefaults = .standard) -> Bool {
        granted && store.bool(forKey: reviewed)
    }
    static func allows(action: String, names: Int, complete: Bool, store: UserDefaults = .standard) -> Bool {
        guard complete else { return false }
        if action == "quit", (2...5).contains(names) { return store.bool(forKey: groups) }
        if names == 1, ["window", "frontWindow", "frontItem"].contains(action) {
            return store.bool(forKey: windows)
        }
        return names == 1 && ["frontApp", "quit", "visibleClose"].contains(action)
            && store.bool(forKey:key)
    }
}
