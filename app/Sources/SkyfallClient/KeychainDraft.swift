import Foundation

/// Editable state for a credential form. The submitted text is retained until
/// the Keychain accepts the replacement.
public struct KeychainDraft {
    public var value = ""
    public private(set) var replacing = false
    public private(set) var saveFailed = false

    public init() {}

    public var canSave: Bool { !trimmedValue.isEmpty }

    public func providerWarning(account: String) -> String? {
        if account == "OPENAI_API_KEY" && trimmedValue.hasPrefix("AIza") {
            return "This looks like a Google key. Select GEMINI_API_KEY before pasting it."
        }
        if account == "GEMINI_API_KEY" && trimmedValue.hasPrefix("sk-") {
            return "This looks like a different provider’s key. Check the selected provider."
        }
        return nil
    }

    public mutating func beginReplacement() {
        replacing = true
        saveFailed = false
    }

    @discardableResult
    public mutating func save(using persist: (String) -> Bool) -> Bool {
        let key = trimmedValue
        guard !key.isEmpty else { return false }
        guard persist(key) else {
            saveFailed = true
            return false
        }
        self = KeychainDraft()
        return true
    }

    private var trimmedValue: String {
        value.trimmingCharacters(in: .whitespacesAndNewlines)
    }
}
