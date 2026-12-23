import AppKit
import ApplicationServices
import SkyfallCore

/// Carries out a `SystemControl` with macOS's own switches, never by finding
/// buttons on the screen. Each one says whether it could check the result.
@MainActor enum SystemControls {
    /// done: it was carried out, and checked where macOS lets it be checked.
    struct Outcome { let done: Bool; let say: String }

    static func perform(_ control: SystemControl) async -> Outcome {
        switch control.action {
        case .volumeUp, .volumeDown, .volumeSet, .mute, .unmute: return sound(control)
        case .pause, .resume, .nextTrack, .previousTrack, .brightnessUp, .brightnessDown:
            guard let key = control.mediaKey, press(mediaKey: key) else { return failed("I couldn’t press that key.") }
            return Outcome(done: true, say: "")
        case .minimize: return window(control, attribute: kAXMinimizedAttribute, on: true, word: "minimize")
        case .fullScreen: return window(control, attribute: "AXFullScreen", on: true, word: "make full screen")
        case .exitFullScreen: return window(control, attribute: "AXFullScreen", on: false, word: "take out of full screen")
        case .hide:
            guard let app = app(named: control.value) else { return missing(control.value) }
            guard app.hide() else { return failed("I couldn’t hide " + name(app) + ".") }
            return Outcome(done: true, say: "")
        case .screenshot: return await screenshot()
        case .lockScreen: return lock()
        case .showNextOpen: return failed("")  // ClientSession: the executor does it
        case .showDesktop, .missionControl:
            let mission = URL(fileURLWithPath: "/System/Applications/Mission Control.app")
            let options = NSWorkspace.OpenConfiguration()
            if control.action == .showDesktop { options.arguments = ["1"] }
            do {
                _ = try await NSWorkspace.shared.openApplication(at: mission, configuration: options)
                return Outcome(done: true, say: "")
            } catch { return failed("I couldn’t open Mission Control.") }
        }
    }

    private static func failed(_ why: String) -> Outcome { Outcome(done: false, say: why) }
    private static func missing(_ name: String) -> Outcome {
        failed(name.isEmpty ? "I couldn’t tell which app is in front." : name + " isn’t running.")
    }
    private static func name(_ app: NSRunningApplication) -> String { app.localizedName ?? "the app" }

    // MARK: Sound

    private static func run(_ script: String) -> NSAppleEventDescriptor? {
        var error: NSDictionary?
        let result = NSAppleScript(source: script)?.executeAndReturnError(&error)
        return error == nil ? result : nil
    }

    /// nil when the output has no volume of its own (many HDMI screens).
    private static func level() -> Int? {
        run("output volume of (get volume settings)")?.stringValue.flatMap { Int($0) }
    }

    private static func sound(_ control: SystemControl) -> Outcome {
        if control.action == .mute || control.action == .unmute {
            let muted = control.action == .mute
            guard run(SystemControl.soundScript(muted: muted)) != nil,
                  run("output muted of (get volume settings)")?.booleanValue == muted else {
                return failed("This sound output can’t be muted from the Mac.")
            }
            return Outcome(done: true, say: "")
        }
        guard let now = level(), let target = control.volume(from: now) else {
            return failed("This sound output sets its own volume.")
        }
        guard run(SystemControl.soundScript(volume: target, muted: target == 0 ? nil : false)) != nil,
              let after = level(), abs(after - target) <= 3 else { return failed("The volume didn’t change.") }
        return Outcome(done: true, say: "Volume \(after)%.")
    }

    // MARK: Keys

    private static func press(mediaKey key: Int) -> Bool {
        for down in [true, false] {
            guard let event = NSEvent.otherEvent(with: .systemDefined, location: .zero,
                                                 modifierFlags: NSEvent.ModifierFlags(rawValue: down ? 0xA00 : 0xB00),
                                                 timestamp: 0, windowNumber: 0, context: nil, subtype: 8,
                                                 data1: SystemControl.keyData(key, down: down), data2: -1)?.cgEvent else { return false }
            event.setIntegerValueField(.eventSourceUserData, value: Skyfall.eventTag)
            event.post(tap: .cghidEventTap)
        }
        return true
    }

