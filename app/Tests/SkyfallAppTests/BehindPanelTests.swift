import Foundation
import Testing
@testable import SkyfallApp

struct BehindPanelTests {
    @Test func typedQuestion() {
        #expect(BehindPanel.matches("What application is visible behind Bossmouse? Answer only; do not click anything."))
        #expect(BehindPanel.matches("Which app is behind the Bossmouse panel?"))
        #expect(!BehindPanel.matches("What app is behind Bossmouse? Click it."))
        #expect(!BehindPanel.matches("What application is behind Bossmouse's design?"))
    }

    @Test @MainActor func submitBeforeCollapse() {
        let state = onboardingState()
        state.mode = .background
        state.appBehindPanel = { "Codex" }
        var replies = [String]()
        state.resultBanner = { replies.append($0) }
        let prompt = "What application is visible behind Bossmouse? Answer only; do not click anything."
        state.draft = prompt
        state.ask(prompt)
        #expect(replies == ["Codex"])
        #expect(state.draft.isEmpty)
        #expect(state.answer == "Codex")
        state.appBehindPanel = { nil }
        state.ask(prompt)
        #expect(replies.last?.contains("couldn’t verify") == true)
        #expect(state.session == nil)
    }

    @Test func windowOrder() {
        let frame = CGRect(x: -900, y: 35, width: 400, height: 500)
        let own = BehindPanel.Window(pid: 1, frame: frame, layer: 25)
        let codex = BehindPanel.Window(pid: 2, frame: frame, layer: 0)
        let finder = BehindPanel.Window(pid: 3, frame: frame, layer: 0)
        let other = BehindPanel.Window(pid: 4, frame: frame.offsetBy(dx: 1500, dy: 0), layer: 0)
        let partial = BehindPanel.Window(pid: 5, frame: frame.offsetBy(dx: 200, dy: 0), layer: 0)
        let overlay = BehindPanel.Window(pid: 6, frame: frame, layer: 10)
        func resolve(_ windows: [BehindPanel.Window]) -> Int32? {
            BehindPanel.owner(panel: frame, below: windows, own: 1)
        }
        #expect(resolve([own, other, codex, finder]) == 2)
        #expect(resolve([finder, codex]) == 3)
        #expect(resolve([own, other]) == nil)
        #expect(resolve([partial, codex]) == nil)
        #expect(resolve([overlay, finder]) == nil)
        #expect(resolve([]) == nil)
    }
}

@Test func editorEvidenceRequiresCorrectHostAndEditorRoute() throws {
    for (app,path) in [("canva","www.canva.com/design/example/edit"),("photoshop","photoshop.adobe.com/id/example")] {
        #expect(CanvasEvidence.editor(try #require(URL(string:"https://" + path)), app:app))
        #expect(!CanvasEvidence.editor(try #require(URL(string:"http://" + path)), app:app))
        #expect(!CanvasEvidence.editor(try #require(URL(string:"https://example.org/" + path)), app:app))
        #expect(!CanvasEvidence.editor(try #require(URL(string:"https://www.canva.com/")), app:app))
        #expect(!CanvasEvidence.creationLabel("Create and publish",app:app))
        #expect(!CanvasEvidence.creationLabel("Start free trial",app:app))
    }
    #expect(CanvasEvidence.creationLabel("Create new design",app:"canva"))
    #expect(CanvasEvidence.creationLabel("Create",app:"photoshop"))
}

@Test func panelLanguageAndEditorOrigins() {
    #expect(BehindPanel.matches("Which window is underneath this panel?"))
    #expect(!BehindPanel.matches("Which window is underneath this panel? Close it"))
    #expect(!CanvasEvidence.editor(URL(string:"https://www.canva.com:8080/design/test/edit")!,app:"canva"))
    #expect(CanvasEvidence.creationLabel("Create document",app:"photoshop"))
    #expect(!CanvasEvidence.creationLabel("Create document",app:"canva"))
}
