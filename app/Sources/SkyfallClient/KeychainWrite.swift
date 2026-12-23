import Foundation
import Security
import LocalAuthentication

public enum KeychainWrite {
    /// `remove`: an entry that another copy of the app made can refuse the
    /// change. The person just gave a new value, so it replaces that entry.
    public static func save(update: () -> OSStatus, insert: () -> OSStatus, remove: (() -> OSStatus)? = nil) -> Bool {
        let status = update()
        if status != errSecSuccess, status != errSecItemNotFound, let remove {
            return remove() == errSecSuccess && insert() == errSecSuccess
        }
        if status == errSecItemNotFound { return insert() == errSecSuccess }
        return status == errSecSuccess
    }
}

// Serialize login Keychain calls because its interaction flag is process-wide.
// An explicit unlock may show UI. Background requests never enable UI.
final class KeyAccessGate: @unchecked Sendable {
    private let access = NSLock()
    private let state = NSLock()
    private var generation = 0
    private var unlocked: [String: String] = [:]

    func cached(_ id: String) -> String? { state.withLock { unlocked[id] } }
    func contains(_ id: String) -> Bool { state.withLock { unlocked[id] != nil } }

    func invalidate() {
        state.withLock {
            generation &+= 1
            unlocked.removeAll()
        }
    }

    func quiet<T>(_ fallback: T, _ body: () -> T) -> T {
        guard access.try() else { return fallback }
        defer { access.unlock() }
        return Self.withoutPrompts(fallback, body)
    }

    static func withoutPrompts<T>(_ fallback: T, _ body: () -> T) -> T {
        var previous = DarwinBoolean(false)
        guard SecKeychainGetUserInteractionAllowed(&previous) == errSecSuccess,
              SecKeychainSetUserInteractionAllowed(false) == errSecSuccess else { return fallback }
        defer { _ = SecKeychainSetUserInteractionAllowed(previous.boolValue) }
        return body()
    }

    func change(_ body: () -> Bool) -> Bool {
        guard access.try() else { return false }
        defer { access.unlock() }
        invalidate()
        return body()
    }

    // Reuse a value just accepted by Keychain, under the same session rules
    // as an unlocked read. A sleep/quit during the write wins over caching.
    func save(_ id: String, value: String, persist: () -> Bool) -> Bool {
        guard !value.isEmpty, access.try() else { return false }
        defer { access.unlock() }
        let token = state.withLock { generation }
        guard persist() else { return false }
        state.withLock {
            if generation == token { unlocked[id] = value }
        }
        return true
    }

    func read(_ id: String, interactive: Bool, fetch: () -> String?) -> String? {
        // Never queue a second password sheet behind the first one.
        if interactive || Thread.isMainThread {
            guard access.try() else { return nil }
        } else {
            access.lock()
        }
        defer { access.unlock() }
        let (token, existing) = state.withLock { (generation, unlocked[id]) }
        if let existing { return existing }
        guard let value = interactive ? fetch() : Self.withoutPrompts(nil, fetch),
              !value.isEmpty else { return nil }
        return state.withLock {
            guard generation == token else { return nil }
            // Reuse a successful read for this app session only.
            unlocked[id] = value
            return value
        }
    }
}

/// API keys live in the login Keychain as generic passwords (service
/// `ai.skyfall.desktop`, account = the env var name). They are never read back
/// into the UI. The local desktop preview stores Gemini separately.
/// `SKYFALL_KEYCHAIN_SERVICE` points tests at a throwaway service.
public enum KeychainStore {
    public static var service = ProcessInfo.processInfo.environment["SKYFALL_KEYCHAIN_SERVICE"] ?? "ai.skyfall.desktop"

    // Only the desktop client uses the local Gemini credential. CLI tools,
    // tests and other providers continue using their own service.
    public static var usesLocalGemini: Bool { desktopGemini != nil }

