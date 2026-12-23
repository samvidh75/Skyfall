import SkyfallClient
import AppKit
import ApplicationServices
import Carbon

struct Failure: LocalizedError {
    let errorDescription: String?
    init(_ text: String) { errorDescription = text }
}

enum Desktop {
    static func read(_ element: AXUIElement, _ key: String) -> CFTypeRef? {
        AXUIElementSetMessagingTimeout(element, 0.12)
        var value: CFTypeRef?
        guard AXUIElementCopyAttributeValue(element, key as CFString, &value) == .success else { return nil }
        return value
    }
    static func element(_ target: AXUIElement, _ key: String) -> AXUIElement? {
        guard let ref = read(target, key), CFGetTypeID(ref) == AXUIElementGetTypeID() else { return nil }
        return (ref as! AXUIElement)
    }
    static func focus(_ app: AXUIElement) -> AXUIElement? { element(app, kAXFocusedUIElementAttribute) }
    static func safe(_ node: AXUIElement) -> Bool {
        guard let role = read(node,kAXRoleAttribute) as? String, !role.isEmpty else { return false }
        let sub = read(node,kAXSubroleAttribute) as? String ?? ""
        return !role.contains("Secure") && !sub.contains("Secure")
    }
    static func front() -> NSRunningApplication? {
        guard !IsSecureEventInputEnabled(), AXIsProcessTrusted(),
              let app = NSWorkspace.shared.frontmostApplication, let identifier = app.bundleIdentifier,
              identifier != Bundle.main.bundleIdentifier,
              !["password","securityagent","keychain","loginwindow","authkit","systempreferences","wallet"].contains(where: identifier.lowercased().contains)
        else { return nil }
        return app
    }
    static func sharingAllowed() -> Bool {
        guard let app = front() else { return false }
        let root = AXUIElementCreateApplication(app.processIdentifier)
        AXUIElementSetMessagingTimeout(root,0.1)
        var value: CFTypeRef?
        let result = AXUIElementCopyAttributeValue(root,kAXFocusedUIElementAttribute as CFString,&value)
        if result == .noValue { return true }
        guard result == .success, let ref = value, CFGetTypeID(ref) == AXUIElementGetTypeID() else { return false }
        return safe(ref as! AXUIElement)
    }
    static func backgroundConfiguration() -> NSWorkspace.OpenConfiguration {
        let config = NSWorkspace.OpenConfiguration()
        config.activates = false
        config.hides = true
        config.hidesOthers = false
        config.promptsUserIfNeeded = false
        config.addsToRecentItems = false
        config.createsNewApplicationInstance = false
        config.allowsRunningApplicationSubstitution = false
        return config
    }

    @MainActor static func openBackground(_ url: URL) async throws -> NSRunningApplication {
        guard let identifier = Bundle(url:url)?.bundleIdentifier else { throw Failure("Missing app identity") }
        // Reopening a running app can reveal windows even with activation off.
        let running = NSRunningApplication.runningApplications(withBundleIdentifier:identifier)
        if let existing = running.first(where:{ !$0.isTerminated && $0.bundleURL?.standardizedFileURL == url.standardizedFileURL }) {
            return existing
        }
        guard running.isEmpty, !Task.isCancelled else { throw Failure("Another copy is running") }
        return try await NSWorkspace.shared.openApplication(at:url,configuration:backgroundConfiguration())
    }

    static func application(_ name: String) -> URL? {
        guard !name.isEmpty, !name.contains("/"), name.count < 100 else { return nil }
        for dir in ["/System/Applications","/System/Applications/Utilities","/Applications"] {
            let file = URL(fileURLWithPath:dir).appendingPathComponent(name + ".app")
            if let bundle = Bundle(url:file), let id = bundle.bundleIdentifier, id != Bundle.main.bundleIdentifier,
               bundle.executableURL != nil { return file }
        }
        return nil
    }
}

