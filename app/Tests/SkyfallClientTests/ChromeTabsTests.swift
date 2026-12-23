import CoreGraphics
@testable import SkyfallClient
import Testing

private let strip = ["Inbox (3) - Gmail", "Netflix", "YouTube", "Netflix Help Center", "BBC News - Audio playing", "Plan - Google Docs"]

@Test func tabNamesLoseWhatChromeAdds() {
    #expect(ChromeTabs.clean("BBC News - Audio playing") == "BBC News")
    #expect(ChromeTabs.clean("Plan - Google Docs - Memory usage - 120 MB") == "Plan - Google Docs")
    #expect(ChromeTabs.clean("Plan - Google Docs") == "Plan - Google Docs")
}

@Test func aSpokenNameFindsItsTab() {
    #expect(ChromeTabs.matches("netflix", in: strip) == [1])  // the exact title, not the help page
    #expect(ChromeTabs.matches("netflix.com", in: strip) == [1])
    #expect(ChromeTabs.matches("gmail", in: strip) == [0])
    #expect(ChromeTabs.matches("bbc", in: strip) == [4])
    #expect(ChromeTabs.matches("google docs", in: strip) == [5])
    #expect(ChromeTabs.matches("tube", in: strip).isEmpty)  // whole words only
    #expect(ChromeTabs.matches("a", in: strip).isEmpty)
    #expect(ChromeTabs.matches("news", in: ["BBC News", "Fox News"]).count == 2)  // two: ask, never guess
}

@Test func nextLastAndNumbersLeadToOneTab() {
    #expect(ChromeTabs.index("next", count: 3, current: 2) == 0)
    #expect(ChromeTabs.index("previous", count: 3, current: 0) == 2)
    #expect(ChromeTabs.index("last", count: 3, current: 0) == 2)
    #expect(ChromeTabs.index("2", count: 3, current: 0) == 1)
    for bad in ["4", "0", "-1", "02", "x", ""] { #expect(ChromeTabs.index(bad, count: 3, current: 0) == nil) }
    #expect(ChromeTabs.index("next", count: 0, current: 0) == nil)
}

@Test func onlyShortcutsAreReportedNeverTyping() {
    #expect(UserActions.shortcut(code: 14, characters: "E", flags: [.maskCommand, .maskShift]) == "cmd+shift+e")
    #expect(UserActions.shortcut(code: 36, characters: "\r", flags: .maskCommand) == "cmd+return")
    #expect(UserActions.shortcut(code: 14, characters: "e", flags: []) == nil)
    #expect(UserActions.shortcut(code: 14, characters: "E", flags: .maskShift) == nil)
    #expect(UserActions.shortcut(code: 14, characters: "é", flags: .maskAlternate) == nil)
    #expect(UserActions.shortcut(code: 14, characters: "é", flags: .maskCommand) == nil)
    #expect(UserActions.shortcut(code: 14, characters: nil, flags: .maskCommand) == nil)
    #expect(UserActions.roles.isDisjoint(with: AXNode.textRoles) && !UserActions.roles.contains("AXLink"))
}

@Test func gitHubTabsAreFoundWithoutTheirNameInTheTitle() {
    let tabs = ["samvidh75/Skyfall: An open-source agent", "walidboulanouar/freefall: The agent", "Fix it · Pull Request #12 · a/b", "Netflix", "Mail 1/2 today"]
    #expect(ChromeTabs.matches("github", in: tabs) == [0, 1, 2])
    #expect(ChromeTabs.confirms("github", title: tabs[0], host: "github.com"))
    #expect(!ChromeTabs.confirms("github", title: tabs[0], host: "example.com"))  // looked like it, was not
    #expect(!ChromeTabs.confirms("github", title: tabs[0], host: nil))
    #expect(ChromeTabs.confirms("netflix", title: "Netflix", host: nil))
}
