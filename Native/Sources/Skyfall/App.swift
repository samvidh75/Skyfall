import SwiftUI
import Speech
import AppKit
import SkyfallApp
import SkyfallClient
import Combine
import AVFoundation
import LiveCore

final class Panel: NSPanel {
    override var canBecomeKey: Bool { true }
}

private extension Notification.Name {
    static let skyfallTyping = Notification.Name("Bossmouse.showTyping")
    static let skyfallSetup = Notification.Name("Bossmouse.showSetup")
}

@MainActor private final class SetupAccess: ObservableObject {
    @Published var running = false
    @Published var missing = [String]()
    func refresh() {
        var names = [String]()
        if AVCaptureDevice.authorizationStatus(for:.audio) != .authorized { names.append("Microphone") }
        if SFSpeechRecognizer.authorizationStatus() != .authorized { names.append("Speech Recognition") }
        if !CGPreflightScreenCaptureAccess() { names.append("Screen Recording") }
        if !AXIsProcessTrusted() { names.append("Accessibility") }
        missing = names
    }
    func request() {
        guard !running else { return }
        running = true
        Task {
            defer { refresh(); running = false }
            if AVCaptureDevice.authorizationStatus(for:.audio) == .notDetermined {
                _ = await AVCaptureDevice.requestAccess(for:.audio)
            }
            if SFSpeechRecognizer.authorizationStatus() == .notDetermined {
                _ = await withCheckedContinuation { (c:CheckedContinuation<SFSpeechRecognizerAuthorizationStatus,Never>) in
                    SFSpeechRecognizer.requestAuthorization { c.resume(returning:$0) }
                }
            }
            refresh()
            // One System Settings destination per click. Never open several panes over one another.
            guard let name = missing.first else { return }
            let panes = ["Microphone":"Microphone","Speech Recognition":"SpeechRecognition","Screen Recording":"ScreenCapture","Accessibility":"Accessibility"]
            if name == "Screen Recording", !UserDefaults.standard.bool(forKey:"skyfall.didRequestScreen") {
                UserDefaults.standard.set(true,forKey:"skyfall.didRequestScreen")
                _ = CGRequestScreenCaptureAccess()
                return
            }
            if name == "Accessibility", !UserDefaults.standard.bool(forKey:"skyfall.didRequestAX") {
                UserDefaults.standard.set(true,forKey:"skyfall.didRequestAX")
                _ = AXIsProcessTrustedWithOptions(["AXTrustedCheckOptionPrompt":true] as CFDictionary)
                return
            }
            if let pane = panes[name], let url = URL(string:"x-apple.systempreferences:com.apple.preference.security?Privacy_" + pane) {
                NSWorkspace.shared.open(url)
            }
        }
    }
}

private enum LiveAccess {
    static var missing: String? {
        var names = [String]()
        if !CGPreflightScreenCaptureAccess() { names.append("Screen Recording") }
        if AVCaptureDevice.authorizationStatus(for:.audio) != .authorized { names.append("Microphone") }
        if !AXIsProcessTrusted() { names.append("Accessibility") }
        return names.isEmpty ? nil : "Unavailable to this copy of Bossmouse — " + names.joined(separator:", ") + ". If already enabled, check the app location in Settings and reopen this copy."
    }
}

