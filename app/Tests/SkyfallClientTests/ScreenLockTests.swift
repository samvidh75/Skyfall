import SkyfallCore
import Testing
@testable import SkyfallClient

struct ScreenLockTests {
    @Test func onlyALockedSessionCounts() {
        #expect(ScreenLock.isOn(["CGSSessionScreenIsLocked": true]))
        #expect(!ScreenLock.isOn(["CGSSessionScreenIsLocked": false]))
        #expect(!ScreenLock.isOn([:]))
        #expect(!ScreenLock.isOn(nil))
    }

    @Test func aLockedMacIsNotClicked() {
        let e = Executor(mode: .background, targetApp: nil, clock: SessionClock())
        e.isLocked = { true }
        #expect(e.execute(.press(keys: ["return"]), mapping: nil).error == "mac_locked")
    }

    @Test func aLockedMacSendsNoPicture() {
        let mask = SecureFieldMask()
        mask.isLocked = { true }
        #expect(mask.verdict(.screen(front: nil)) == .hold(.locked))
    }
}
