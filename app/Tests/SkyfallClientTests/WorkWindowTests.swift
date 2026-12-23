import CoreGraphics
import Testing
@testable import SkyfallClient

/// Which window is worked in, and when the user's app is brought back. That
/// a click reaches Chrome behind another app can only be seen on a Mac.
@Suite struct WorkWindowTests {
    private func w(_ id: CGWindowID, _ pid: pid_t, _ frame: CGRect, on: Bool = true, _ title: String = "x") -> WorkWindow.Listed {
        .init(id: id, pid: pid, frame: frame, onScreen: on, title: title)
    }
    private let big = CGRect(x: 0, y: 0, width: 1000, height: 700)

    @Test func theWindowOnScreenComesFirstThenTheMainOneOfAnotherSpace() {
        let strip = w(1, 7, CGRect(x: 0, y: 0, width: 1000, height: 30))
        let away = w(2, 7, big, on: false), small = w(3, 7, CGRect(x: 0, y: 0, width: 300, height: 200))
        #expect(WorkWindow.main(of: 7, in: [strip, away, small])?.id == 3)
        #expect(WorkWindow.main(of: 7, in: [strip, away])?.id == 2)
        #expect(WorkWindow.main(of: 7, in: [strip]) == nil)
        #expect(WorkWindow.main(of: 8, in: [away]) == nil)
    }

    @Test func aCoveredOrAwayWindowIsNotInFullView() {
        let mine = WorkWindow(pid: 7, id: 2, frame: big)
        #expect(WorkWindow.inFullView(mine, in: [w(2, 7, big), w(9, 5, big)]))
        #expect(!WorkWindow.inFullView(mine, in: [w(9, 5, big), w(2, 7, big)]))
        #expect(!WorkWindow.inFullView(mine, in: [w(2, 7, big, on: false)]))
        #expect(WorkWindow.inFullView(mine, in: [w(4, 7, big), w(2, 7, big)]))  // its own dialog
    }

    @Test func theUsersAppComesBackUnlessTheySwitched() {
        #expect(FrontKeeper.shouldReturn(user: 1, acted: 2, front: 2, userInputAge: 5, elapsed: 0.1))
        #expect(!FrontKeeper.shouldReturn(user: 1, acted: 2, front: 2, userInputAge: 0.05, elapsed: 0.1))
        #expect(!FrontKeeper.shouldReturn(user: 2, acted: 2, front: 2, userInputAge: 5, elapsed: 0.1))
        #expect(!FrontKeeper.shouldReturn(user: 1, acted: 2, front: 3, userInputAge: 5, elapsed: 0.1))
    }

    @Test func theFocusRecordNamesOneWindow() {
        let r = SkyLight.record(window: 0x01020304, active: true)
        #expect(r.count == 248 && r[0x04] == 0xF8 && r[0x08] == 0x0D && Array(r[0x3C..<0x40]) == [4, 3, 2, 1] && r[0x8A] == 1)
        #expect(SkyLight.record(window: 1, active: false)[0x8A] == 2)
    }

    @Test func closingAllTabsSaysWhatIsReallyLeft() {
        #expect(ChromeTabs.closedAll((5, 0), keepingCurrent: false) == "Closed all 5 tabs.")
        #expect(ChromeTabs.closedAll((3, 2), keepingCurrent: false).contains("2 are still open"))
        #expect(ChromeTabs.closedAll(nil, keepingCurrent: true).contains("no other tabs"))
    }

    @Test func aVideoCanBeSelectedWithoutBringingChromeForward() throws {
        let url = "https://www.youtube.com/watch?v=0123456789_&autoplay=1"
        let behind = try #require(ChromeMediaTab.script(url, previous: nil, show: true, forward: false))
        #expect(!behind.contains("activate\n") && behind.contains("set active tab index of w to n"))
        #expect(try #require(ChromeMediaTab.script(url, previous: nil, show: true)).contains("activate"))
    }
}
