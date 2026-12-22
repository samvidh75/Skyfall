import Foundation
import Testing
@testable import SkyfallClient
@testable import SkyfallCore

/// Public #1182: the command-line client starts Live but never opens the
/// microphone, yet its overlay showed Listening. Offline: brain events are
/// handed to the session directly, no socket, no microphone.
@MainActor @Suite struct HeadlessLiveTests {
    func session(sendsMicrophone: Bool) -> ClientSession {
        var cfg = SessionConfig()
        cfg.sendsMicrophone = sendsMicrophone
        return ClientSession(config: cfg, overlay: OverlayController())
    }

    func liveOn(_ s: ClientSession) {
        s.handle(Envelope(type: EventType.liveState, ts: 0, data: ["on": true, "provider": "fake:x"]))
    }

    func label(_ s: ClientSession, _ l: String) {
        s.handle(Envelope(type: EventType.labelUpdated, ts: 0, data: ["label": .string(l)]))
    }

    @Test func aClientWithoutAMicrophoneNeverShowsListening() {
        let s = session(sendsMicrophone: false)
        liveOn(s)
        #expect(s.live != nil)  // Live is on
        #expect(s.overlay?.model.state == .idle)
        label(s, "Listening")
        #expect(s.overlay?.model.state == .idle)
        label(s, "Working")  // every other label is shown as before
        #expect(s.overlay?.model.state == .working)
    }

    @Test func theAppWithItsMicrophoneStillShowsListening() {
        let s = session(sendsMicrophone: true)
        liveOn(s)
        #expect(s.overlay?.model.state == .listening)
        label(s, "Thinking")
        label(s, "Listening")
        #expect(s.overlay?.model.state == .listening)
    }

    @Test func onlyListeningIsReplaced() {
        #expect(ClientSession.shownLabel("Listening", microphoneOpen: false) == "Idle")
        #expect(ClientSession.shownLabel("Listening", microphoneOpen: true) == "Listening")
        for other in ["Thinking", "Working", "Paused", "Waiting for you", "Idle"] {
            #expect(ClientSession.shownLabel(other, microphoneOpen: false) == other)
            #expect(ClientSession.shownLabel(other, microphoneOpen: true) == other)
        }
        #expect(SessionConfig().sendsMicrophone)  // the app's default
    }

    /// Even if the app says its mic is open, a client that streams none
    /// never shows Listening.
    @Test func noMicrophoneWinsOverTheAppsAnswer() {
        let s = session(sendsMicrophone: false)
        s.microphoneOpen = { true }
        liveOn(s)
        label(s, "Listening")
        #expect(s.overlay?.model.state == .idle)
    }
}

extension HeadlessLiveTests {
    @Test func selectedVoiceReadsLocalLiveButNeverDuplicatesRemoteLive() {
        let s = session(sendsMicrophone: true)
        let engine = FakeSpeech()
        s.speaker = engine
        s.speakLive = true
        s.handle(Envelope(type: EventType.liveState, ts: 0, data: ["on": true, "provider": "local:stream"]))
        s.say("First answer")
        s.say("Second answer")
        s.speakLive = false
        s.say("Muted")
        s.speakLive = true
        liveOn(s)
        s.say("Already spoken")
        #expect(engine.spoken == ["First answer", "Second answer"])
    }
}

private final class ReviewSpeaker: SpeechEngine {
    let name = "test"
    var suppressMic = true
    func speak(_ text: String) {}
    func stop() { suppressMic = false }
}

@Test @MainActor func replyInterruptionLeavesLiveActive() {
    var cfg = SessionConfig()
    cfg.ownerToken = "test"
    let client = ClientSession(config: cfg)
    client.brainVerified = true
    let speaker = ReviewSpeaker()
    client.speaker = speaker
    client.echoCancelledLive = true
    client.handle(Envelope(type: EventType.liveState, ts: 0, data: ["on":true, "provider":"local:stream"]))
    var transitions = [Bool]()
    client.connection.sentTap = { event in
        if event.type == "live.reply", let d = try? event.payload([String: Bool].self), let active = d["active"] {
            transitions.append(active)
        }
    }
    client.sendAudio(Data(count: 960), seq: 1)
    client.sendAudio(Data(count: 960), seq: 2)
    client.handle(Envelope(type: "speech.interrupt", ts: 0, data: [:]))
    client.sendAudio(Data(count: 960), seq: 3)
    #expect(transitions == [true, false])
    #expect(!speaker.suppressMic)
    #expect(client.live?.provider == "local:stream")
}

@Test @MainActor func voiceRequestSpeaksTheAnswerWithoutASecondAnnouncement() {
    var cfg = SessionConfig()
    cfg.ownerToken = "test"
    cfg.mode = .background
    let client = ClientSession(config: cfg)
    client.brainVerified = true
    let speaker = FakeSpeech()
    client.localSettings = { [weak client] action in
        #expect(action == "unmute")
        client?.speaker = speaker
        client?.speakLive = true
        return "Spoken replies enabled"
    }
    client.handle(Envelope(type: EventType.liveState, ts: 0, data: ["on":true, "provider":"local:stream"]))
    client.handle(Envelope(type:"settings.request",ts:0,data:["action":"unmute","followedBy":"answer"]))
    let text = String(repeating: "One longer answer ",count: 10) + ". Second sentence."
    client.handle(Envelope(type:"answer.preview",ts:0,data:["text":.string(text)]))
    #expect(speaker.spoken == [text])
}

@Test @MainActor func explicitReplaySpeaksOnceWhileLiveIsQuiet() {
    var cfg = SessionConfig()
    cfg.ownerToken = "test"
    cfg.mode = .background
    let client = ClientSession(config: cfg)
    client.brainVerified = true
    let speaker = FakeSpeech()
    client.speaker = speaker
    client.speakLive = false
    client.handle(Envelope(type: EventType.liveState, ts: 0, data: ["on":true, "provider":"local:stream"]))
    client.handle(Envelope(type:"answer.preview",ts:0,data:["text":"Report","replay":"once"]))
    client.handle(Envelope(type:"answer.preview",ts:0,data:["text":"Another report"]))
    #expect(speaker.spoken == ["Report"])
    #expect(!client.speakLive)
}

@Test func pageInspectionRejectsArbitraryPrograms() throws {
    #expect(ChromeMediaTab.inspectionJS("submit",field:0) == nil)
    #expect(ChromeMediaTab.inspectionJS("focus",field:-1) == nil)
    #expect(ChromeMediaTab.inspectionJS("focus",field:101) == nil)
    for (action,field) in [("inspect",0),("validate",0),("focus",2)] {
        let code = try #require(ChromeMediaTab.inspectionScript(action,field:field))
        #expect(code.contains("beforeID") && code.contains("beforeURL"))
        #expect(!code.contains(".value") && !code.contains(".click("))
        var e:NSDictionary?
        #expect(NSAppleScript(source:code)?.compileAndReturnError(&e) == true)
    }
}