    /// Control-Command-Q, macOS's own shortcut.
    private static func lock() -> Outcome {
        for down in [true, false] {
            guard let event = CGEvent(keyboardEventSource: nil, virtualKey: 12, keyDown: down) else { return failed("I couldn’t lock the screen.") }
            event.flags = [.maskControl, .maskCommand]
            event.setIntegerValueField(.eventSourceUserData, value: Skyfall.eventTag)
            event.post(tap: .cghidEventTap)
        }
        return Outcome(done: true, say: "")
    }

    // MARK: Windows

    /// "" is the app in front. A name must match one running app exactly.
    private static func app(named name: String) -> NSRunningApplication? {
        let own = ProcessInfo.processInfo.processIdentifier
        if name.isEmpty {
            guard let front = NSWorkspace.shared.frontmostApplication, front.processIdentifier != own else { return nil }
            return front
        }
        let key = AppClose.key(name)
        let matches = NSWorkspace.shared.runningApplications.filter { app in
            app.activationPolicy == .regular && !app.isTerminated && app.processIdentifier != own
                && [app.localizedName, app.bundleURL?.deletingPathExtension().lastPathComponent]
                    .compactMap { $0 }.contains { AppClose.key($0) == key }
        }
        return matches.count == 1 ? matches.first : nil
    }

    private static func window(_ control: SystemControl, attribute: String, on: Bool, word: String) -> Outcome {
        guard let app = app(named: control.value) else { return missing(control.value) }
        let element = AXUIElementCreateApplication(app.processIdentifier)
        AXUIElementSetMessagingTimeout(element, 0.5)
        var ref: CFTypeRef?
        for which in [kAXFocusedWindowAttribute, kAXMainWindowAttribute] where ref == nil {
            AXUIElementCopyAttributeValue(element, which as CFString, &ref)
        }
        guard let ref, CFGetTypeID(ref) == AXUIElementGetTypeID() else { return failed(name(app) + " has no window in front.") }
        let target = ref as! AXUIElement
        AXUIElementSetMessagingTimeout(target, 0.5)
        guard AXUIElementSetAttributeValue(target, attribute as CFString, on ? kCFBooleanTrue : kCFBooleanFalse) == .success else {
            return failed("I couldn’t " + word + " the " + name(app) + " window.")
        }
        return Outcome(done: true, say: "")
    }

    // MARK: Screenshot

    /// Saved where the user's own screenshots go. The picture is never sent.
    private static func screenshot() async -> Outcome {
        let files = FileManager.default
        let chosen = UserDefaults(suiteName: "com.apple.screencapture")?.string(forKey: "location").map { ($0 as NSString).expandingTildeInPath }
        var isFolder: ObjCBool = false
        let folder: URL
        if let chosen, files.fileExists(atPath: chosen, isDirectory: &isFolder), isFolder.boolValue {
            folder = URL(fileURLWithPath: chosen, isDirectory: true)
        } else {
            folder = files.homeDirectoryForCurrentUser.appendingPathComponent("Desktop", isDirectory: true)
        }
        let file = folder.appendingPathComponent(SystemControl.screenshotName(Date()))
        let task = Process()
        task.executableURL = URL(fileURLWithPath: "/usr/sbin/screencapture")
        task.arguments = ["-x", file.path]
        let ended: Bool = await withCheckedContinuation { done in
            task.terminationHandler = { done.resume(returning: $0.terminationStatus == 0) }
            do { try task.run() } catch {
                task.terminationHandler = nil
                done.resume(returning: false)
            }
        }
        guard ended, files.fileExists(atPath: file.path) else {
            return failed("I couldn’t save a screenshot. Check Skyfall’s Screen Recording permission.")
        }
        return Outcome(done: true, say: "Screenshot saved in " + folder.lastPathComponent + ".")
    }
}
