import AppKit
import Carbon

/// Only reuse a normal tab created by this process, still at its original URL.
/// Request Chrome automation on first use only. The caller can use Launch Services when unavailable.
public enum ChromeMediaTab {
    struct Entry {
        let id: String
        let address: String
        let time: TimeInterval
    }
    private static var created: [Entry] = []
    private static var launch: Date?
    private static var attempted = false
    private static var now: TimeInterval { ProcessInfo.processInfo.systemUptime }
    static func trackable(_ url: URL) -> Bool {
        guard url.scheme == "https", let host = url.host, url.user == nil, url.password == nil,
              url.port == nil, url.absoluteString.count < 2048,
              url.absoluteString.range(of: #"\A[A-Za-z0-9:/?&=%._~+!@,#()'-]+\z"#,options:.regularExpression) != nil else {return false}
        // No forms, drafts, documents or user-supplied tokens in the ledger.
        if accepts(url.absoluteString) {return true}
        guard url.query == nil, url.fragment == nil else {return false}
        let homes = ["www.netflix.com","netflix.com","www.canva.com","canva.com","photoshop.adobe.com","www.youtube.com","www.google.com","github.com","www.wikipedia.org","www.apple.com","www.spotify.com","open.spotify.com","www.primevideo.com","www.adobe.com"]
        return homes.contains(host) && ["","/","/browse"].contains(url.path)
    }
    private static func syncBrowser() -> Bool {
        guard let date = NSRunningApplication.runningApplications(withBundleIdentifier: bundle).first?.launchDate else {return false}
        if launch != date { created.removeAll(); owned=nil; launch=date }
        created.removeAll { now - $0.time > 1800 }
        return true
    }
    public static func manage(close: Bool) -> String {
        guard Thread.isMainThread, syncBrowser(), !created.isEmpty else {
            return "No recent Chrome tabs I can safely identify. I left other tabs alone."
        }
        let target = NSAppleEventDescriptor(bundleIdentifier: bundle)
        guard AEDeterminePermissionToAutomateTarget(target.aeDesc,typeWildCard,typeWildCard,false) == noErr else {
            return "Chrome automation is unavailable. No tabs closed."
        }
        var found = [String]()
        var skipped = 0
        var pending = 0
        for item in created.reversed() {
            guard let url = URL(string:item.address), trackable(url),
                  item.id.range(of:#"\A[0-9]{1,20}\z"#,options:.regularExpression) != nil else {continue}
            // Chrome acknowledges "close" before the tab disappears. Query
            // again without repeating the close or relying on tab position.
            let action = close ? """
            close (first tab of w whose id is \(item.id))
            repeat 8 times
                if not (exists (first tab of w whose id is \(item.id))) then return "matched"
                delay 0.05
            end repeat
            return "pending"
            """ : ""
            let code = """
            with timeout of 2 seconds
                tell application id "com.google.Chrome"
                    repeat with w in windows
                        if mode of w is "normal" then
                            repeat with t in tabs of w
                                if (id of t as text) is "\(item.id)" then
                                    considering case
                                        if (URL of t as text) is not "\(item.address)" then return "changed"
                                    end considering
                                    \(action)
                                    return "matched"
                                end if
                            end repeat
                        end if
                    end repeat
                    return "gone"
                end tell
            end timeout
            """
            var error: NSDictionary?
            let result = NSAppleScript(source: code)?.executeAndReturnError(&error).stringValue
            guard error == nil, let result else {skipped += 1;continue}
            if result == "pending" {pending += 1;continue}
            if result == "matched" {
                found.append(url.host ?? "Chrome")
                if !close {continue}
            } else if result == "changed" {skipped += 1}
            created.removeAll { $0.id == item.id }
            if owned?.id == item.id {owned=nil}
        }
        let message = found.isEmpty ? "No matching tabs." :
            (close ? "Closed " : "I opened ") + found.joined(separator:", ") + "."
        return message + (pending > 0 ? " Waiting for Chrome to confirm \(pending)." : "") + (skipped > 0 ? " Skipped \(skipped) changed or inaccessible tabs." : "")
    }

    private static var owned: (id: String, address: String)?
    private static let bundle = "com.google.Chrome"

    static func accepts(_ address: String) -> Bool {
        address == "https://www.youtube.com/" ||
        address.range(of: #"\Ahttps://www\.youtube\.com/watch\?v=[a-zA-Z0-9_-]{11}(&autoplay=1)?\z"#, options: .regularExpression) != nil
    }

    static func script(_ address: String, previous: (id: String, address: String)?, show: Bool = false, newTab: Bool = false) -> String? {
        guard let url=URL(string:address), trackable(url) else { return nil }
        var reuse = ""
        if let old = previous, accepts(old.address),
           old.id.range(of: #"\A[0-9]{1,20}\z"#, options: .regularExpression) != nil {
            reuse = """
            repeat with w in windows
                if mode of w is "normal" then
                    repeat with t in tabs of w
                        if (id of t as text) is "\(old.id)" then
                            if (URL of t) is "\(old.address)" then
                                set URL of t to "\(address)"
                                return id of t as text
                            end if
                        end if
                    end repeat
                end if
            end repeat
            """
        }
        // Search the front normal window only. Existing tabs stay user-owned.
        let select = show ? """
        set targetID to id of tab n of w
        set active tab index of w to n
        set index of w to 1
        activate
        if (id of active tab of front window) is not targetID then return "unverified"
        """ : ""
        let reveal = show ? """
        repeat with n from 1 to (count of tabs of w)
            if (id of tab n of w) is createdID then
                set active tab index of w to n
                exit repeat
            end if
        end repeat
        set index of w to 1
        activate
        if (id of active tab of front window) is not createdID then return "unverified"
        """ : "set originalTab to originalTab"
        let prior = !newTab && !show && accepts(address) ? reuse : ""
        return """
        with timeout of 3 seconds
            tell application id "com.google.Chrome"
                \(prior)
                repeat with w in windows
                    if mode of w is "normal" then
                        if \(newTab ? "false" : "true") then
                        repeat with n from 1 to (count of tabs of w)
                            considering case
                                if (URL of tab n of w as text) is "\(address)" then
                                    \(select)
                                    return "existing"
                                end if
                            end considering
                        end repeat
                        end if
                        set originalTab to id of active tab of w
                        set createdTab to make new tab at end of tabs of w with properties {URL:"\(address)"}
                        set createdID to id of createdTab
                        if \(show ? "true" : "false") then
                            \(reveal)
                        else if (id of active tab of w) is createdID then
                            repeat with n from 1 to (count of tabs of w)
                                if (id of tab n of w) is originalTab then
                                    set active tab index of w to n
                                    exit repeat
                                end if
                            end repeat
                        end if
                        return createdID as text
                    end if
                end repeat
                return ""
            end tell
        end timeout
        """
    }

    // Select only in the front normal window. Never interpolate a title,
    // URL, or free-form speech into AppleScript.
    // Only inspect a fixed public home page. Nothing from the browser
    // (including its actual URL or title) leaves this script except a status.
    static func statusScript(_ address: String) -> String? {
        let homes = Set(WorkSites.addresses.values).union([
            "https://www.primevideo.com/", "https://open.spotify.com/", "https://www.disneyplus.com/"
        ])
        guard homes.contains(address) else { return nil }
        let alternate = address == "https://www.netflix.com/" ? "https://www.netflix.com/browse" : address
        return """
        with timeout of 1 second
            tell application id "com.google.Chrome"
                if (count of windows) is 0 then return "unknown"
                if mode of front window is not "normal" then return "unknown"
                set t to active tab of front window
                set initialID to id of t
                set destination to URL of t
                if destination is not "\(address)" and destination is not "\(alternate)" then return "unknown"
                set busyLoading to loading of t
                set pageTitle to title of t
                if (id of active tab of front window) is not initialID or (URL of t) is not destination then return "unknown"
                if busyLoading then return "loading"
                if pageTitle is "" or pageTitle is "Untitled" then return "selected"
                return "finished"
            end tell
        end timeout
        """
    }

    static func activeStatus(_ url: URL) -> String? {
        if !Thread.isMainThread { return DispatchQueue.main.sync { activeStatus(url) } }
        guard let source = statusScript(url.absoluteString),
              NSWorkspace.shared.frontmostApplication?.bundleIdentifier == bundle else { return nil }
        let target = NSAppleEventDescriptor(bundleIdentifier: bundle)
        guard AEDeterminePermissionToAutomateTarget(target.aeDesc,typeWildCard,typeWildCard,false) == noErr else { return nil }
        var error: NSDictionary?
        guard let status = NSAppleScript(source: source)?.executeAndReturnError(&error).stringValue,
              error == nil, ["selected","finished","loading"].contains(status) else { return nil }
        return status
    }

    static func selectionScript(_ value: String) -> String? {
        let expression: String
        switch value {
        case "next": expression = "(currentIndex mod totalTabs) + 1"
        case "previous": expression = "((currentIndex + totalTabs - 2) mod totalTabs) + 1"
        case "last": expression = "totalTabs"
        default:
            guard let number = Int(value), (1...99).contains(number), String(number) == value else { return nil }
            expression = String(number)
        }
        return """
        with timeout of 3 seconds
            tell application id "com.google.Chrome"
                if (count of windows) is 0 then return "missing"
                set w to front window
                if mode of w is not "normal" then return "private"
                set totalTabs to count of tabs of w
                if totalTabs < 1 then return "missing"
                set currentIndex to active tab index of w
                set targetIndex to \(expression)
                if targetIndex > totalTabs then return "missing"
                set targetID to id of tab targetIndex of w
                set active tab index of w to targetIndex
                activate
                if (id of active tab of front window) is not targetID then return "unverified"
                return targetIndex as text
            end tell
        end timeout
        """
    }

    static func selectTab(_ value: String) -> String {
        guard Thread.isMainThread, let source = selectionScript(value), syncBrowser() else {
            return "Open a normal Chrome window first."
        }
        let target = NSAppleEventDescriptor(bundleIdentifier: bundle)
        guard AEDeterminePermissionToAutomateTarget(target.aeDesc, typeWildCard, typeWildCard, false) == noErr else {
            return "Chrome automation is unavailable. No tab selected."
        }
        var error: NSDictionary?
        let result = NSAppleScript(source:source)?.executeAndReturnError(&error).stringValue
        if error == nil, let result, let index = Int(result), index > 0 {
            return "Selected Chrome tab \(index)."
        }
        if result == "missing" { return "No such tab in the front Chrome window." }
        if result == "private" { return "Select a normal Chrome window first." }
        return "Couldn’t verify the Chrome tab."
    }

    /// Lets macOS ask, once, whether Skyfall may control Chrome. Off the main
    /// thread: the call waits for the answer. macOS can only ask while Chrome
    /// runs, so `launch` opens it behind the setup window first.
    public static func requestControl(launch: Bool = false, then: @escaping @Sendable () -> Void = {}) {
        let ask: @Sendable () -> Void = {
            DispatchQueue.global(qos: .userInitiated).async {
                _ = ChromeAccess.status(ask: true)
                then()
            }
        }
        if !NSRunningApplication.runningApplications(withBundleIdentifier: bundle).isEmpty { return ask() }
        guard launch, let app = NSWorkspace.shared.urlForApplication(withBundleIdentifier: bundle) else { return then() }
        let options = NSWorkspace.OpenConfiguration()
        options.activates = false
        NSWorkspace.shared.openApplication(at: app, configuration: options) { _, _ in ask() }
    }

    public static func open(_ url: URL, show: Bool = false, newTab: Bool = false) -> Bool {
        guard trackable(url) else {return false}
        if !Thread.isMainThread {
            return DispatchQueue.main.sync { open(url,show:show,newTab:newTab) }
        }
        guard syncBrowser(),
              !NSRunningApplication.runningApplications(withBundleIdentifier: bundle).isEmpty else { return false }
        let target = NSAppleEventDescriptor(bundleIdentifier: bundle)
        let ask = !attempted && !ChromeTabs.available  // macOS opens the link without Automation: never interrupt a task to ask
        attempted = true
        guard AEDeterminePermissionToAutomateTarget(target.aeDesc, typeWildCard, typeWildCard, ask) == noErr,
              let source = script(url.absoluteString, previous: accepts(url.absoluteString) ? owned : nil,show:show,newTab:newTab),
              let script = NSAppleScript(source: source) else { return false }
        var error: NSDictionary?
        let result = script.executeAndReturnError(&error)
        guard error == nil, let id = result.stringValue, !id.isEmpty else { return false }
        if id == "unverified" { return false }
        if id == "existing" { return true }
        if accepts(url.absoluteString) {owned = (id, url.absoluteString)}
        created.removeAll { $0.id == id }
        created.append(Entry(id:id,address:url.absoluteString,time:now))
        created=Array(created.suffix(10))
        return true
    }
}

extension ChromeMediaTab {
    // Fixed, local inspection. Do not read form values, cookies or page text.
    // The only mutating operation is focus, never click, type or submit.
    static func inspectionJS(_ operation: String, field: Int) -> String? {
        guard ["inspect","focus","validate"].contains(operation),
              operation == "focus" ? (1...100).contains(field) : field == 0 else { return nil }
        return """
        (() => {
          const visible = e => e.getClientRects().length && getComputedStyle(e).visibility === 'visible';
          const count = s => [...document.querySelectorAll(s)].filter(visible).length;
          const fields = [...document.querySelectorAll('input,textarea,select')].filter(e =>
            visible(e) && !e.disabled && !e.readOnly && !['password','file','hidden','submit','reset','button','image','radio','checkbox'].includes(e.type)
            && !/password|one-time-code|cc-/i.test(e.autocomplete || ''));
          const index = \(field);
          if (index) {
            const e = fields[index - 1];
            if (!e) return 'missing';
            e.focus();
            return document.activeElement === e ? 'focused' : 'changed';
          }
          return [count('a[href]'),count('button,[role=button]'),fields.length,
            fields.filter(e=>!e.validity.valid || e.getAttribute('aria-invalid')==='true').length,
            count('input[type=file]'),count('a[download]'),count('[role=alert]'),count('canvas')].join(',');
        })()
        """
    }

    static func inspectionScript(_ operation: String, field: Int) -> String? {
        guard let js = inspectionJS(operation,field:field) else { return nil }
        let code = js.replacingOccurrences(of:"\n",with:" ")
        return """
        with timeout of 2 seconds
          tell application id "com.google.Chrome"
            if (count of windows) is 0 then return "changed"
            if mode of front window is not "normal" then return "changed"
            set t to active tab of front window
            set beforeID to id of t
            set beforeURL to URL of t
            if beforeURL does not start with "https://" then return "changed"
            if loading of t then return "loading"
            set stats to execute t javascript "\(code)"
            if (id of active tab of front window) is not beforeID or URL of t is not beforeURL then return "changed"
            return stats
          end tell
        end timeout
        """
    }

    /// The page's buttons as Accessibility shows them, without Chrome's permission for scripts.
    private static func pageControls() -> String? {
        guard ChromeTabs.available, let app = NSRunningApplication.runningApplications(withBundleIdentifier: bundle).first else { return nil }
        return ElementReader.controls(pid: app.processIdentifier)
    }

    static func inspect(_ operation:String, field:Int) -> String {
        guard let code = inspectionScript(operation,field:field),
              NSWorkspace.shared.frontmostApplication?.bundleIdentifier == bundle else { return "Select the Chrome page first." }
        let target = NSAppleEventDescriptor(bundleIdentifier:bundle)
        guard AEDeterminePermissionToAutomateTarget(target.aeDesc,typeWildCard,typeWildCard,false) == noErr else { return pageControls() ?? "Chrome automation is unavailable." }
        var error:NSDictionary?
        guard let result = NSAppleScript(source:code)?.executeAndReturnError(&error).stringValue,
              error == nil else { return (operation == "inspect" ? pageControls() : nil) ?? "Chrome didn’t allow page inspection." }
        if result == "focused" && field > 0 { return "Focused field \(field)." }
        if result == "loading" { return "Chrome is still loading the page." }
        if result == "missing" { return "That editable field isn’t visible." }
        let parts = result.split(separator:",",omittingEmptySubsequences:false)
        let n = parts.compactMap { Int($0) }
        guard field == 0, parts.count == 8, n.count == 8, n.allSatisfy({(0...100000).contains($0)}) else { return "I couldn’t verify the active page." }
        if operation == "validate" { return "Checked \(n[2]) editable fields. \(n[3]) flagged as invalid. \(n[6]) visible alerts." }
        return "Chrome shows \(n[0]) links, \(n[1]) buttons, \(n[2]) editable fields, \(n[4]) file inputs, \(n[5]) download links and \(n[7]) canvases."
    }
}
