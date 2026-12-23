import Foundation
import Testing
@testable import SkyfallClient

@Test @MainActor func stalledChromePermissionDoesNotBlockNextCommand() {
    let release = DispatchSemaphore(value: 0)
    let started = DispatchSemaphore(value: 0)
    defer { release.signal() }
    let permission = ChromePermission { _ in
        started.signal()
        _ = release.wait(timeout: .now() + 2)
        return noErr
    }
    let start = ProcessInfo.processInfo.systemUptime
    #expect(!permission.allowed(ask: true))
    #expect(started.wait(timeout: .now() + 0.3) == .success)
    #expect(!permission.allowed())
    #expect(ProcessInfo.processInfo.systemUptime - start < 0.6)
    #expect(started.wait(timeout: .now()) == .timedOut)
}

@Test @MainActor func chromePermissionRunsOffMainAndRespectsDenial() {
    let permission = ChromePermission { ask in !Thread.isMainThread && ask ? noErr : -1743 }
    #expect(permission.status(ask: true, wait: 5) == noErr)
    #expect(permission.status(wait: 5) == -1743)
}

@Test func chromePermissionSharesAnAnswerThatComesLate() {
    let release = DispatchSemaphore(value: 0)
    let permission = ChromePermission { _ in
        _ = release.wait(timeout: .now() + 5)
        return noErr
    }
    #expect(permission.status(wait: 0.05) == nil)
    release.signal()
    #expect(permission.status(wait: 5) == noErr)
}
