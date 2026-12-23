import Foundation
import Testing
@testable import SkyfallCore

@Suite struct SystemControlTests {
    @Test func onlyKnownActionsWithTheRightValueAreAccepted() {
        #expect(SystemControl(action: "mute", value: "")?.action == .mute)
        #expect(SystemControl(action: "hide", value: "Google Chrome")?.value == "Google Chrome")
        #expect(SystemControl(action: "volume_set", value: "40")?.volume(from: 90) == 40)
        for (action, value) in [("shutdown", ""), ("mute", "now"), ("volume_set", ""), ("volume_set", "101"), ("volume_set", "-5"),
                                ("volume_set", "4 & beep"), ("volume_set", "٤"), ("hide", "a\nb"), ("hide", String(repeating: "x", count: 61))] {
            #expect(SystemControl(action: action, value: value) == nil, "\(action) \(value)")
        }
    }

    @Test func theVolumeStaysInRange() {
        #expect(SystemControl(action: "volume_up", value: "")?.volume(from: 50) == 60)
        #expect(SystemControl(action: "volume_up", value: "")?.volume(from: 97) == 100)
        #expect(SystemControl(action: "volume_down", value: "")?.volume(from: 4) == 0)
        #expect(SystemControl(action: "mute", value: "")?.volume(from: 50) == nil)
        #expect(SystemControl.soundScript(volume: 40, muted: false) == "set volume output volume 40 without output muted")
        #expect(SystemControl.soundScript(muted: true) == "set volume with output muted")
    }

    @Test func mediaKeysAreTheOnesOnTheKeyboard() {
        #expect(SystemControl(action: "pause", value: "")?.mediaKey == SystemControl(action: "resume", value: "")?.mediaKey)
        #expect(SystemControl(action: "next_track", value: "")?.mediaKey == 17)
        #expect(SystemControl(action: "minimize", value: "")?.mediaKey == nil)
        #expect(SystemControl.keyData(16, down: true) == 0x100A00)
        #expect(SystemControl.keyData(16, down: false) == 0x100B00)
    }

    @Test func screenshotsAreNamedLikeTheOnesFromMacOS() throws {
        let zone = try #require(TimeZone(secondsFromGMT: 0))
        #expect(SystemControl.screenshotName(Date(timeIntervalSince1970: 0), zone: zone) == "Screenshot 1970-01-01 at 00.00.00.png")
    }

    @Test func openTheScreenshotFindsTheNewestOne() {
        let at = { Date(timeIntervalSince1970: $0) }
        #expect(SystemControl(action: "show_screenshot", value: "")?.action == .showScreenshot)
        #expect(SystemControl.newestScreenshot([("Screenshot 1.png", at(1)), ("Screen Shot 2.png", at(5)), ("notes.png", at(9)),
                                                ("Screenshot.txt", at(10))]) == "Screen Shot 2.png")
        #expect(SystemControl.newestScreenshot([("a.png", at(1))]) == nil)
    }
}
