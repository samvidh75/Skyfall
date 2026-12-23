import Foundation
import Testing
@testable import SkyfallApp
@testable import SkyfallCore
@testable import SkyfallClient

@MainActor struct WorkflowTests {
    @Test func directCodeWindow() {
        let state = onboardingState()
        state.mode = .background
        var shown = [WorkDraft]()
        state.presentCode = { shown.append($0) }
        state.resultBanner = { _ in Issue.record("Unexpected command banner") }
        let data = ["format":"code", "text":"```python\nprint(42)\n```"]
        state.receiveWork("writing.preview",data)
        state.receiveWork("writing.preview",["format":"code","text":""])
        state.mode = .dryRun
        state.receiveWork("writing.preview",data)
        #expect(shown.map { $0.export.content } == ["print(42)\n"])
        #expect(state.workDrafts.isEmpty)
    }
    @Test func mixedResultsRemainVisible() {
        let state = onboardingState()
        state.mode = .background
        var banners: [String] = []
        var mails: [WorkDraft] = []
        state.resultBanner = { banners.append($0) }
        state.openGmail = { mails.append($0) }
        state.receiveWork("calculation.preview", ["text":"15 plus 27 is 42"])
        state.receiveWork("writing.preview", ["format":"email","text":"Subject: Demo"])
        state.receiveWork("writing.preview", ["format":"code","text":"print(1)"])
        #expect(banners.first == "15 plus 27 is 42")
        #expect(state.workDrafts.count == 1 && mails.count == 1)
        state.mode = .dryRun
        state.receiveWork("calculation.preview", ["text":"not allowed"])
        #expect(banners == ["15 plus 27 is 42", "Draft ready · Open Bossmouse to review"])
    }

    @Test func sourceExport() throws {
        let state = onboardingState()
        state.mode = .background
        let reply = "Example\n```python\nprint(42)\n```\nCheck the output."
        state.receiveWork("writing.preview", ["format":"code","text":reply])
        var draft = try #require(state.workDrafts.first)
        #expect(draft.code && !draft.email)
        #expect(draft.export.name == "Draft.py")
        #expect(draft.export.content == "print(42)\n")
        draft.text += reply
        #expect(draft.export.name == "Draft.md")
        #expect(draft.export.content == draft.text)
        #expect(state.scheduledWork.isEmpty)
    }

    @Test func aResearchReportIsShownAsOne() {
        let state = onboardingState()
        state.mode = .background
        var banners: [String] = []
        state.resultBanner = { banners.append($0) }
        let text = "# NVIDIA\n\n## Verdict\n\nUp.\n\n## Sources\n\n1. A (a.com) https://a.com/\n"
        state.receiveWork("writing.preview", ["format":"report","text":text,"combined":"NVDA is up."])
        #expect(banners == ["NVDA is up."])
        #expect(state.workDrafts.first?.report == true)
        #expect(state.workDrafts.first?.export.name == "Research.md")
        #expect(!WorkDraft(email: false, text: "A poem").report)
        #expect(!WorkDraft(email: false, text: text, code: true).report)
    }

    @Test func gmailDraftIsEncodedAndUnsent() throws {
        let state = onboardingState()
        state.mode = .background
        var deliveries: [WorkDraft] = []
        state.openGmail = { deliveries.append($0) }
        let payload = ["format":"email","text":"Subject: A+B & C\n\nTest &to=someone@example.com #1 + 50%"]
        state.receiveWork("writing.preview", payload)
        #expect(state.workDrafts.isEmpty)
        let url = try #require(deliveries.first?.gmailURL)
        #expect(url.host == "mail.google.com")
        #expect(!url.absoluteString.contains("+"))
        let items = try #require(URLComponents(url: url, resolvingAgainstBaseURL: false)?.queryItems)
        #expect(items.map(\.name) == ["view","fs","su","body"])
        #expect(items[2].value == "A+B & C")
        #expect(items[3].value == "Test &to=someone@example.com #1 + 50%")
        state.mode = .dryRun
        state.receiveWork("writing.preview", payload)
        #expect(deliveries.count == 1)
    }

    @Test func persistenceDueOnceAndCancellation() throws {
        let name = "ai.skyfall.tests." + UUID().uuidString
        let db = try #require(UserDefaults(suiteName: name))
        defer { db.removePersistentDomain(forName: name) }
        let state = AppState(store: db)
        state.mode = .background
        let due = Date().addingTimeInterval(900)
        state.receiveWork("schedule.preview", ["format":"reminder","title":"Review launch",
                                              "when":String(due.timeIntervalSince1970)])
        let item = try #require(state.proposedWork.first)
        #expect(WorkSchedule.load(db).isEmpty)
        state.acceptWork(item)
        let restarted = AppState(store: db)
        restarted.scheduledWork = WorkSchedule.load(db)
        #expect(restarted.scheduledWork == [item])
        restarted.checkWork(now:due.addingTimeInterval(1))
        #expect(WorkSchedule.load(db).first?.delivered == true)
        restarted.answer = "Another answer"
        restarted.checkWork(now:due.addingTimeInterval(10))
        #expect(restarted.answer == "Another answer")
        restarted.removeWork(item.id)
        #expect(WorkSchedule.load(db).isEmpty)
    }

    @Test func scheduleIsRestrictedToKnownSites() {
        let future = String(Date().addingTimeInterval(60).timeIntervalSince1970)
        func item(_ label: String, _ format: String) -> WorkSchedule? {
            WorkSchedule(["title":label, "format":format, "when":future])
        }
        #expect(item("open Canva", "task")?.destination?.host == "www.canva.com")
        #expect(item("open Canva", "reminder")?.destination == nil)
        #expect(item("open Canva then post", "task")?.destination == nil)
        #expect(item("open https://example.com", "task")?.destination == nil)
        #expect(item("send mail", "task")?.destination == nil)
        #expect(item("launch", "unknown") == nil)
    }
}

extension WorkflowTests {
    @Test func repeatAndCheckpoint() throws {
        let dbName = "SkyfallReview." + UUID().uuidString
        let db = try #require(UserDefaults(suiteName: dbName))
        defer { db.removePersistentDomain(forName: dbName) }
        let app = AppState(store: db)
        app.workDrafts = [WorkDraft(pinned:true,email:false,text:"project notes"), WorkDraft(email:true,text:"temporary")]
        app.checkpointDrafts()
        let restored = AppState(store: db)
        restored.restoreDrafts()
        #expect(restored.workDrafts.map(\.text) == ["project notes"])
        restored.workDrafts[0].pinned = false
        restored.checkpointDrafts()
        #expect(db.data(forKey:"workDrafts.v1") == nil)
        let now = Date()
        var item = try #require(WorkSchedule(["title":"Read", "format":"reminder","when":String(now.addingTimeInterval(3600).timeIntervalSince1970),"repeat":"weekdays"]))
        let later = now.addingTimeInterval(12*86400)
        item.advance(after:later)
        #expect(item.date > later)
        #expect(![1,7].contains(Calendar.current.component(.weekday,from:item.date)))
        #expect(!item.delivered)
    }
}
