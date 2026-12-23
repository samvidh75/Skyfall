import SkyfallCore
import Testing
@testable import SkyfallClient

struct HeardTabTests {
    let open = ["Quarterly deck - Gamma", "Photoshop on the web", "owner/repo: a tool", "Inbox - Gmail"]

    @Test func aMisheardNameFindsTheOneTab() {
        #expect(ChromeTabs.heard("gama", in: open) == "gamma")
        #expect(ChromeTabs.matches(ChromeTabs.meant("Gama", in: open), in: open) == [0])
        #expect(ChromeTabs.meant("photoshop", in: open) == "photoshop")
    }

    @Test func nothingCloseMeansNothing() {
        for name in ["canva", "figma", "mail", "netflix", "it"] { #expect(ChromeTabs.heard(name, in: open) == nil) }
        #expect(ChromeTabs.heard("gama", in: ["Gamma", "Gamo"]) == nil)
        #expect(ChromeTabs.heard("gama", in: []) == nil)
    }

    @Test func theAutomationPathFindsItToo() {
        let rows = [NamedChromeTab(id: "1", title: "Deck", url: "https://gamma.app/docs/1"), NamedChromeTab(id: "2", title: "Photoshop", url: "https://photoshop.adobe.com/")]
        #expect(NamedChromeTab.meant("gama", in: rows) == "gamma" && NamedChromeTab.meant("canva", in: rows) == "canva")
    }

    @Test func seekTakesSecondsOnly() {
        #expect(SystemControl(action: "seek", value: "-30") != nil && SystemControl(action: "seek", value: "10") != nil)
        for bad in ["", "0", "+5", "901", "ten"] { #expect(SystemControl(action: "seek", value: bad) == nil) }
        #expect(SystemControl(action: "duplicate_tab", value: "") != nil)
    }
}
