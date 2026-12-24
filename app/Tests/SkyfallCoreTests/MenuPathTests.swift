import Testing
@testable import SkyfallCore

@Suite struct MenuPathTests {
    @Test func aPathIsNamesInOrder() {
        #expect(MenuPath("")?.names == [])
        #expect(MenuPath("File > Export As…")?.names == ["File", "Export As…"])
        #expect(MenuPath("File > ") == nil)
        #expect(MenuPath("a > b > c > d > e > f") == nil)
    }

    @Test func onlyTheSameNameIsFound() {
        let menu = [MenuPath.Entry(title: "Export As…"), .init(title: "Delete"), .init(title: "Delete All"), .init(title: "Copy"), .init(title: "copy")]
        #expect(MenuPath.find("export as", in: menu) == 0)
        #expect(MenuPath.find("Delete", in: menu) == 1)
        #expect(MenuPath.find("Del", in: menu) == nil)
        #expect(MenuPath.find("Copy", in: menu) == nil)  // two of them
    }

    @Test func aMenuIsWrittenOnOneLine() {
        #expect(MenuPath.text([.init(title: "Wrap", marked: true), .init(title: ""), .init(title: "Zoom", enabled: false, opensMenu: true)])
            == "Wrap (on) | Zoom (opens a menu, not available now)")
    }
}
