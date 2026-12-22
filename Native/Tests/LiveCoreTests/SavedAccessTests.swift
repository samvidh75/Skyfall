import Foundation
import XCTest
import LiveCore

final class SavedAccessTests: XCTestCase {
    @MainActor func testRelaunchDoesNotRenewOrStoreKey() async throws {
        let name = "skyfall-tests-" + UUID().uuidString
        let prefs = try XCTUnwrap(UserDefaults(suiteName:name))
        defer { prefs.removePersistentDomain(forName:name) }
        let app = SessionKey(defaults:prefs)
        await app.prepare(remember:true) { "fake-credential" }
        app.clearMemory()
        for _ in 0..<100 {
            let next = SessionKey(defaults:prefs)
            await next.restore { "fake-credential" }
            XCTAssertEqual(next.value,"fake-credential")
            await next.restore { XCTFail("Duplicate read"); return nil }
            next.clearMemory()
        }
        XCTAssertFalse(String(describing:prefs.persistentDomain(forName:name)).contains("fake-credential"))
    }

    @MainActor func testLockedOrTemporaryAccessCannotRestore() async throws {
        let name = "skyfall-tests-" + UUID().uuidString
        let prefs = try XCTUnwrap(UserDefaults(suiteName:name))
        defer { prefs.removePersistentDomain(forName:name) }
        let app = SessionKey(defaults:prefs)
        await app.prepare(remember:true) { "fake" }
        app.lock()
        await SessionKey(defaults:prefs).restore { XCTFail("Revoked"); return nil }
        await app.prepare { "temporary" }
        app.clearMemory()
        await SessionKey(defaults:prefs).restore { XCTFail("Temporary"); return nil }
    }

    @MainActor func testDeniedRestoreDoesNotLoopOrExtend() async throws {
        let name = "skyfall-tests-" + UUID().uuidString
        let prefs = try XCTUnwrap(UserDefaults(suiteName:name))
        defer { prefs.removePersistentDomain(forName:name) }
        let app = SessionKey(defaults:prefs)
        await app.prepare(remember:true) { "fake" }
        let next = SessionKey(defaults:prefs)
        await next.restore { nil }
        await next.restore { XCTFail("Repeated request"); return nil }
        XCTAssertEqual(next.state,.unavailable)
        await next.prepare(remember:true) { "fake" }
        XCTAssertTrue(next.remembers)
    }
    @MainActor func testLegacyMigration() throws {
        for date in [Date.distantPast, Date.distantFuture] {
            let name = UUID().uuidString
            let prefs = try XCTUnwrap(UserDefaults(suiteName:name))
            defer { prefs.removePersistentDomain(forName:name) }
            prefs.set(date,forKey:"skyfall.savedAccessUntil.v2")
            let app = SessionKey(defaults:prefs)
            XCTAssertEqual(app.remembers,date == Date.distantFuture)
            XCTAssertNil(prefs.object(forKey:"skyfall.savedAccessUntil.v2"))
            app.lock()
            XCTAssertFalse(SessionKey(defaults:prefs).remembers)
        }
    }
}
