import AppKit
import CoreGraphics
import Security

/// macOS ties a permission to one app's exact signature. After another copy of
/// Bossmouse is installed, System Settings can still show its switch as on while
/// macOS refuses this copy. Such an entry is removed once per signature, so the
/// switch tells the truth and the person can allow this copy. Nothing is granted here.
enum StaleGrants {
    static let key = "permissionsSignature"
    static let bundles = ["ai.skyfall.desktop", "ai.skyfall.app"]  // the second: older builds

    /// The services to clear. None for a signature that was handled before: what is off then was turned off by the person.
    static func stale(screen: Bool, accessibility: Bool, signature: String, last: String?) -> [String] {
        guard !signature.isEmpty, signature != last else { return [] }
        return (screen ? [] : ["ScreenCapture"]) + (accessibility ? [] : ["Accessibility"])
    }

    /// The same text means that macOS keeps this app's permissions over an update.
    static func signature() -> String? {
        var code: SecCode?
        var file: SecStaticCode?
        var requirement: SecRequirement?
        var text: CFString?
        guard SecCodeCopySelf([], &code) == errSecSuccess, let code,
              SecCodeCopyStaticCode(code, [], &file) == errSecSuccess, let file,
              SecCodeCopyDesignatedRequirement(file, [], &requirement) == errSecSuccess, let requirement,
              SecRequirementCopyString(requirement, [], &text) == errSecSuccess else { return nil }
        return text as String?
    }

    static func clearOnce(store: UserDefaults = .standard) {
        guard Bundle.main.bundleIdentifier == bundles[0], !CommandLine.arguments.contains(where: { $0.hasPrefix("--") }),
              let signature = signature() else { return }
        for service in stale(screen: CGPreflightScreenCaptureAccess(), accessibility: AXIsProcessTrusted(),
                             signature: signature, last: store.string(forKey: key)) {
            for bundle in bundles {
                let reset = Process()
                reset.executableURL = URL(fileURLWithPath: "/usr/bin/tccutil")
                reset.arguments = ["reset", service, bundle]
                reset.standardOutput = FileHandle.nullDevice
                reset.standardError = FileHandle.nullDevice
                if (try? reset.run()) != nil { reset.waitUntilExit() }
            }
        }
        store.set(signature, forKey: key)
    }
}
