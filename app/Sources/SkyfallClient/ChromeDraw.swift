import AppKit
import SkyfallCore

/// Chrome stops drawing a window nobody can see: behind a full-screen app or
/// fully covered. Its page goes on and takes clicks, but every picture of it
/// is the last one drawn. A start-up option of Chrome keeps it drawing; where
/// that is missing the picture is known to be old (`frozen`) and the control
/// list, which stays live, is the evidence.
enum ChromeDraw {
    static let option = "--disable-backgrounding-occluded-windows"
    static let browsers: Set<String> = ["com.google.Chrome", "com.google.Chrome.beta", "com.microsoft.edgemac", "com.brave.Browser",
                                        "com.vivaldi.Vivaldi", "com.operasoftware.Opera", "company.thebrowser.Browser"]
    private static let lock = NSLock()
    nonisolated(unsafe) private static var known: [pid_t: Bool] = [:]

    static func isBrowser(_ url: URL?) -> Bool { url.flatMap { Bundle(url: $0)?.bundleIdentifier }.map(browsers.contains) ?? false }

    /// Was this process started with the option?
    static func drawsBehind(_ pid: pid_t) -> Bool {
        lock.lock()
        defer { lock.unlock() }
        if let answer = known[pid] { return answer }
        let answer = arguments(pid).contains(option)
        if known.count > 50 { known = [:] }
        known[pid] = answer
        return answer
    }

    static func arguments(_ pid: pid_t) -> [String] {
        var name = [CTL_KERN, KERN_PROCARGS2, pid], size = 0
        guard sysctl(&name, 3, nil, &size, nil, 0) == 0, size > 4 else { return [] }
        var data = [UInt8](repeating: 0, count: size)
        guard sysctl(&name, 3, &data, &size, nil, 0) == 0, size > 4 else { return [] }
        let count = Int(data.withUnsafeBytes { $0.load(as: Int32.self) })
        // The program's path, padding, then `count` arguments. The environment after them is not read.
        let parts = data[4..<size].split(separator: 0, omittingEmptySubsequences: true)
        return parts.dropFirst().prefix(max(0, count)).map { String(decoding: $0, as: UTF8.self) }
    }

    /// No part of any window of `pid` can be seen. `windows` is front to back, on this Space only.
    static func hidden(_ pid: pid_t, windows: [FrontElements.Window]) -> Bool {
        for w in windows where w.pid == pid {
            for i in 0..<12 {
                for j in 0..<12 where FrontElements.owner(w.x + w.w * (Double(i) + 0.5) / 12, w.y + w.h * (Double(j) + 0.5) / 12, windows: windows) == pid {
                    return false
                }
            }
        }
        return true
    }

    static func frozen(_ pid: pid_t) -> Bool {
        guard let id = NSRunningApplication(processIdentifier: pid)?.bundleIdentifier, browsers.contains(id), !drawsBehind(pid) else { return false }
        return hidden(pid, windows: ElementReader.onScreenWindows())
    }

    /// Quit Chrome and open it again with the option and the same tabs. Only
    /// when the user asked: a page can hold something not yet saved, and then
    /// Chrome asks about it itself and stays open.
    @MainActor static func reopen() async -> SystemControls.Outcome {
        func out(_ done: Bool, _ say: String) -> SystemControls.Outcome { .init(done: done, say: say) }
        let ws = NSWorkspace.shared
        guard let at = ws.urlForApplication(withBundleIdentifier: "com.google.Chrome") else { return out(false, "Chrome isn’t installed.") }
        let keeper = FrontKeeper()
        if let chrome = NSRunningApplication.runningApplications(withBundleIdentifier: "com.google.Chrome").first {
            if drawsBehind(chrome.processIdentifier) { return out(true, "Chrome is already set up. I can see it behind your window.") }
            chrome.terminate()
            for _ in 0..<80 where !chrome.isTerminated { try? await Task.sleep(for: .milliseconds(100)) }
            guard chrome.isTerminated else { return out(false, "Chrome didn’t close. It may be asking you about a page or a download. Answer it, then say “reopen Chrome” again.") }
        }
        let options = NSWorkspace.OpenConfiguration()
        options.arguments = [option, "--restore-last-session"]
        options.activates = false
        for _ in 0..<3 {
            if let app = try? await ws.openApplication(at: at, configuration: options) {
                keeper.keep(whileActingOn: app.processIdentifier, for: 4)
                return out(true, "Chrome is back with your tabs. Now I can see it while you work in another app.")
            }
            try? await Task.sleep(for: .milliseconds(500))
        }
        return out(false, "Chrome closed but didn’t open again. Open it from the Dock; your tabs are under History.")
    }
}