    static var desktopGemini: LocalGemini? {
        guard Bundle.main.object(forInfoDictionaryKey: "SkyfallLocalGemini") as? Bool == true else { return nil }
        guard service == "ai.skyfall.desktop", Bundle.main.bundleIdentifier == "ai.skyfall.desktop",
              !CommandLine.arguments.contains("--self-test") else { return nil }
        if let i = CommandLine.arguments.firstIndex(of: "--credential-probe") {
            guard CommandLine.arguments.count == i + 3,
                  let id = UUID(uuidString: CommandLine.arguments[i + 1]) else { return nil }
            return LocalGemini(directory: FileManager.default.temporaryDirectory
                .appendingPathComponent("skyfall-probe-" + id.uuidString))
        }
        let base = FileManager.default.homeDirectoryForCurrentUser
        return LocalGemini(directory: base.appendingPathComponent("Library/Application Support/Skyfall/Credentials"))
    }

    // Explicit one-time import. Never invoke from startup, voice, or model actions.
    public static func importSavedGemini(interactive: Bool) -> Bool {
        guard let local = desktopGemini, !CommandLine.arguments.contains("--credential-probe"),
              local.read() == nil else { return false }
        return gate.change {
            let load = {
                readOne(gemini, interactive: interactive, lookup: attributes) { source in
                    fetch(account: gemini, source: source, interactive: interactive)
                }
            }
            let value = interactive ? load() : KeyAccessGate.withoutPrompts(nil, load)
            guard let value, !value.hasPrefix("sk-") else { return false }
            return local.save(value, replacing: false)
        }
    }

    private static let gate = KeyAccessGate()
    public static func clearSession() { gate.invalidate() }

    // Match an existing Bossmouse item before saving or reading. Never retry
    // after a denial or inspect another service.
    static func resolve(_ account: String, status: (String) -> OSStatus) -> String {
        guard account == "GEMINI_API_KEY" else { return account }
        let current = "Skyfall Live v2"
        guard status(current) == errSecItemNotFound, status(account) == errSecSuccess else { return current }
        return account
    }
    static let gemini = "GEMINI_API_KEY"
    static let personal = "Skyfall Gemini"
    static func preferred(_ account: String, status: (String) -> OSStatus) -> String {
        guard account == gemini else { return account }
        // Never try an older credential after a denial.
        guard status(personal) == errSecItemNotFound else { return personal }
        return resolve(account, status: status)
    }

    private static func attributes(_ name: String) -> OSStatus {
        let q: [String:Any] = [kSecClass as String:kSecClassGenericPassword,
            kSecAttrService as String:service, kSecAttrAccount as String:name,
            kSecReturnAttributes as String:true]
        return SecItemCopyMatching(q as CFDictionary, nil)
    }

    private static func storageAccount(_ account: String) -> String {
        preferred(account, status: attributes)
    }

    // Never show UI for discovery. Only the selected account's data request
    // may prompt. An unlock neither writes nor copies a credential.
    static func readOne(_ account: String, interactive: Bool,
                        lookup: (String) -> OSStatus, data: (String) -> String?) -> String? {
        let source: String? = interactive
            ? KeyAccessGate.withoutPrompts(nil as String?) { Optional(preferred(account, status: lookup)) }
            : preferred(account, status: lookup)
        guard let source else { return nil }
        return data(source)
    }

    @discardableResult
    public static func save(_ value: String, account: String) -> Bool {
        let clean = value.trimmingCharacters(in: .whitespacesAndNewlines)
        if account == gemini, let local = desktopGemini { return local.save(clean) }
        return gate.save(service + "\0" + account, value: clean) {
            let query: [String: Any] = [kSecClass as String: kSecClassGenericPassword,
                                        kSecAttrService as String: service, kSecAttrAccount as String: account == gemini ? personal : account]
            let attributes: [String: Any] = [kSecValueData as String: Data(clean.utf8),
                                             kSecAttrAccessible as String: kSecAttrAccessibleWhenUnlocked]
            return KeychainWrite.save(
                update: { SecItemUpdate(query as CFDictionary, attributes as CFDictionary) },
                insert: { SecItemAdd(query.merging(attributes) { _, new in new } as CFDictionary, nil) },
                remove: { SecItemDelete(query as CFDictionary) }
            )
        }
    }

    /// Only for handing the key to the brain process the app starts; never shown in the UI.
    public static func read(account: String) -> String? {
        read(account: account, interactive: false)
    }