@main @MainActor final class Launcher: NSObject, NSApplicationDelegate {
    private let live = Service()
    private let shortcut = Shortcut()
    private let microphone = Microphone()
    private var item: NSStatusItem!
    private var panel: NSPanel!
    private let sessionKey = SessionKey(defaults:.standard)
    private var notice: NSPanel!
    private var preferences: NSPanel!
    private var observers = Set<AnyCancellable>()
    private var dismiss: Task<Void,Never>?
    private var displayed: Interruption = .none
    private var expanded = false
    private var outsideClick: Any?
    private var insideClick: Any?
    static func main() {
        let app = NSApplication.shared
        if !CommandLine.arguments.contains("--self-test"), !CommandLine.arguments.contains("--credential-probe"), let id = Bundle.main.bundleIdentifier,
           NSRunningApplication.runningApplications(withBundleIdentifier:id).contains(where: { $0.processIdentifier != ProcessInfo.processInfo.processIdentifier }) { return }
        PlannerLauncher.playYouTube = { title, excluded in
            guard let video = VideoRequest("Play " + title + " on YouTube") else { return ("invalid", nil) }
            do {
                let url = try await Desktop.videoURL(video, excluding: excluded)
                try Task.checkCancellation()
                try await Desktop.sendToChrome(url)
                guard let id = PlaybackProof.id(url) else { return ("search", nil) }
                let playing = await ChromePlayer.verify(url, action: .resume)
                return playing ? ("playing", id) : ("opened", nil)
            } catch { return ("failed", nil) }
        }
        PlannerLauncher.run()
    }
    func applicationDidFinishLaunching(_ notification: Notification) {
        if let identifier = Bundle.main.bundleIdentifier,
           NSRunningApplication.runningApplications(withBundleIdentifier: identifier).contains(where: {
               $0.processIdentifier != ProcessInfo.processInfo.processIdentifier && !$0.isTerminated
           }) {
            let alert = NSAlert()
            alert.messageText = "Bossmouse is already running"
            alert.informativeText = "Quit the other Bossmouse copies from their menu bars before opening this version. This copy will close without requesting access."
            alert.addButton(withTitle:"Close this copy")
            alert.runModal()
            NSApp.terminate(nil)
            return
        }
        live.correctionKey = sessionKey

        item = NSStatusBar.system.statusItem(withLength:NSStatusItem.squareLength)
        item.button?.image = NSImage(systemSymbolName:"waveform.circle",accessibilityDescription:"Bossmouse")
        let menu = NSMenu()
        for (label, action) in [("Microphone   ⌃⌥K", #selector(toggle)), ("Type a command…", #selector(settings)), ("Setup & Permissions…", #selector(setup)), ("Cancel tasks", #selector(cancel)), ("Use planner next launch and quit", #selector(planner)), ("Quit Bossmouse", #selector(quit))] {
            let entry = menu.addItem(withTitle:label, action:action, keyEquivalent:"")
            entry.target = self
        }
        item.menu = menu
        panel = overlay()
        notice = overlay()
        installTab()
        preferences = Panel(contentRect:.zero,styleMask:[.nonactivatingPanel,.borderless],backing:.buffered,defer:false)
        preferences.title = "Bossmouse"
        preferences.isReleasedWhenClosed = false
        preferences.hidesOnDeactivate = false
        preferences.level = .statusBar
        preferences.collectionBehavior = [.canJoinAllSpaces,.fullScreenAuxiliary,.stationary]
        preferences.isOpaque = false
        preferences.backgroundColor = .clear
        let host = NSHostingView(rootView:Controls(live:live,toggle:{ [weak self] in self?.toggle() },hide:{ [weak self] in self?.preferences.orderOut(nil) },sessionKey:sessionKey))
        host.sizingOptions = []
        preferences.contentView = host
        preferences.contentMinSize = .zero
        NotificationCenter.default.publisher(for:NSWindow.didResignKeyNotification,object:preferences)
            .sink { [weak self] _ in self?.preferences.orderOut(nil) }.store(in:&observers)
        NotificationCenter.default.publisher(for:NSApplication.didChangeScreenParametersNotification)
            .receive(on:DispatchQueue.main).sink { [weak self] _ in self?.position() }.store(in:&observers)
        Publishers.CombineLatest4(live.$approval,live.$paused,live.$issue,live.$status)
            .map { Interruption(approval:$0.0,paused:$0.1,issue:$0.2,status:$0.3) }
            .removeDuplicates().receive(on:DispatchQueue.main)
            .sink { [weak self] event in self?.present(event) }.store(in:&observers)
        position()
        panel.orderFrontRegardless()
        if !shortcut.install({ [weak self] in self?.toggle() }) {
            live.issue = "Control–Option–K is in use. Click the notch for the microphone."
        }
        if UserDefaults.standard.bool(forKey:"localMicResume") {
            microphone.start(live)
        }
        Task {
                await sessionKey.restore { await Task.detached { Credential.restoreWithoutUI() }.value }
                guard !live.sharing, UserDefaults.standard.bool(forKey:"resumeLive") else { return }
                guard let value = sessionKey.value, LiveAccess.missing == nil else {
                    live.issue = "Screen Live paused. Use ⌃⌥K for voice commands."
                    return
                }
                live.start(key:value)
        }
    }
    private func overlay() -> NSPanel {
        let window = NSPanel(contentRect:.zero, styleMask:[.nonactivatingPanel,.borderless],backing:.buffered,defer:false)
        window.level = .statusBar
        window.collectionBehavior = [.canJoinAllSpaces,.fullScreenAuxiliary,.stationary]
        window.hidesOnDeactivate = false
        window.backgroundColor = .clear
        window.isOpaque = false
        window.isReleasedWhenClosed = false
        window.hasShadow = false
        return window
    }
    private func installTab() {
        let host = NSHostingView(rootView:NotchTab(live:live, expanded:expanded,
            expand:{ [weak self] in guard let self else { return }; self.setExpanded(!self.expanded) },
            toggle:{ [weak self] in self?.toggle() },
            settings:{ [weak self] in self?.settings() }))
        host.sizingOptions = []
        panel.contentView = host
    }
    private func setExpanded(_ value:Bool) {
        guard expanded != value else { return }
        expanded = value
        if let outsideClick { NSEvent.removeMonitor(outsideClick); self.outsideClick = nil }
        if let insideClick { NSEvent.removeMonitor(insideClick); self.insideClick = nil }
        if value {
            let clicks:NSEvent.EventTypeMask = [.leftMouseDown,.rightMouseDown,.otherMouseDown]
            outsideClick = NSEvent.addGlobalMonitorForEvents(matching:clicks) { [weak self] _ in
                self?.setExpanded(false)
            }
            insideClick = NSEvent.addLocalMonitorForEvents(matching:clicks) { [weak self] event in
                if event.window !== self?.panel && event.window !== self?.notice {
                    self?.setExpanded(false)
                }
                return event
            }
        }
        installTab()
        if displayed != .none { present(live.interruption) } else { position() }
    }
    private func position() {
        guard let screen = NSScreen.screens.first else { return }
        let frame = screen.frame
        let edge = screen.safeAreaInsets.top > 0 ? frame.maxY - screen.safeAreaInsets.top : screen.visibleFrame.maxY
        let size = NotchTab.size(expanded)
        panel.setFrame(NSRect(x:floor(frame.midX-size.width/2),y:edge-size.height,width:size.width,height:size.height),display:true)
        preferences?.setFrame(NSRect(x:floor(frame.midX-180),y:edge-306,width:360,height:290),display:true)
        if let view = notice.contentView, displayed != .none {
            let size = view.fittingSize
            notice.setFrame(NSRect(x:frame.midX-size.width/2,y:panel.frame.minY-size.height-6,width:size.width,height:size.height),display:true)
        }
    }
    private func present(_ event:Interruption) {
        dismiss?.cancel()
        if event == .none && displayed == .working {
            dismiss = Task { [weak self] in
                do { try await Task.sleep(for:.milliseconds(1500)) } catch { return }
                guard let self, self.live.interruption == .none, self.displayed == .working else { return }
                self.displayed = .none
                self.notice.orderOut(nil)
            }
            return
        }
        displayed = event
        guard event != .none else { notice.orderOut(nil); return }
        if event == .working || event.isProgress {
            notice.contentView = NSHostingView(rootView:
                Label(event.message,systemImage:"ellipsis.circle.fill")
                    .font(.system(size:12,weight:.semibold))
                    .foregroundStyle(Color.mint)
                    .lineLimit(2)
                    .padding(.horizontal,12).padding(.vertical,6)
                    .frame(maxWidth:300)
                    .background(Color(white:0.09),in:Capsule())
                    .fixedSize()
            )
        } else if !expanded {
            notice.contentView = NSHostingView(rootView:BriefNotice(event:event) { [weak self] in
                self?.setExpanded(true)
            })
        } else {
        notice.contentView = NSHostingView(rootView:Attention(event:event,action:{ [weak self] choice in
            guard let self, self.displayed == event, self.live.interruption == event else { return }
            switch event {
            case .approval: self.live.decide(choice); self.setExpanded(false)
            case .paused: if choice { self.live.resume() } else { self.cancel() }; self.setExpanded(false)
            case .issue: self.live.issue = ""; self.setExpanded(false); if choice { self.setup() }
            case .none, .working, .progress: break
            }
        }))
        }
        position()
        notice.orderFrontRegardless()
        if case .progress(let message) = event, message.hasPrefix("Opened ") || message.hasPrefix("Playing ") || message.hasPrefix("Paused video") {
            dismiss = Task { [weak self] in
                do { try await Task.sleep(for:.seconds(4)) } catch { return }
                guard let self, self.displayed == event else { return }
                self.displayed = .none
                self.notice.orderOut(nil)
            }
        }
        if !expanded, case .issue(let message) = event {
            dismiss = Task { [weak self] in
                try? await Task.sleep(for:.seconds(7))
                guard !Task.isCancelled, self?.live.issue == message else { return }
                self?.live.issue = ""
            }
        }
    }
    @objc private func toggle() {
        setExpanded(false)
        preferences.orderOut(nil)
        UserDefaults.standard.set(false,forKey:"resumeLive")
        if live.sharing {
            if live.mode == .localOnly { microphone.stop() } else { live.pauseLive() }
        } else if AVCaptureDevice.authorizationStatus(for:.audio) != .authorized ||
                    SFSpeechRecognizer.authorizationStatus() != .authorized {
            setup()
        } else {
            microphone.start(live)
        }
    }
    @objc private func setup() {
        settings()
        NotificationCenter.default.post(name:.skyfallSetup,object:nil)
    }
    @objc private func settings() {
        setExpanded(false)
        position()
        preferences.makeKeyAndOrderFront(nil)
        NotificationCenter.default.post(name:.skyfallTyping,object:nil)
    }
    @objc private func cancel() { live.issue = ""; live.discardPending() }
    @objc private func planner() {
        UserDefaults.standard.set(false, forKey:"compactOnLaunch")
        NSApp.terminate(nil)
    }
    @objc private func quit() { NSApp.terminate(nil) }
    func applicationWillTerminate(_ notification:Notification) { shortcut.remove(); microphone.stop(quitting:true); sessionKey.clearMemory(); live.stop() }
}

struct NotchTab: View {
    @ObservedObject var live: Service
    let expanded: Bool
    let expand: ()->Void
    let toggle: ()->Void
    let settings: ()->Void