import LiveCore
extension Desktop {
    static func videoURL(_ video:VideoRequest, excluding:Set<String> = []) async throws -> URL {
        var request = URLRequest(url:video.search,timeoutInterval:8)
        request.setValue("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 Version/17.0 Safari/605.1.15",forHTTPHeaderField:"User-Agent")
        let session = URLSession(configuration:.ephemeral)
        defer { session.invalidateAndCancel() }
        let (data,response) = try await session.data(for:request)
        try Task.checkCancellation()
        guard (response as? HTTPURLResponse)?.statusCode == 200, response.url?.host == "www.youtube.com",
              data.count < 8000000 else { throw Failure("YouTube search unavailable") }
        let page = String(decoding:data,as:UTF8.self)
        return video.match(page, excluding:excluding) ?? video.nearest(page, excluding:excluding) ?? video.search
    }
    @MainActor static func sendToChrome(_ video:URL) async throws {
        try Task.checkCancellation()
        // Chrome holds a video back until its tab is the selected one. Chrome
        // itself stays behind what the user is doing.
        if ChromeMediaTab.open(video,show:true,forward:false) { return }
        guard WebCommand.allowed(video),
              let chrome = application("Google Chrome"),Bundle(url:chrome)?.bundleIdentifier == "com.google.Chrome" else { throw Failure("Chrome unavailable") }
        let config = backgroundConfiguration()
        config.hides = false
        try Task.checkCancellation()
        let app = try await NSWorkspace.shared.open([video],withApplicationAt:chrome,configuration:config)
        guard app.bundleIdentifier == "com.google.Chrome", !app.isTerminated else { throw Failure("Chrome did not open") }
    }
}

// Read only Chrome's exposed accessibility tree. No global media keys or focus changes.
enum ChromePlayer {
    struct Snapshot {
        let page: AXUIElement
        let button: AXUIElement
        let slider: AXUIElement
        let url: URL
        let playing: Bool
        let seconds: Double
    }
    static func document(_ node:AXUIElement) -> URL? {
        Desktop.read(node,"AXURL") as? URL
    }
    static func classes(_ node:AXUIElement) -> [String] {
        Desktop.read(node,"AXDOMClassList") as? [String] ?? []
    }
    static func snapshot(_ target:URL) -> Snapshot? {
        guard AXIsProcessTrusted(), !IsSecureEventInputEnabled(), let wanted = PlaybackProof.id(target),
              let chrome = NSRunningApplication.runningApplications(withBundleIdentifier:"com.google.Chrome").first else { return nil }
        let root = AXUIElementCreateApplication(chrome.processIdentifier)
        let deadline = ProcessInfo.processInfo.systemUptime + 0.45
        var pending = [(root, Optional<AXUIElement>.none)]
        var button:AXUIElement?, slider:AXUIElement?, active:AXUIElement?
        var budget = 700
        while let (node,parent) = pending.popLast(), budget > 0, !Task.isCancelled,
              ProcessInfo.processInfo.systemUptime < deadline {
            budget -= 1
            guard let role = Desktop.read(node,"AXRole") as? String else { continue }
            var page = parent
            if role == "AXWebArea" {
                guard parent == nil, let url = document(node), PlaybackProof.id(url) == wanted else { continue }
                active = node; page = node; button = nil; slider = nil
            }
            if let page, let active, CFEqual(page,active) {
                if classes(node).contains("ad-showing") { return nil }
                if role == "AXButton", classes(node).contains("ytp-play-button") { button = node }
                if role == "AXSlider", classes(node).contains("ytp-progress-bar") { slider = node }
                if let button, let slider, let url = document(page), PlaybackProof.id(url) == wanted,
                   let seconds = Desktop.read(slider,"AXValue") as? NSNumber {
                    let label = (Desktop.read(button,"AXDescription") as? String ?? Desktop.read(button,"AXTitle") as? String ?? "").lowercased()
                    guard ["pause","pause (k)","play","play (k)"].contains(label) else { return nil }
                    return Snapshot(page:page,button:button,slider:slider,url:url,playing:label.hasPrefix("pause"),seconds:seconds.doubleValue)
                }
            }
            if let children = Desktop.read(node,"AXChildren") as? [AXUIElement] {
                for child in children.prefix(100).reversed() { pending.append((child,page)) }
            }
        }
        return nil
    }
    static func verify(_ target:URL, action:PlayerCommand? = nil) async -> Bool {
        guard AXIsProcessTrusted() else { return false }
        var previous:Double?
        var pressed = false
        let end = ProcessInfo.processInfo.systemUptime + 6
        while !Task.isCancelled, ProcessInfo.processInfo.systemUptime < end {
            if let sample = snapshot(target) {
                if let action, !pressed, sample.playing == (action == .pause) {
                    guard !Task.isCancelled, !IsSecureEventInputEnabled(),
                          document(sample.page) == sample.url, classes(sample.button).contains("ytp-play-button"),
                          AXUIElementPerformAction(sample.button,kAXPressAction as CFString) == .success else { return false }
                    pressed = true
                } else if action == .pause && !sample.playing { return true }
                else if action != .pause, sample.playing {
                    if let previous, PlaybackProof.confirmed(target,document:sample.url,earlier:previous,later:sample.seconds,pauseVisible:true) { return true }
                    previous = sample.seconds
                } else { previous = nil }
            }
            do { try await Task.sleep(for:.milliseconds(480)) } catch { return false }
        }
        return false
    }
}
