import Testing
@testable import SkyfallCore

/// Whole-screen Background mode: whose controls are listed, and which.
@Suite struct FrontElementsTests {
    typealias Window = FrontElements.Window
    let app = Window(pid: 10, x: 100, y: 100, w: 400, h: 300)

    @Test func onlyWholeScreenBackgroundWithTheSettingOn() {
        #expect(FrontElements.applies(enabled: true, mode: .background, capture: .screen, targetApp: nil))
        #expect(!FrontElements.applies(enabled: false, mode: .background, capture: .screen, targetApp: nil))
        #expect(!FrontElements.applies(enabled: true, mode: .background, capture: .app, targetApp: nil))
        #expect(!FrontElements.applies(enabled: true, mode: .background, capture: .screen, targetApp: "Notes"))
        for mode in InputMode.allCases where mode != .background {
            #expect(!FrontElements.applies(enabled: true, mode: mode, capture: .screen, targetApp: nil))
        }
    }

    @Test func aControlOnShowIsListed() {
        #expect(FrontElements.visible(frame: [120, 120, 60, 20], pid: 10, windows: [app]))
        // Another app behind it, or beside it in front, changes nothing.
        let behind = Window(pid: 20, x: 0, y: 0, w: 900, h: 900), beside = Window(pid: 30, x: 180, y: 120, w: 100, h: 100)
        #expect(FrontElements.visible(frame: [120, 120, 60, 20], pid: 10, windows: [beside, app, behind]))
    }

    @Test func aCoveredControlIsNot() {
        let all = Window(pid: 20, x: 100, y: 100, w: 400, h: 300)
        #expect(!FrontElements.visible(frame: [120, 120, 60, 20], pid: 10, windows: [all, app]))
        // A corner is covered: a click there would land in the other app.
        let corner = Window(pid: 20, x: 170, y: 130, w: 100, h: 100)
        #expect(!FrontElements.visible(frame: [120, 120, 60, 20], pid: 10, windows: [corner, app]))
        // A panel of the same app on top: still that app's to act in.
        let panel = Window(pid: 10, x: 110, y: 110, w: 200, h: 100)
        #expect(FrontElements.visible(frame: [120, 120, 60, 20], pid: 10, windows: [panel, app]))
    }

    @Test func aControlOutsideItsWindowIsNot() {
        #expect(!FrontElements.visible(frame: [120, 700, 60, 20], pid: 10, windows: [app]))  // scrolled out
        #expect(!FrontElements.visible(frame: [120, 120, 60, 20], pid: 10, windows: []))
        #expect(!FrontElements.visible(frame: [120, 120], pid: 10, windows: [app]))  // frame unknown
        // A long document: only the part inside the window counts, so a window
        // over the hidden part does not matter.
        let below = Window(pid: 20, x: 100, y: 420, w: 400, h: 100)
        #expect(FrontElements.visible(frame: [100, 100, 400, 500], pid: 10, windows: [below, app]))
    }

    @Test func theTopWindowOwnsAPoint() {
        let over = Window(pid: 20, x: 300, y: 100, w: 400, h: 300)
        #expect(FrontElements.owner(350, 150, windows: [over, app]) == 20)
        #expect(FrontElements.owner(150, 150, windows: [over, app]) == 10)
        #expect(FrontElements.owner(5, 5, windows: [over, app]) == nil)
    }

    @Test func theAppInUseComesFirstAndNeverSkyfall() {
        #expect(FrontElements.order(working: 7, front: 9, own: 1) == [7, 9])
        #expect(FrontElements.order(working: nil, front: 9, own: 1) == [9])
        #expect(FrontElements.order(working: 9, front: 9, own: 1) == [9])
        #expect(FrontElements.order(working: 1, front: 1, own: 1).isEmpty)
        #expect(FrontElements.order(working: -1, front: nil, own: 1).isEmpty)
    }

    @Test func onlyRealInputMovesTheAppInUse() {
        for via in ["ax-press", "ax-focus", "pid-events", "workspace"] { #expect(FrontElements.acted(via: via)) }
        for via in ["none", "noop", "overlay", "dry-run", "ax-read", "clipboard"] { #expect(!FrontElements.acted(via: via)) }
    }

    @Test func aRelaunchedAppGetsANewTable() {
        func entry(_ pid: Int32) -> ElementEntry<Int> {
            ElementEntry(info: AXElementInfo(role: "AXButton", title: "Send", x: 0, y: 0, w: 9, h: 9), actionable: true,
                         snapshot: ElementSnapshot(role: "AXButton", name: "Send", frame: [0, 0, 9, 9], enabled: true, pid: pid), ref: 1)
        }
        #expect(ElementOrdering.sameTable([entry(4)], [entry(4)]))
        #expect(!ElementOrdering.sameTable([entry(4)], [entry(5)]))
    }
}