    static func size(_ expanded:Bool) -> CGSize {
        expanded ? CGSize(width:104,height:32) : CGSize(width:44,height:12)
    }
    var body: some View {
        let size = Self.size(expanded)
        let activity = live.online ? Color.mint : (live.sharing ? Color.orange : Color.white.opacity(0.78))
        Group {
            if expanded {
                HStack(spacing:4) {
                    Button(action:toggle) {
                        Image(systemName:live.sharing ? "stop.fill":"mic.fill")
                            .frame(width:28,height:28).contentShape(Rectangle())
                    }.accessibilityLabel(live.sharing ? "Stop microphone":"Start microphone")
                    Button(action:expand) {
                        Image(systemName:"chevron.up").font(.system(size:10,weight:.bold))
                            .foregroundStyle(activity).frame(width:22,height:28).contentShape(Rectangle())
                    }.accessibilityLabel("Collapse Bossmouse")
                    Button(action:settings) {
                        Image(systemName:"keyboard").frame(width:28,height:28).contentShape(Rectangle())
                    }.accessibilityLabel("Bossmouse settings and typing")
                }.font(.system(size:12,weight:.semibold))
            } else {
                Button(action:expand) {
                    Group {
                        if live.sharing {
                            Image(systemName:"waveform").font(.system(size:10,weight:.bold))
                                .symbolEffect(.variableColor,isActive:live.online)
                        } else {
                            Capsule().fill(activity).frame(width:15,height:2.5)
                        }
                    }.foregroundStyle(activity).frame(width:size.width,height:size.height)
                        .contentShape(Rectangle())
                }.accessibilityLabel(live.sharing ? "Bossmouse active. Show controls":"Bossmouse paused. Show controls")
            }
        }
        .buttonStyle(.plain).foregroundStyle(.white)
        .frame(width:size.width,height:size.height)
        .background(.black,in:UnevenRoundedRectangle(bottomLeadingRadius:expanded ? 15:9,bottomTrailingRadius:expanded ? 15:9))
    }
}

struct BriefNotice: View {
    let event: Interruption
    let expand: ()->Void
    private var label: String {
        switch event {
        case .approval: return "Approval needed"
        case .paused(let reason): return reason
        case .issue(let text):
            if text.contains("Gemini key") { return "Unlock Gemini key" }
            if text.hasPrefix("Unavailable to this copy") { return "Check this Bossmouse copy" }
            if text.hasPrefix("Microphone") { return "Microphone unavailable" }
            if text.hasPrefix("Connection") { return "Connection interrupted" }
            if text.hasPrefix("Upload") { return "Upload interrupted" }
            return text
        case .none, .working, .progress: return ""
        }
    }
    var body: some View {
        Button(action:expand) {
            HStack(spacing:6) {
                Circle().fill(Color.orange).frame(width:6,height:6)
                Text(label).lineLimit(2).multilineTextAlignment(.leading)
                Image(systemName:"chevron.right").font(.system(size:9,weight:.semibold))
            }.font(.system(size:12,weight:.medium)).foregroundStyle(.black)
                .padding(.horizontal,10).padding(.vertical,5).frame(maxWidth:290,minHeight:27)
                .background(.white,in:Capsule()).overlay(Capsule().stroke(.black.opacity(0.15)))
        }.buttonStyle(.plain).fixedSize()
    }
}

struct Attention: View {
    let event: Interruption
    let action: (Bool)->Void
    var body: some View {
        VStack(alignment:.leading,spacing:10) {
            ViewThatFits(in:.vertical) {
                Text(event.message).fixedSize(horizontal:false,vertical:true)
                ScrollView { Text(event.message).fixedSize(horizontal:false,vertical:true) }.frame(height:170)
            }.frame(maxHeight:180,alignment:.topLeading)
            HStack {
                Spacer()
                Button(event.dismissTitle) { action(false) }
                Button(event.actionTitle) { action(true) }
            }
        }.font(.system(size:13,weight:.medium)).foregroundStyle(.black)
        .padding(14).frame(width:330).fixedSize(horizontal:false,vertical:true)
        .background(.white,in:RoundedRectangle(cornerRadius:16))
        .overlay(RoundedRectangle(cornerRadius:16).stroke(.black.opacity(0.15)))
        .environment(\.colorScheme,.light)
    }
}

struct Controls: View {
    @ObservedObject var live: Service
    let toggle: ()->Void
    let hide: ()->Void
    @ObservedObject var sessionKey: SessionKey
    @State private var key = ""
    @State private var draft = ""
    @State private var options = false
    @StateObject private var access = SetupAccess()
    @FocusState private var typing: Bool
    @State private var version: UUID?
    var body: some View {
        VStack(alignment:.leading,spacing:12) {
            HStack(spacing:10) {
                Button(action:toggle) {
                    Image(systemName:live.sharing ? "stop.fill":"mic.fill")
                        .foregroundStyle(.black).frame(width:30,height:30)
                        .background(live.sharing ? Color.mint : Color.white,in:Circle())
                }.accessibilityLabel(live.sharing ? "Stop microphone":"Start microphone")
                Text(live.sharing ? (live.online ? "Listening" : "Connecting…") : "Bossmouse").font(.headline)
                Text("⌃⌥K").font(.caption).foregroundStyle(.secondary)
                Spacer()
                Button { options.toggle(); if options { access.refresh() } } label: { Image(systemName:"slider.horizontal.3") }.accessibilityLabel("Options")
                Button { if live.sharing { toggle() } else { hide() } } label: {
                    Image(systemName:"xmark.circle.fill").font(.title3)
                }.accessibilityLabel("Close and stop")
            }.buttonStyle(.plain)
            if options {
                ScrollView {
                    VStack(alignment:.leading,spacing:10) {
                        HStack {
                            Text("Setup & Permissions").font(.headline)
                            Spacer()
                            Button { access.refresh() } label: { Image(systemName:"arrow.clockwise") }.accessibilityLabel("Refresh access")
                        }
                        if access.missing.isEmpty {
                            Label("Mac permissions ready",systemImage:"checkmark.circle.fill").foregroundStyle(Color.mint)
                        } else {
                            Text("Still needed · " + access.missing.joined(separator:", ")).font(.caption).fixedSize(horizontal:false,vertical:true)
                            Text("Voice uses the mic and speech recognition. Screen Live also uses Screen Recording and Accessibility.").font(.caption).foregroundStyle(.secondary).fixedSize(horizontal:false,vertical:true)
                            Button(access.running ? "Checking…" : "Continue setup") { access.request() }.disabled(access.running)
                        }
                        Divider()
                        if live.sharing {
                            Text(live.mode == .localOnly ? "On-device speech · unlocked Gemini can correct video titles" : "Gemini Live")
                            if live.mode == .live { Toggle("Spoken replies",isOn:$live.spoken) }
                            Text(live.inputStatus).font(.caption)
                        } else {
                            Text("Optional · Gemini Live").font(.headline)
                            Text("Shares mic and screen with Gemini and resumes on reopening until stopped.").font(.caption)
                            if sessionKey.state == .ready {
                                Button("Share screen and start") {
                                    if let missing = LiveAccess.missing { live.issue = missing; hide(); return }
                                    if let value = sessionKey.value {
                                        hide(); live.start(key:value)
                                    }
                                }

                            } else if sessionKey.state == .waiting { ProgressView().controlSize(.small) }
                            else {
                                Button("Unlock saved Gemini key") { prepareKey(nil) }
                                Text("Only enter a Gemini API key. Bossmouse never needs your Mac password.").font(.caption)
                                SecureField("Gemini API key",text:$key)
                                Button("Save to Keychain") { prepareKey(key.trimmingCharacters(in:.whitespacesAndNewlines)) }.disabled(key.isEmpty)
                                if sessionKey.state == .unavailable { Text("Key locked. Local voice still works.").font(.caption) }
                            }
                        }
                        if sessionKey.remembers || sessionKey.state == .ready {
                            Button("Lock saved key") {
                                UserDefaults.standard.set(false,forKey:"resumeLive")
                                sessionKey.lock()
                                live.lockCloud()
                            }
                        }
                        Button("Quit Bossmouse") { NSApp.terminate(nil) }
                    }.frame(maxWidth:.infinity,alignment:.leading)
                }
            } else {
                HStack {
                    TextField("Ask Bossmouse…",text:$draft).textFieldStyle(.plain).focused($typing)
                        .onSubmit { sendDraft() }
                        .onChange(of:draft) { old,_ in if old.isEmpty { version = live.plan.revision } }
                    Button(action:sendDraft) { Image(systemName:"arrow.up.circle.fill").font(.title2) }
                        .buttonStyle(.plain).accessibilityLabel("Send instruction")
                }.padding(11).background(.white.opacity(0.09),in:Capsule())
                Text(live.sharing ? (live.reply.isEmpty ? live.inputStatus : live.reply) : "Open apps   ·   Search the web   ·   Play YouTube")
                    .font(.caption).foregroundStyle(.secondary).lineLimit(2)
            }
        }.padding(16).frame(width:360,height:options ? 248:148,alignment:.top)
        .background(Color(white:0.075),in:RoundedRectangle(cornerRadius:21))
        .overlay(RoundedRectangle(cornerRadius:21).stroke(.white.opacity(0.14)))
        .foregroundStyle(.white).tint(.mint).environment(\.colorScheme,.dark)
        .frame(width:360,height:290,alignment:.top)
        .onReceive(NotificationCenter.default.publisher(for:.skyfallTyping)) { _ in
            options = false; typing = true
        }
        .onReceive(NotificationCenter.default.publisher(for:.skyfallSetup)) { _ in
            access.refresh(); typing = false; options = true
        }
        .onExitCommand { hide() }
        .onReceive(NotificationCenter.default.publisher(for:NSWindow.didBecomeKeyNotification)) { event in
            if (event.object as? NSWindow)?.title == "Bossmouse" { typing = !options; if options { access.refresh() } }
        }
    }
    func sendDraft() {
        guard !draft.trimmingCharacters(in:.whitespacesAndNewlines).isEmpty else { return }
        if !live.sharing && !live.online { live.startLocal(listening:false) }
        if live.submit(draft,at:version ?? live.plan.revision) {
            draft = ""; version = nil
            if !live.asking { hide() }
        } else { version = live.plan.revision }
    }
    func prepareKey(_ input:String?) {
        key = ""

        Task { @MainActor in
            await sessionKey.prepare(remember:true) {
                if let input {
                    guard !input.isEmpty, !input.contains(where: { $0.isWhitespace }) else { return nil }
                    return await Task.detached(priority:.userInitiated) {
                        Credential.save(input) ? input : nil
                    }.value
                }
                return await Task.detached(priority:.userInitiated) {
                    Credential.unlockFromSetup()
                }.value
            }
            if sessionKey.state == .ready {
                live.status = "Ready to connect"
            }
        }
    }
}
