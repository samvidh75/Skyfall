import Testing
import Security
@testable import SkyfallClient
@Test func resolveExistingSkyfallKey() {
    let old = "GEMINI_API_KEY", current = "Skyfall Live v2"
    #expect(KeychainStore.resolve(old) { $0 == old ? errSecSuccess : errSecItemNotFound } == old)
    #expect(KeychainStore.resolve(old) { _ in errSecSuccess } == current)
    #expect(KeychainStore.resolve(old) { _ in errSecItemNotFound } == current)
    var calls = 0
    let denied = KeychainStore.resolve(old) { _ in calls += 1; return errSecAuthFailed }
    #expect(denied == current && calls == 1)
}

@Test func oneUnlockSurvivesReconnectAndRejectsReentry() {
    let gate = KeyAccessGate()
    var calls = 0
    func fetch() -> String? { calls += 1; return "fixture" }
    let value = gate.read("test", interactive: true) {
        let nested = gate.read("test", interactive: true, fetch: fetch)
        #expect(nested == nil)
        return fetch()
    }
    #expect(value == "fixture")
    for _ in 0..<25 {
        #expect(gate.read("test", interactive: false, fetch: fetch) == "fixture")
    }
    #expect(calls == 1)
    #expect(gate.read("other", interactive: true) { nil } == nil)
    gate.invalidate()
    #expect(gate.read("test", interactive: true) { nil } == nil)
}

@Test func denialIsNotRetriedAndSleepInvalidatesInFlightRead() {
    let gate = KeyAccessGate()
    var attempts = 0
    let denied = gate.read("test", interactive: true) { attempts += 1; return nil }
    #expect(denied == nil && attempts == 1)
    let stale = gate.read("test", interactive: true) { gate.invalidate(); return "fixture" }
    #expect(stale == nil)
    #expect(gate.read("test", interactive: true) { nil } == nil)
}

@Test func replacementDiscardsUnlock() {
    let gate = KeyAccessGate()
    _ = gate.read("test", interactive: true) { "old" }
    #expect(gate.change { true })
    #expect(gate.read("test", interactive: true) { "new" } == "new")
}

@Test func quietReadReusedUntilInvalidated() {
    let gate = KeyAccessGate()
    var reads = 0
    func read() -> String? { reads += 1; return "sample" }
    #expect(gate.read("one", interactive: false, fetch: read) == "sample")
    #expect(gate.read("one", interactive: true, fetch: read) == "sample")
    #expect(reads == 1)
    gate.invalidate()
    #expect(gate.read("one", interactive: false, fetch: read) == "sample")
    #expect(reads == 2)
}

@Test func successfulSaveAvoidsImmediateSecondRead() {
    let gate = KeyAccessGate()
    #expect(gate.save("sample", value: "first") { true })
    #expect(!gate.save("sample", value: "rejected") { false })
    #expect(gate.read("sample", interactive: false) { nil } == "first")
    #expect(gate.save("sample", value: "replacement") { true })
    #expect(gate.read("sample", interactive: false) { nil } == "replacement")
    #expect(gate.read("other", interactive: false) { nil } == nil)
    gate.invalidate()
    #expect(gate.read("sample", interactive: false) { nil } == nil)
}

@Test func sleepDuringSaveDoesNotRestoreSessionAccess() {
    let gate = KeyAccessGate()
    #expect(gate.save("sample", value: "temporary") { gate.invalidate(); return true })
    #expect(gate.read("sample", interactive: false) { nil } == nil)
}

@Test func catchesWrongProviderInKeyPicker() {
    var draft = KeychainDraft()
    draft.value = " AIza-fixture "
    #expect(draft.providerWarning(account: "OPENAI_API_KEY") != nil)
    #expect(draft.providerWarning(account: "GEMINI_API_KEY") == nil)
    draft.value = "sk-fixture"
    #expect(draft.providerWarning(account: "GEMINI_API_KEY") != nil)
}

@Test func geminiStoragePrecedence() {
    let account = "GEMINI_API_KEY"
    #expect(KeychainStore.preferred(account) { _ in errSecSuccess } == "Skyfall Gemini")
    #expect(KeychainStore.preferred(account) { $0 == "Skyfall Live v2" ? errSecSuccess : errSecItemNotFound } == "Skyfall Live v2")
    #expect(KeychainStore.preferred(account) { $0 == account ? errSecSuccess : errSecItemNotFound } == account)
    var calls = 0
    let result = KeychainStore.preferred(account) { _ in calls += 1; return errSecInteractionNotAllowed }
    #expect(result == "Skyfall Gemini" && calls == 1)
    #expect(KeychainStore.preferred("OPENAI_API_KEY") { _ in errSecSuccess } == "OPENAI_API_KEY")
}

@Test func unlockDiscoversQuietlyAndRequestsExactlyOneSecret() {
    for source in ["Skyfall Gemini", "Skyfall Live v2", "GEMINI_API_KEY"] {
        var requests = [String]()
        let result = KeychainStore.readOne("GEMINI_API_KEY", interactive: true, lookup: { name in
            var permitted = DarwinBoolean(true)
            #expect(SecKeychainGetUserInteractionAllowed(&permitted) == errSecSuccess)
            #expect(!permitted.boolValue)
            return name == source ? errSecSuccess : errSecItemNotFound
        }, data: { name in requests.append(name); return "fixture" })
        #expect(result == "fixture")
        #expect(requests == [source])
    }
}

@Test func explicitUnlockNeverRetriesAnotherAccountOnDenial() {
    var requests = [String]()
    let result = KeychainStore.readOne("GEMINI_API_KEY", interactive: true,
        lookup: { _ in errSecSuccess }, data: { name in requests.append(name); return nil })
    #expect(result == nil)
    #expect(requests == ["Skyfall Gemini"])
}
