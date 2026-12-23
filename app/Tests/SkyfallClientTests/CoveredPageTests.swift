import CoreGraphics
import Testing
@testable import SkyfallClient

@Suite struct CoveredPageTests {
    let view = CGRect(x: 0, y: 100, width: 800, height: 600)
    func row(_ y: Double, _ h: Double = 40) -> CGRect { CGRect(x: 10, y: y, width: 700, height: h) }

    @Test func picksWhatLiesAboutThatFarOn() {
        let rows = (0..<60).map { row(100 + Double($0) * 40) }
        #expect(CoveredPage.pick(rows, in: view, .down, distance: 300) == 21)  // ends 280 below the edge
        #expect(CoveredPage.pick(rows, in: view, .up, distance: 300) == nil)
        #expect(CoveredPage.pick(rows.map { $0.offsetBy(dx: 0, dy: -800) }, in: view, .up, distance: 400) == 10)
        #expect(CoveredPage.pick(rows, in: view, .down, distance: 20_000) == 59)
    }

    @Test func countsRowsSqueezedAgainstTheEdge() {
        let rows = (0..<15).map { row(100 + Double($0) * 40) } + (0..<30).map { _ in row(699, 1) }
        #expect(CoveredPage.pick(rows, in: view, .down, distance: 400) == 24)
        #expect(CoveredPage.pick(rows, in: view, .down, distance: 20_000) == 44)
        #expect(CoveredPage.pick(Array(rows.prefix(15)), in: view, .down, distance: 400) == nil)
    }

    @Test func aContainerLargerThanTheViewIsNotATarget() {
        #expect(CoveredPage.pick([CGRect(x: 0, y: 100, width: 800, height: 5000)], in: view, .down, distance: 400) == nil)
    }

    @Test func direction() {
        #expect(CoveredPage.way(dx: 0, dy: 5) == .down)
        #expect(CoveredPage.way(dx: -9, dy: 5) == .left)
        #expect(CoveredPage.way(dx: 0, dy: 0) == nil)
    }

    /// Chrome refuses the first name; Electron apps take it.
    @Test func asksForThePageByTheNameTheAppTakes() {
        typealias M = SecureFieldMask
        var asked: [String] = []
        func ask(chromium: Bool, takes: String?, readsOnAfter: Bool = false) -> M.FlagOutcome {
            asked = []
            return M.webTree(chromium: chromium, read: { name in
                .value(readsOnAfter && asked.contains(name as String))
            }, set: { asked.append($0 as String); return ($0 as String) == takes })
        }
        #expect(ask(chromium: true, takes: "AXManualAccessibility") == .flipped && asked.count == 1)
        #expect(ask(chromium: true, takes: "AXEnhancedUserInterface") == .flipped && asked.count == 2)
        #expect(ask(chromium: true, takes: nil) == .refused)
        #expect(ask(chromium: false, takes: "AXEnhancedUserInterface") == .failed && asked == ["AXManualAccessibility"])
    }
}
