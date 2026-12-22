import XCTest
import LiveCore

private actor MockStore {
    private var calls = 0
    func read() -> String {
        calls += 1
        return "test-value"
    }
    func count() -> Int { calls }
}

final class SessionKeyTests: XCTestCase {
    @MainActor func testSharedAccessAcrossThreeModes() async {
        let store = MockStore()
        let key = SessionKey()
        XCTAssertNil(key.value)
        for _ in 0..<3 {
            await key.prepare { await store.read() }
            XCTAssertEqual(key.value, "test-value")
        }
        let count = await store.count()
        XCTAssertEqual(count,1)
        key.lock()
        XCTAssertNil(key.value)
        await key.prepare { await store.read() }
        let refreshed = await store.count()
        XCTAssertEqual(refreshed,2)
    }

    @MainActor func testDenialDoesNotLoop() async {
        let key = SessionKey()
        await key.prepare { nil }
        XCTAssertEqual(key.state,.unavailable)
        for _ in 0..<3 { XCTAssertNil(key.value) }
        await key.prepare { "temporary" }
        XCTAssertEqual(key.value,"temporary")
    }

    @MainActor func testOverlapAndLockDuringRequest() async {
        let key = SessionKey()
        let store = MockStore()
        let first = Task { @MainActor in
            await key.prepare {
                try? await Task.sleep(for:.milliseconds(40))
                return "late"
            }
        }
        while key.state == .locked { await Task.yield() }
        await key.prepare { await store.read() }
        let n = await store.count()
        XCTAssertEqual(n,0)
        key.lock()
        await first.value
        XCTAssertNil(key.value)
        XCTAssertEqual(key.state,.locked)
    }
}
