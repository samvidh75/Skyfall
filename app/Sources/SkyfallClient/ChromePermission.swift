import AppKit
import Carbon

/// macOS can leave an Automation request pending indefinitely. Only the
/// permission query may outlive the caller, never the user's Chrome action.
final class ChromePermission: @unchecked Sendable {
    static let shared = ChromePermission()
    /// Never asked: errAEEventWouldRequireUserConsent.
    static let notAsked: OSStatus = -1744

    private final class Flight: @unchecked Sendable {
        // The group publishes the worker's write before a caller reads it.
        let done = DispatchGroup()
        var status: OSStatus?
    }

    private let lock = NSLock()
    private var flight: Flight?
    private let probe: @Sendable (Bool) -> OSStatus

    init(probe: @escaping @Sendable (Bool) -> OSStatus = { ask in
        let target = NSAppleEventDescriptor(bundleIdentifier: "com.google.Chrome")
        return AEDeterminePermissionToAutomateTarget(target.aeDesc, typeWildCard, typeWildCard, ask)
    }) { self.probe = probe }

    /// macOS's answer, or nil when it has not come within `wait` seconds.
    /// Callers that arrive meanwhile share the running query.
    func status(ask: Bool = false, wait: Double = 0.1) -> OSStatus? {
        lock.lock()
        let current: Flight
        if let flight {
            current = flight
        } else {
            current = Flight()
            flight = current
            current.done.enter()
            DispatchQueue.global(qos: .userInitiated).async {
                current.status = self.probe(ask)
                self.lock.lock()
                self.flight = nil
                self.lock.unlock()
                current.done.leave()
            }
        }
        lock.unlock()
        return current.done.wait(timeout: .now() + wait) == .success ? current.status : nil
    }

    func allowed(ask: Bool = false) -> Bool { status(ask: ask) == noErr }
}