    // UI redraws must never queue behind a password sheet. Publish only
    // account names, never values, for the duration of an explicit unlock.
    private static let lock = NSLock()
    private static var blocked = Set<String>()
    public static func cached(account: String) -> String? {
        if account == gemini, let local = desktopGemini { return local.read() }
        return gate.cached(service + "\0" + account)
    }
    public static func accessBlocked(account: String) -> Bool {
        lock.withLock { blocked.contains(service + "\0" + account) }
    }
    private static var snapshot: Set<String>?
    private static var known: Set<String>? { lock.withLock { snapshot } }

    public static func read(account: String, interactive: Bool) -> String? {
        if account == gemini, let local = desktopGemini { return local.read() }
        let id = service + "\0" + account
        return gate.read(id, interactive: interactive) {
            if interactive { lock.withLock { snapshot = [account] } }
            defer { if interactive { lock.withLock { snapshot = nil } } }
            return readOne(account, interactive: interactive, lookup: attributes) { source in
                fetch(account: account, source: source, interactive: interactive)
            }
        }
    }

    private static func fetch(account: String, source: String, interactive: Bool) -> String? {
        var q: [String: Any] = [kSecClass as String: kSecClassGenericPassword, kSecAttrService as String: service,
                                kSecAttrAccount as String: source, kSecReturnData as String: true,
                                kSecMatchLimit as String: kSecMatchLimitOne]
        if !interactive {
            let context = LAContext()
            context.interactionNotAllowed = true
            q[kSecUseAuthenticationContext as String] = context
        }
        var out: CFTypeRef?
        let status = SecItemCopyMatching(q as CFDictionary, &out)
        lock.withLock {
            let id = service + "\0" + account
            if status == errSecSuccess || status == errSecItemNotFound { blocked.remove(id) }
            else { blocked.insert(id) }
        }
        guard status == errSecSuccess, let d = out as? Data else { return nil }
        guard let value = String(data: d, encoding: .utf8)?.trimmingCharacters(in: .whitespacesAndNewlines),
              !value.isEmpty else { return nil }
        return value
    }

    public static func has(account: String) -> Bool {
        if account == gemini, let local = desktopGemini { return local.read() != nil }
        if gate.contains(service + "\0" + account) { return true }
        if let known { return known.contains(account) }
        return gate.quiet(false) { hasItem(account) }
    }

    private static func hasItem(_ account: String) -> Bool {
        let q: [String: Any] = [kSecClass as String: kSecClassGenericPassword, kSecAttrService as String: service,
                                kSecAttrAccount as String: storageAccount(account), kSecReturnAttributes as String: true]
        return SecItemCopyMatching(q as CFDictionary, nil) == errSecSuccess
    }

    @discardableResult
    public static func delete(account: String) -> Bool {
        if account == gemini, let local = desktopGemini { return local.remove() }
        return gate.change {
            let q: [String: Any] = [kSecClass as String: kSecClassGenericPassword, kSecAttrService as String: service,
                                    kSecAttrAccount as String: storageAccount(account)]
            return SecItemDelete(q as CFDictionary) == errSecSuccess
        }
    }

    /// The account names saved under this app's service (never the values).
    public static func accounts() -> [String] {
        var names = known ?? Set(gate.quiet([]) { listAccounts() })
        if let local = desktopGemini {
            names.remove(gemini)
            if local.read() != nil { names.insert(gemini) }
        }
        return names.sorted()
    }

    private static func listAccounts() -> [String] {
        let q: [String: Any] = [kSecClass as String: kSecClassGenericPassword, kSecAttrService as String: service,
                                kSecReturnAttributes as String: true, kSecMatchLimit as String: kSecMatchLimitAll]
        var out: CFTypeRef?
        guard SecItemCopyMatching(q as CFDictionary, &out) == errSecSuccess,
              let items = out as? [[String: Any]] else { return [] }
        return Set(items.compactMap { $0[kSecAttrAccount as String] as? String }
            .map { $0 == "Skyfall Live v2" || $0 == personal ? gemini : $0 }).sorted()
    }

    /// The keys for `accounts` that are saved, as env var name -> value.
    public static func keys(for accounts: [String], read: (String) -> String? = KeychainStore.read) -> [String: String] {
        var out: [String: String] = [:]
        for a in accounts { if let v = read(a), !v.isEmpty { out[a] = v } }
        return out
    }
}
