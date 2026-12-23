@testable import SkyfallApp
import SkyfallCore
import Testing

@Test func onlyAnotherCopysPermissionsAreCleared() {
    #expect(StaleGrants.stale(screen: false, accessibility: false, signature: "new", last: "old") == ["ScreenCapture", "Accessibility"])
    #expect(StaleGrants.stale(screen: false, accessibility: true, signature: "new", last: nil) == ["ScreenCapture"])
    #expect(StaleGrants.stale(screen: true, accessibility: true, signature: "new", last: "old").isEmpty)
    // The same copy again: the person turned it off, or has not restarted yet.
    #expect(StaleGrants.stale(screen: false, accessibility: false, signature: "new", last: "new").isEmpty)
    #expect(StaleGrants.stale(screen: false, accessibility: false, signature: "", last: nil).isEmpty)
}
