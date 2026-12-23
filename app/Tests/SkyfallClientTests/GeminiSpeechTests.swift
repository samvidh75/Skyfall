import SkyfallCore
import AppKit
import Foundation
import Testing
@testable import SkyfallClient

@Test func geminiVoiceUsesItsOwnKeyAndOnlyReplyText() throws {
    let settings = SpeechSettings(enabled:true, engine:.gemini)
    let engine = Speech.make(settings, openAIKey:{ Issue.record("wrong service"); return nil },geminiKey:{"fixture"})
    #expect(engine?.name == "gemini")
    #expect(Speech.make(settings, openAIKey:{"unrelated"}) == nil)
    for backup in [true,false] {
        let request = try GeminiSpeech.request("Hello",voice:"Sulafat",key:"fixture",legacy:backup)
        #expect(request.url?.host == "generativelanguage.googleapis.com")
        #expect(request.value(forHTTPHeaderField:"x-goog-api-key") == "fixture")
        let text = String(decoding:try #require(request.httpBody),as:UTF8.self)
        #expect(text.contains("Sulafat") && text.contains("Hello") && !text.contains("fixture"))
    }
}
@Test func geminiDecodesRawPCMAndWave() throws {
    let bytes = Data([1,2,3,4])
    let part = ["inlineData":["data":bytes.base64EncodedString()]]
    let response = try JSONSerialization.data(withJSONObject:["candidates":[["content":["parts":[part]]]]])
    let wave = try GeminiSpeech.audio(response)
    #expect(wave.suffix(4) == bytes)
    let step:[String:Any] = ["type":"model_output","content":[["type":"audio","data":wave.base64EncodedString()]]]
    let body = try JSONSerialization.data(withJSONObject:["steps":[step]])
    #expect(try GeminiSpeech.audio(body) == wave)
    #expect(throws: Error.self) { try GeminiSpeech.audio(Data("{}".utf8)) }
}

@Test @MainActor func chromeTabOnlyUsesValidatedDestinations() throws {
    let home = "https://www.youtube.com/"
    let video = home + "watch?v=abcdefghijk"
    #expect(ChromeMediaTab.script(home + "other", previous:nil) == nil)
    #expect(ChromeMediaTab.script(video + "\"\nquit", previous:nil) == nil)
    let source = try #require(ChromeMediaTab.script(video, previous: ("12345", home)))
    #expect(source.contains("12345"))
    #expect(source.contains("originalTab"))
    let unsafe = try #require(ChromeMediaTab.script(video, previous: ("injected", home)))
    #expect(!unsafe.contains("injected"))
    if NSWorkspace.shared.urlForApplication(withBundleIdentifier:"com.google.Chrome") != nil {
        var err: NSDictionary?
        let script = try #require(NSAppleScript(source: source))
        let ok = script.compileAndReturnError(&err)
        #expect(ok, "\(String(describing: err))")
    }
}

@Test func tracksOnlyKnownPublicDestinations() throws {
    for text in ["https://github.com/", "https://www.netflix.com/browse"] {
        #expect(ChromeMediaTab.trackable(try #require(URL(string:text))))
    }
    for text in ["https://github.com/private", "https://www.netflix.com/?token=private", "https://github.com.evil.com/", "https://mail.google.com/"] {
        #expect(!ChromeMediaTab.trackable(try #require(URL(string:text))))
    }
}

@Test @MainActor func explicitChromeReusesAndSelects() throws {
    let script = try #require(ChromeMediaTab.script("https://github.com/",previous:nil,show:true))
    #expect(script.contains("return \"existing\""))
    #expect(script.contains("activate"))
    var err: NSDictionary?
    let code = try #require(NSAppleScript(source:script))
    let ok = code.compileAndReturnError(&err)
    #expect(ok, "\(String(describing: err))")
}

@Test func speechUsesAvailableGeminiModelAndRespectsDenials() throws {
    let request = try GeminiSpeech.request("15 plus 27 is 42", voice:"Sulafat",key:"test",legacy:true)
    #expect(request.url?.path.contains("gemini-3.1-flash-tts-preview") == true)
    #expect(GeminiSpeech.retryable(429) && GeminiSpeech.retryable(503))
    #expect(!GeminiSpeech.retryable(403) && !GeminiSpeech.retryable(401))
}

@Test func liveSpeechDefersGeminiPlaybackDuringInput() {
    let voice = GeminiSpeech(key: "unused", voice: nil, rate: 0.5)
    voice.observeLiveAudio(Data(count: 960))
    #expect(!voice.waitingForPause)
    voice.observeLiveAudio(Data(repeating: 8, count: 960))
    #expect(voice.waitingForPause)
    #expect(!voice.suppressMic)
}

@Test @MainActor func namedCloseRejectsUnverifiedRequestsAndUnmatchedApps() {
    var config = SessionConfig()
    config.ownerToken = "fixture"
    let overlay = OverlayController()
    overlay.model.visible = false
    let client = ClientSession(config: config, overlay: overlay)
    var reports = [String]()
    client.events.say = { reports.append($0) }
    let request = Envelope(type: "apps.close", ts: 0, data: ["names":"SkyfallNonexistentFixture123", "action":"quit"])
    client.handle(request)
    #expect(reports.isEmpty)
    client.brainVerified = true
    client.handle(request)
    #expect(reports.first?.contains("No unique running app") == true)
    #expect(overlay.model.confirm == nil)
    #expect(AppClose(names:["Finder"],action:"quit").targets.isEmpty)
    #expect(AppClose(names:["Finder"],action:"forceQuit").targets.isEmpty)
    #expect(!QuitPreference.allows(action:"forceQuit", names:1, complete:true))  // always asks
}

@Test @MainActor func namedTabBindsToChromeIdentity() {
    for id in [nil, "1234"] as [String?] {
        let source = ChromeCloseTarget.script(host:"netflix.com", approved:id)!
        var error: NSDictionary?
        #expect(NSAppleScript(source:source)!.compileAndReturnError(&error))
    }
    #expect(ChromeCloseTarget.script(host:"netflix.com.evil") == nil)
    #expect(ChromeCloseTarget.script(host:"netflix.com",approved:"changed") == nil)
}

@Test func bothOfThemMeansTheTabsOfThatSite() {
    let one = NamedChromeTab(id:"1",title:"Netflix",url:"https://www.netflix.com/browse")
    let two = NamedChromeTab(id:"2",title:"Home",url:"https://www.netflix.com/")
    let search = NamedChromeTab(id:"3",title:"netflix - Google Search",url:"https://www.google.com/search?q=netflix")
    #expect(NamedChromeTab.all("netflix",in:[one,search,two]) == [one,two])
    #expect(NamedChromeTab.all("netflix",in:[search]) == [search])
    #expect(NamedChromeTab.all("github",in:[one,search,two]).isEmpty)
}

@Test func streamDecodesPCMAndSkipsMetadata() throws {
    #expect(try GeminiSpeech.streamPCM("data: {}") == nil)
    let line = #"data: {"candidates":[{"content":{"parts":[{"inlineData":{"data":"AQIDBA=="}}]}}]}"#
    #expect(try GeminiSpeech.streamPCM(line) == Data([1,2,3,4]))
}

@Test @MainActor func namedWebsiteChecksSelectedTabAndHonorsBackground() {
    for show in [true,false] {
        let source = ChromeMediaTab.script("https://github.com/", previous:nil, show:show)!
        var error: NSDictionary?
        #expect(NSAppleScript(source:source)!.compileAndReturnError(&error))
        #expect(source.contains("id of active tab of front window") == show)
        #expect(source.contains("set index of w to 1") == show)
    }
}

@Test func tabSelectionUsesValidatedPositionsAndVerifiesIdentity() throws {
    for value in ["next","previous","last","1","99"] {
        let source = try #require(ChromeMediaTab.selectionScript(value))
        #expect(source.contains("id of active tab of front window"))
        #expect(source.contains("mode of w"))
        #expect(!source.contains("make new tab"))
        var error: NSDictionary?
        let script = try #require(NSAppleScript(source: source))
        #expect(script.compileAndReturnError(&error))
    }
    for value in ["0","-1","100","1\nactivate","01","next tab",""] {
        #expect(ChromeMediaTab.selectionScript(value) == nil)
    }
}

@Test func chromeFeedbackChecksOnlyKnownHomes() throws {
    for address in ["https://github.com/","https://www.netflix.com/"] {
        let source = try #require(ChromeMediaTab.statusScript(address))
        var error: NSDictionary?
        let script = try #require(NSAppleScript(source:source))
        #expect(script.compileAndReturnError(&error))
        #expect(source.contains("initialID"))
        #expect(source.contains("loading of t"))
        #expect(!source.contains("return pageTitle"))
    }
    #expect(ChromeMediaTab.statusScript("https://github.com/?private=1") == nil)
    #expect(ChromeMediaTab.statusScript("https://github.com.example.com/") == nil)
}

@Test @MainActor func namedBackgroundTabResolution() {
    let search = NamedChromeTab(id:"87", title:"Anthropic stock price - Google Search",url:"https://www.google.com/search?q=anthropic")
    let other = NamedChromeTab(id:"41", title:"Home - Canva",url:"https://www.canva.com/")
    let duplicate = NamedChromeTab(id:"92", title:"Anthropic research",url:"https://www.anthropic.com/")
    #expect([other,search].filter { $0.matches("anthropic") } == [search])
    #expect([other,search,duplicate].filter { $0.matches("Anthropic") }.count == 2)
    #expect(!search.matches("anthropic.com"))
    #expect(duplicate.matches("anthropic.com"))
    #expect(!search.matches("anthro"))
    #expect(!search.matches("stock prices"))
    #expect(!NamedChromeTab(id:"87",title:search.title,url:"chrome://settings").matches("Anthropic"))
    #expect(![search].contains(NamedChromeTab(id:"87",title:search.title,url:"https://example.org/")))
    for script in [NamedChromeTab.inventory,NamedChromeTab.removal] {
        var error: NSDictionary?
        #expect(NSAppleScript(source:script)!.compileAndReturnError(&error))
    }
}

@Test func requestedTabMustMatchTheVisibleWindow() {
    func matches(_ window: String, _ doc: String?) -> Bool {
        NamedChromeTab.visibleMatch(title:"Home - Canva",url:"https://www.canva.com/",window:window,document:doc)
    }
    #expect(!matches("Adobe Photoshop - Google Chrome", "https://photoshop.adobe.com/"))
    #expect(!matches("Home - Canva", "https://photoshop.adobe.com/"))
    #expect(matches("Home - Canva - Google Chrome – Work", "https://www.canva.com/"))
}

@Test func visibleProductMustNotMatchSearchResult() {
    let ps = NamedChromeTab(id:"12",title:"Adobe Photoshop",url:"https://photoshop.adobe.com/")
    #expect(ps.matchesVisibleName("Adobe Photoshop"))
    #expect(ps.matchesVisibleName("photo shop"))
    #expect(ps.matchesVisibleName("that door photoshop"))
    #expect(!ps.matchesVisibleName("not that door photoshop"))
    for url in ["http://photoshop.adobe.com/", "https://photoshop.adobe.com.invalid/", "https://google.com/"] {
        #expect(!NamedChromeTab(id:"14",title:"that door photoshop",url:url).matchesVisibleName("that door photoshop"))
    }
    #expect(!ps.matchesVisibleName("it"))
    #expect(!ps.matchesVisibleName("Canva"))
    #expect(!NamedChromeTab(id:"13",title:"Adobe Photoshop",url:"https://www.google.com/search?q=photoshop").matchesVisibleName("Adobe Photoshop"))
}

@Test func selectedTabEligibility() {
    for url in ["https://example.org", "http://example.org/path", "chrome://newtab/"] {
        #expect(NamedChromeTab(id:"15",title:"Example",url:url).canCloseCurrent)
    }
    for url in ["file:///private/file", "chrome://settings/", "https://name@example.org/", ""] {
        #expect(!NamedChromeTab(id:"15",title:"Example",url:url).canCloseCurrent)
    }
}

@Test func rememberedQuitScope() throws {
    let suite = "SkyfallQuitTest." + UUID().uuidString
    let defaults = try #require(UserDefaults(suiteName:suite))
    defer { defaults.removePersistentDomain(forName:suite) }
    func allows(_ action: String, _ count: Int = 1, _ complete: Bool = true) -> Bool {
        QuitPreference.allows(action:action, names:count, complete:complete, store:UserDefaults(suiteName:suite)!)
    }
    #expect(!allows("frontApp"))
    defaults.set(true,forKey:QuitPreference.key)
    for action in ["frontApp","quit","visibleClose"] {
        #expect(allows(action))
        #expect(!allows(action,2))
        #expect(!allows(action,1,false))
    }
    for action in ["window","frontWindow","frontItem","tab","force","unknown"] {
        #expect(!allows(action))
    }
    defaults.set(false,forKey:QuitPreference.key)
    #expect(!allows("quit"))
}

@Test func recoverActiveTabFromFocusedWindow() {
    let game = NamedChromeTab(id:"123", title:"Kour.io | FPS io Game", url:"https://kour.io/")
    let other = NamedChromeTab(id:"124", title:"Home", url:"https://example.org/")
    let copy = NamedChromeTab(id:"125", title:game.title, url:game.url)
    let window = game.title + " - Google Chrome"
    #expect(NamedChromeTab.recover([game], window:game.title + " 🔊", document:nil) == game)
    #expect(NamedChromeTab.recover([game], window:game.title + " extra 🔊", document:nil) == nil)
    #expect(NamedChromeTab.recover([game], window:window, document:"https://kour.io") == game)
    #expect(NamedChromeTab.recover([other,game], window:window, document:nil) == game)
    #expect(NamedChromeTab.recover([game,copy], window:window, document:game.url) == nil)
    #expect(NamedChromeTab.recover([game], window:"Other", document:nil) == nil)
    #expect(NamedChromeTab.recover([game], window:window, document:other.url) == nil)
    #expect(NamedChromeTab.recover([], window:window, document:nil) == nil)
}

@Test @MainActor func currentTabScriptCompiles() {
    var error: NSDictionary?
    #expect(NSAppleScript(source:NamedChromeTab.selectionSource)?.compileAndReturnError(&error) == true)
    #expect(error == nil)
}

@Test func closingChoicesSurviveRelaunch() throws {
    let suite = "SkyfallSetupTest." + UUID().uuidString
    let d = try #require(UserDefaults(suiteName:suite))
    defer { d.removePersistentDomain(forName:suite) }
    #expect(!QuitPreference.canSkipSetup(true,store:d))
    for key in [QuitPreference.reviewed,QuitPreference.windows,QuitPreference.groups] { d.set(true,forKey:key) }
    let fresh = try #require(UserDefaults(suiteName:suite))
    #expect(QuitPreference.canSkipSetup(true,store:fresh))
    #expect(!QuitPreference.canSkipSetup(false,store:fresh))
    #expect(QuitPreference.allows(action:"quit",names:2,complete:true,store:fresh))
    #expect(QuitPreference.allows(action:"frontWindow",names:1,complete:true,store:fresh))
    #expect(!QuitPreference.allows(action:"quit",names:1,complete:true,store:fresh))
    #expect(!QuitPreference.allows(action:"quit",names:6,complete:true,store:fresh))
    #expect(!QuitPreference.allows(action:"quit",names:2,complete:false,store:fresh))
}

@Suite struct ChromeMenuCloseTests {
    @Test func onlyCloseTabIsPressedNeverCloseWindow() {
        #expect(ChromeMenuClose.isCloseTab(key: "W", modifiers: 0))
        #expect(!ChromeMenuClose.isCloseTab(key: "W", modifiers: 1))
        #expect(!ChromeMenuClose.isCloseTab(key: "Q", modifiers: 0))
        #expect(!ChromeMenuClose.isCloseTab(key: nil, modifiers: nil))
    }

    @Test func privateWindowsAreLeftAlone() {
        #expect(ChromeMenuClose.isPrivate("New Tab - Google Chrome (Incognito)"))
        #expect(!ChromeMenuClose.isPrivate("What is Incognito mode? - Google Chrome"))
    }
}

@Test func aRetiredPreviewVoiceIsNotAskedAgain() {
    #expect(GeminiSpeech.gone(404) && GeminiSpeech.gone(410))
    for code in [200, 401, 429, 500, 503] { #expect(!GeminiSpeech.gone(code)) }
}
