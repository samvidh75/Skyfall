import AppKit
import Carbon
import Combine
import SkyfallClient
import SkyfallCore
import SwiftUI

// Bossmouse: menu-bar app. The Drop lives on screen; this shell is the quiet
// utility around it (popover, onboarding, settings, history).
//
//   Bossmouse.app                      normal launch
//   SkyfallApp --shot popover|onboarding|settings|history [--theme light|dark] [--frame-file PATH]
//                                     render one window with sample data for screenshots
//                                     (no brain connection, no microphone, no prompts)
//   Bossmouse --self-test DIR          onboarding to the Demo model and a dry run with the
//                                     app's own brain, settings isolated (see SelfTest.swift)
//   SkyfallApp --render-onboarding DIR
//                                     every onboarding screen to PNG (ImageRenderer, light
//                                     and dark); needs no visible screen

final class NotchPanel: NSPanel {
    override var canBecomeKey: Bool { true }
    override func cancelOperation(_ sender: Any?) { close() }

    static func origin(_ size: CGSize, in frame: CGRect) -> CGPoint {
        CGPoint(x: (frame.midX - size.width / 2).rounded(), y: frame.maxY - size.height)
    }
}

final class AppDelegate: NSObject, NSApplicationDelegate {
    let state = AppState.shared
    var statusItem: NSStatusItem?
    var windows: [String: NSWindow] = [:]
    var notch: NSPanel?
    func placeNotch() {
        let point = NSEvent.mouseLocation
        guard let screen = NSScreen.screens.first(where: { $0.frame.contains(point) }) ?? NSScreen.main,
              let panel = notch else { return }
        panel.setFrameTopLeftPoint(NSPoint(x: screen.frame.midX - panel.frame.width/2, y: screen.visibleFrame.maxY))
    }
    func applicationDidChangeScreenParameters(_ notification: Notification) { commandPanel?.close(); placeNotch() }
    private var workTimer: Timer?
    private var releaseCheck: Timer?
    @MainActor private lazy var results = ResultBanner()
    @MainActor private lazy var codeWindows = CodeWindows()
    private var holding = false
    private func beginHold() {
        guard !holding else { return }
        guard state.onboarded else { show("onboarding"); return }
        if state.live {
            // Live owns the capture stream. Interrupt playback without opening a second tap.
            state.session?.stopSpeaking()
            return
        }
        commandPanel?.close()
        holding = true
        state.startListening()
        guard state.listening else { holding = false; return }
        updateMicrophone()
        let shortcut = state.companion.talk
        // Carbon delivers the release. Also stop if a modifier is released
        // first, or if the key-up event is lost during a workspace change.
        let check = Timer(timeInterval: 0.03, repeats: true) { [weak self] _ in
            guard let self else { return }
            let flags = NSEvent.modifierFlags
            let held = shortcut.modifiers.allSatisfy { modifier in
                switch modifier {
                case .control: return flags.contains(.control)
                case .option: return flags.contains(.option)
                case .shift: return flags.contains(.shift)
                case .cmd: return flags.contains(.command)
                }
            }
            if !held || !CGEventSource.keyState(.combinedSessionState, key: shortcut.keyCode) {
                self.endHold()
            }
        }
        releaseCheck = check
        RunLoop.main.add(check, forMode: .common)
    }
    @objc private func endHold() {
        holding = false
        notch?.orderOut(nil)
        releaseCheck?.invalidate()
        releaseCheck = nil
        state.stopListening()
    }
    private func updateMicrophone() {
        guard TalkIndicator.visible(holding: holding, listening: state.listening,
                                    live: state.live, expanded: commandPanel?.isVisible == true) else {
            if notch?.isVisible == true { notch?.orderOut(nil) }
            return
        }
        if notch == nil { notch = MainActor.assumeIsolated { TalkIndicator.panel() } }
        if notch?.isVisible != true {
            placeNotch()
            notch?.orderFrontRegardless()
        }
    }
    var hotkey: Hotkey?
    var stopHotkey: Hotkey?
    var openHotkey: Hotkey?
    /// Expanded notch. The compact strip stays hidden until this window closes.
    var commandPanel: NSPanel?
    private var indicatorObserver: AnyCancellable?
    /// Built-in updates (design: src/skyfall/update.py): nothing is asked until the user clicks
    /// "Check for Updates…" or turns on the daily check.
    var updates: UpdateController?
    let updateItem = NSMenuItem(title: "Check for Updates…", action: nil, keyEquivalent: "")

    /// An accessory app shows no menu bar, but AppKit still finds the editing shortcuts
    /// (Cmd+V, Cmd+C, Cmd+A, Cmd+Z) through the main menu's key equivalents. Without one,
    /// nothing sends them to the focused field, so a key could not be pasted.
    func installMenu() {
        let main = NSMenu()
        let appItem = NSMenuItem()
        let appMenu = NSMenu()
        updateItem.target = updates
        updateItem.action = #selector(UpdateController.menuAction)

        appMenu.addItem(withTitle: "Open Bossmouse", action: #selector(openCommandBox), keyEquivalent: "k").target = self
        appMenu.addItem(withTitle: "Settings…", action: #selector(openSettingsWindow), keyEquivalent: ",").target = self
        appMenu.addItem(.separator())
        appMenu.addItem(withTitle: "Quit Bossmouse", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        appItem.submenu = appMenu
        main.addItem(appItem)
        let editItem = NSMenuItem()
        let edit = NSMenu(title: "Edit")
        edit.addItem(withTitle: "Undo", action: Selector(("undo:")), keyEquivalent: "z")
        edit.addItem(withTitle: "Redo", action: Selector(("redo:")), keyEquivalent: "Z")
        edit.addItem(.separator())
        edit.addItem(withTitle: "Cut", action: #selector(NSText.cut(_:)), keyEquivalent: "x")
        edit.addItem(withTitle: "Copy", action: #selector(NSText.copy(_:)), keyEquivalent: "c")
        edit.addItem(withTitle: "Paste", action: #selector(NSText.paste(_:)), keyEquivalent: "v")
        edit.addItem(withTitle: "Select All", action: #selector(NSText.selectAll(_:)), keyEquivalent: "a")
        editItem.submenu = edit
        main.addItem(editItem)
        NSApp.mainMenu = main
    }

    func applicationDidFinishLaunching(_ n: Notification) {
        StaleGrants.clearOnce()  // before anything asks what is allowed
        // Apps a crashed or killed run asked for their accessibility tree go back first.
        try? FileManager.default.createDirectory(at: UpdateController.profile, withIntermediateDirectories: true)
        SecureFieldMask.manualStateFile = UpdateController.profile.appendingPathComponent("manual-accessibility.json")
        SecureFieldMask.restoreAfterCrash()
        installMenu()
        state.resultBanner = { [weak self] text in
            guard let self else { return }
            if self.state.draft.isEmpty { self.commandPanel?.close() }
            self.results.show(text)
        }
        state.offerLive = { [weak self] text in
            guard let self else { return }
            if self.state.draft.isEmpty { self.commandPanel?.close() }
            self.results.ask(text, button: "Turn on Live") { [weak self] in
                guard let self else { return }
                let reply = self.state.localSettings("live")
                if !self.state.live { self.results.show(reply) }
            }
        }
        state.presentCode = { [weak self] draft in
            guard let self else { return }
            if self.state.draft.isEmpty { self.commandPanel?.close() }
            self.codeWindows.show(draft) { [weak self] kept in
                self?.state.workDrafts.insert(kept, at: 0)
                self?.state.checkpointDrafts()
            }
        }
        state.openGmail = { [weak self] draft in
            guard let self else { return }
            self.commandPanel?.close()
            self.results.show("Opening Gmail…")
            draft.composeGmail { [weak self] in
                self?.state.workDrafts.insert(draft, at: 0)
                self?.results.show("Chrome unavailable · Draft kept in Bossmouse")
            }
        }
        let item = NSStatusBar.system.statusItem(withLength: NSStatusItem.squareLength)
        item.button?.image = StatusIcon.image(running: false)
        item.button?.target = self
        item.button?.action = #selector(togglePopover)
        item.button?.sendAction(on: [.leftMouseUp, .rightMouseUp])
        item.button?.setAccessibilityLabel("Bossmouse")
        statusItem = item


        state.browserOpened = { [weak self] in self?.commandPanel?.close() }
        state.presentHistory = { [weak self] in self?.show("history") }
        state.overlay.model.visible = state.showBuddy
        state.overlay.model.followPointer = state.followCursor
        state.overlay.show()
        indicatorObserver = state.$status.combineLatest(state.$live, state.$captureMode, state.$privateApp)
            .combineLatest(state.$label, state.$listening)
            .sink { [weak self] _ in
                // Published emits before the properties are set.
                DispatchQueue.main.async { self?.refreshIndicator() }
            }
        state.showDisclosure = { [weak self] in
            guard let self, self.windows["onboarding"]?.isVisible != true else { return }
            self.show("disclosure")
        }

        state.runOnboarding = { [weak self] in self?.rerunOnboarding() }
        state.shortcutsChanged = { [weak self] in self?.registerShortcuts() }
        registerShortcuts()
        for name in [NSWorkspace.willSleepNotification, NSWorkspace.sessionDidResignActiveNotification] {
            NSWorkspace.shared.notificationCenter.addObserver(self, selector: #selector(releaseForSleep(_:)), name: name, object: nil)
        }
        state.scheduledWork = WorkSchedule.load(state.defaults)
        state.restoreDrafts()
        workTimer = Timer.scheduledTimer(withTimeInterval: 5, repeats: true) { [weak self] _ in
            DispatchQueue.main.async { self?.state.checkWork() }
        }
        state.recordStatus()  // what `skyfall-client doctor` reports for this app, not for a terminal
        // Look for a signed-in Codex CLI up front, so a user on the Demo model
        // or without a key is offered the ChatGPT plan without opening Settings.
        // A provider the user never chose is the first model that works here
        // (ModelChoice.firstWorking); the slow checks finish before connecting.
        if !state.onboarded {
            state.pickFirstModel {}
            show("onboarding")
        } else {
            state.pickFirstModel { [weak self] in
                guard let self else { return }
                if self.state.modelOffer != nil, self.state.chatgptSignIn == .unchecked { self.state.checkChatGPTPlan() }
                self.state.connect()
            }
        }
    }

    /// Settings > General > Run onboarding again: a fresh flow from the welcome.
    /// The consent already given stays; the disclosure page asks again only for a new company.
    func rerunOnboarding() {
        windows["settings"]?.close()
        windows["onboarding"]?.close()
        windows["onboarding"] = nil
        show("onboarding")
    }

    /// Opening Bossmouse again (Dock, Finder, Spotlight) opens the command box,
    /// so it is reachable even when the menu-bar icon hides behind the notch.
    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool {
        if !state.onboarded { show("onboarding") } else { openCommandBox() }
        return false
    }

    /// The command box: the popover under the menu-bar icon when the icon is
    /// on screen and clear of the notch, else a floating window (CommandBox).
    @objc func openCommandBox() {
        showCommandBox()
    }

    // All entry points use one presentation anchored to the notch.
    func showCommandBox() {
        showCommandPanel()
    }

    func commandView(on screen: NSScreen) -> PopoverView {
        PopoverView(state: state, openSettings: { [weak self] in self?.show("settings") },
                    openHistory: { [weak self] in self?.show("history") },
                    collapse: { [weak self] in self?.commandPanel?.close() },
                    maximumHeight: CommandBox.maxHeight(visibleFrame: screen.visibleFrame))
    }

    func systemHolds(_ s: Shortcut) -> Bool {
        SystemShortcuts.holds(s, symbolicHotKeys: AppState.symbolicHotKeys, keyboardSources: AppState.keyboardSources)
    }

    private var panelWatch: [NSObjectProtocol] = []

    /// Present controls without taking typing from the active document.
    /// A deliberate click in the command field can still make the panel key.
    func showCommandPanel(on screen: NSScreen? = nil) {
        if let p = commandPanel, p.isVisible, screen == nil || p.screen == screen {
            p.orderFrontRegardless()
            return
        }
        commandPanel?.close()
        let screens = NSScreen.screens
        let pointer = CommandBox.visibleFrame(at: NSEvent.mouseLocation, screens: screens.map { ($0.frame, $0.visibleFrame) })
        guard let screen = screen ?? screens.first(where: { $0.visibleFrame == pointer }) ?? NSScreen.main else { return }
        let host = NSHostingController(rootView: commandView(on: screen))
        host.sizingOptions = [.preferredContentSize]
        host.view.setFrameSize(host.preferredContentSize)  // placed from its real size, as the popover
        let p = NotchPanel(contentViewController: host)
        p.styleMask = [.borderless, .nonactivatingPanel]
        p.becomesKeyOnlyIfNeeded = true
        p.isOpaque = false
        p.backgroundColor = .clear
        p.hasShadow = true
        p.appearance = NSAppearance(named: .darkAqua)
        p.setContentSize(host.preferredContentSize)
        p.title = "Bossmouse"
        p.titleVisibility = .hidden
        p.titlebarAppearsTransparent = true
        p.level = .statusBar
        p.hidesOnDeactivate = false
        p.isReleasedWhenClosed = false
        p.collectionBehavior = [.moveToActiveSpace, .fullScreenAuxiliary]
        p.setAccessibilityLabel("Bossmouse command box")
        p.setFrameOrigin(NotchPanel.origin(p.frame.size, in: screen.visibleFrame))
        stopPanelWatch()
        let center = NotificationCenter.default
        panelWatch = [
            center.addObserver(forName: NSWindow.didResizeNotification, object: p, queue: .main) { [weak p] _ in
                MainActor.assumeIsolated {
                    guard let p else { return }
                    let inside = CGRect(origin: NotchPanel.origin(p.frame.size, in: (p.screen ?? screen).visibleFrame), size: p.frame.size)
                    if inside != p.frame { p.setFrame(inside, display: true) }
                }
            },
            center.addObserver(forName: NSWindow.didResignKeyNotification, object: p, queue: .main) { [weak p] _ in
                DispatchQueue.main.async { if let p, p.isVisible, !p.isKeyWindow { p.close() } }
            },
            center.addObserver(forName: NSWindow.willCloseNotification, object: p, queue: .main) { [weak self] note in
                MainActor.assumeIsolated {
                    // Only this window's close: a replaced window's close must not drop the new one's watch.
                    guard let self, (note.object as? NSWindow) === self.commandPanel else { return }
                    self.stopPanelWatch()
                    self.commandPanel = nil
                    self.updateMicrophone()
                }
            },
        ]
        commandPanel = p
        notch?.orderOut(nil)
        p.orderFrontRegardless()
    }

    func stopPanelWatch() {
        panelWatch.forEach(NotificationCenter.default.removeObserver)
        panelWatch = []
    }

    /// Talk (hold), open the command box, and the optional extra stop
    /// shortcut, from Settings. Esc twice is separate (the input tap) and always on.
    func registerShortcuts() {
        endHold()
        hotkey = nil
        stopHotkey = nil
        openHotkey = nil
        var taken: [String] = []
        let talk = state.companion.talk
        refreshIndicator()  // the tooltip names the chosen talk shortcut
        let h = Hotkey(id: 1, keyCode: UInt32(talk.keyCode), modifiers: talk.carbonModifiers,
                       down: { [weak self] in self?.beginHold() },
                       up: { [weak self] in self?.endHold() })
        if h.registered { hotkey = h } else { taken.append(talk.display) }
        if let stop = state.companion.stop {
            let s = Hotkey(id: 2, keyCode: UInt32(stop.keyCode), modifiers: stop.carbonModifiers,
                           down: { [weak self] in self?.state.stop() }, up: {})
            if s.registered { stopHotkey = s } else { taken.append(stop.display) }
        }
        // The open shortcut: refused when it is the talk or stop shortcut, or
        // one macOS holds itself; said so in Settings and onboarding.
        let c = state.companion
        var openProblem = CommandBox.openShortcutProblem(open: c.open, talk: c.talk, stop: c.stop,
                                                         systemHeld: c.open.map(systemHolds) ?? false)
        if let open = c.open, openProblem == nil {
            let o = Hotkey(id: 3, keyCode: UInt32(open.keyCode), modifiers: open.carbonModifiers,
                           down: { [weak self] in self?.openCommandBox() }, up: {})
            if o.registered {
                openHotkey = o
            } else {
                openProblem = CommandBox.openShortcutProblem(open: open, talk: c.talk, stop: c.stop,
                                                             systemHeld: false, registered: false)
            }
        }
        state.openShortcutNote = openProblem
        let held = systemHolds(talk)
        state.shortcutNote = !taken.isEmpty
            ? "\(taken.joined(separator: " and ")) is already used by another app. Pick another shortcut."
            : (held ? SystemShortcuts.note(talk) : nil)
    }

    @objc func releaseForSleep(_ n: Notification) { endHold(); KeychainStore.clearSession() }
    func applicationWillTerminate(_ n: Notification) {
        KeychainStore.clearSession()
        endHold()
        state.session?.close()
        state.cancelChatGPTSignIn?()  // a `codex login` still waiting stops with the app
        state.brain.stop()  // only stops a brain this app started
        SecureFieldMask.restoreManualAccessibility()  // Electron apps and browsers go back as they were
    }

    /// "Screen → OpenAI" next to the icon while frames stream, with the full
    /// sentence as tooltip and accessibility label; the bare icon otherwise.
    func refreshIndicator() {
        updateMicrophone()
        guard let item = statusItem, let b = item.button else { return }
        let activity = state.menuBarActivity
        item.length = NSStatusItem.squareLength
        b.imagePosition = .imageOnly
        b.title = ""
        if state.live {
            b.image = StatusIcon.liveDot()
        } else {
            b.image = StatusIcon.image(running: activity.isActive)
        }
        let mode = state.live ? "Live microphone on" : state.listening ? "Listening" : activity.displayLabel.word
        let detail = state.status == .connected ? state.sendingText : "Disconnected"
        b.toolTip = "Bossmouse · \(mode). \(detail). Click for controls. Hold \(state.companion.talk.display) to talk."
        b.setAccessibilityLabel("Bossmouse, \(mode). \(detail)")
    }

    @objc func togglePopover() {
        guard let b = statusItem?.button else { return }
        if let e = NSApp.currentEvent, e.type == .rightMouseUp || e.modifierFlags.contains(.control) {
            statusMenu().popUp(positioning: nil, at: NSPoint(x: 0, y: b.bounds.height + 4), in: b)
            return
        }
        if let p = commandPanel, p.isVisible {
            p.close()
        } else {
            showCommandBox()
        }
    }

    @objc private func stopFromMenu() { state.stop() }

    /// Right-click (or Control-click) on the menu-bar icon.
    func statusMenu() -> NSMenu {
        let m = NSMenu()
        m.autoenablesItems = false
        let stop = NSMenuItem(title: state.live ? "Stop Live and cancel tasks" : "Cancel tasks",
                              action: #selector(stopFromMenu), keyEquivalent: "")
        stop.target = self
        m.addItem(stop)
        m.addItem(.separator())
        if let u = updates {
            let check = NSMenuItem(title: u.menuTitle, action: #selector(UpdateController.menuAction), keyEquivalent: "")
            check.target = u
            check.isEnabled = u.menuEnabled
            m.addItem(check)
            if let old = u.installer.rollbackVersion {
                let back = NSMenuItem(title: "Go back to Bossmouse \(old)…", action: #selector(UpdateController.rollbackAction),
                                      keyEquivalent: "")
                back.target = u
                m.addItem(back)
            }
            m.addItem(.separator())
        }
        let settings = NSMenuItem(title: "Settings…", action: #selector(openSettingsWindow), keyEquivalent: ",")
        settings.target = self
        m.addItem(settings)
        m.addItem(withTitle: "Quit Bossmouse", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        return m
    }

    @objc func openSettingsWindow() { show("settings") }

    /// The app menu's update item follows the update phase (title, progress, enabled).
    func refreshUpdateItem() {
        guard let u = updates else { return }
        updateItem.title = u.menuTitle
        updateItem.isEnabled = u.menuEnabled
    }

    func show(_ name: String) {
        commandPanel?.close()
        if let w = windows[name] {
            w.makeKeyAndOrderFront(nil)
            NSApp.activate(ignoringOtherApps: true)
            return
        }
        let w = AppWindows.make(name, state: state) { [weak self] in
            self?.windows[name]?.close()
            if name != "disclosure" { self?.state.connect() }  // accepting connects by itself
        }
        w.isReleasedWhenClosed = false
        w.center()
        windows[name] = w
        w.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
    }
}

enum AppWindows {
    static func make(_ name: String, state: AppState, onboardingDone: @escaping () -> Void = {}) -> NSWindow {
        let view: AnyView
        var style: NSWindow.StyleMask = [.titled, .closable, .miniaturizable]
        var title = "Bossmouse"
        switch name {
        case "onboarding":
            // A first run picks up where it left off (a relaunch for Screen
            // Recording); Run onboarding again starts from the agent page.
            let flow = state.onboarded ? OnboardingFlow()
                : OnboardingFlow.resume(saved: state.onboardingResumeStep,
                                        .init(consentCovered: state.disclosureAccepted,
                                              permissionsGranted: QuitPreference.canSkipSetup(PermissionsModel.allGranted)))
            view = AnyView(OnboardingView(state: state, flow: flow, finish: onboardingDone))
            style.insert(.fullSizeContentView)
        case "settings":
            view = AnyView(SettingsView(state: state))
            title = "Settings"
            style.insert(.fullSizeContentView)
        case "history":
            view = AnyView(HistoryView(state: state))
            title = "History"
            style.insert(.fullSizeContentView)
        case "disclosure":
            view = AnyView(DisclosureView(state: state, done: onboardingDone))
            title = "What Bossmouse sends"
        default:
            view = AnyView(PopoverView(state: state).background(.regularMaterial))
        }
        let host = NSHostingController(rootView: view)
        let w = NSWindow(contentViewController: host)
        w.styleMask = style
        w.title = title
        if name == "onboarding" {
            w.titlebarAppearsTransparent = true
            w.titleVisibility = .hidden
        }
        if name == "settings" || name == "history" {
            // Quiet chrome like the mock: no visible title, content runs under the bar.
            w.titleVisibility = .hidden
            w.titlebarAppearsTransparent = true
        }
        return w
    }
}

/// Menu-bar icon: template outline, with an orange dot during tasks or microphone capture.
enum StatusIcon {
    static func liveDot() -> NSImage {
        NSImage(size: NSSize(width: 18, height: 18), flipped: false) { _ in
            NSColor(srgbRed: 0.06, green: 0.91, blue: 0.64, alpha: 1).setFill()
            NSBezierPath(ovalIn: NSRect(x: 4, y: 4, width: 10, height: 10)).fill()
            return true
        }
    }

    static func image(running: Bool) -> NSImage {
        let size = NSSize(width: 18, height: 18)
        let img = NSImage(size: size, flipped: true) { _ in
            let k: CGFloat = 14 / 28
            let p = NSBezierPath()
            func pt(_ x: CGFloat, _ y: CGFloat) -> NSPoint { NSPoint(x: 2 + x * k, y: 2 + y * k) }
            p.move(to: pt(3, 3))
            p.line(to: pt(18.43, 7.34))
            p.appendArc(withCenter: pt(16, 16), radius: 9 * k, startAngle: atan2(7.34 - 16, 18.43 - 16) * 180 / .pi,
                        endAngle: atan2(18.43 - 16, 7.34 - 16) * 180 / .pi, clockwise: false)
            p.close()
            p.lineWidth = 1.4
            NSColor.black.setStroke()
            p.stroke()
            if running {
                NSColor(srgbRed: 1, green: 0.384, blue: 0.2, alpha: 1).setFill()
                NSBezierPath(ovalIn: NSRect(x: 13, y: 13, width: 4, height: 4)).fill()
            }
            return true
        }
        img.isTemplate = !running
        return img
    }
}

/// Global hotkey with press and release (push to talk), via Carbon.
final class Hotkey {
    var ref: EventHotKeyRef?
    var handler: EventHandlerRef?
    let id: UInt32
    let down: () -> Void
    let up: () -> Void
    /// False when another app already registered the same shortcut.
    private(set) var registered = false

    init(id: UInt32, keyCode: UInt32, modifiers: UInt32, down: @escaping () -> Void, up: @escaping () -> Void) {
        self.id = id
        self.down = down
        self.up = up
        var types = [EventTypeSpec(eventClass: OSType(kEventClassKeyboard), eventKind: UInt32(kEventHotKeyPressed)),
                     EventTypeSpec(eventClass: OSType(kEventClassKeyboard), eventKind: UInt32(kEventHotKeyReleased))]
        let me = Unmanaged.passUnretained(self).toOpaque()
        InstallEventHandler(GetApplicationEventTarget(), { _, event, data in
            guard let data, let event else { return OSStatus(eventNotHandledErr) }
            let hk = Unmanaged<Hotkey>.fromOpaque(data).takeUnretainedValue()
            var hid = EventHotKeyID()
            GetEventParameter(event, EventParamName(kEventParamDirectObject), EventParamType(typeEventHotKeyID), nil,
                              MemoryLayout<EventHotKeyID>.size, nil, &hid)
            // Each shortcut has its own handler: pass the others' events on.
            guard hid.id == hk.id else { return OSStatus(eventNotHandledErr) }
            if GetEventKind(event) == UInt32(kEventHotKeyPressed) { hk.down() } else { hk.up() }
            return noErr
        }, 2, &types, me, &handler)
        let status = RegisterEventHotKey(keyCode, modifiers, EventHotKeyID(signature: OSType(0x4646_4C4C), id: id),
                                         GetApplicationEventTarget(), 0, &ref)
        registered = status == noErr
    }

    deinit {
        if let ref { UnregisterEventHotKey(ref) }
        if let handler { RemoveEventHandler(handler) }
    }
}

// MARK: - Entry

public enum PlannerLauncher {
    public static var playYouTube: ((String, Set<String>) async -> (String, String?))?
@MainActor public static func run() {
let argv = CommandLine.arguments
let app = NSApplication.shared
if let i = argv.firstIndex(of: "--credential-probe") {
    guard argv.count == i + 3, KeychainStore.usesLocalGemini else { exit(2) }
    let account = "GEMINI_API_KEY"
    switch argv[i + 2] {
    case "seed":
        guard !KeychainStore.has(account: account),
              KeychainStore.save("dummy-first", account: account) else { exit(3) }
    case "check":
        guard KeychainStore.cached(account: account) == "dummy-first",
              KeychainStore.save("dummy-replaced", account: account),
              KeychainStore.read(account: account) == "dummy-replaced",
              KeychainStore.delete(account: account), !KeychainStore.has(account: account) else { exit(4) }
        _ = rmdir(FileManager.default.temporaryDirectory.appendingPathComponent("skyfall-probe-" + argv[i + 1]).path)
    default: exit(5)
    }
    print("credential-probe-" + argv[i + 2] + "-ok")
    exit(0)
} else if let i = argv.firstIndex(of: "--render-onboarding"), i + 1 < argv.count {
    exit(MainActor.assumeIsolated { OnboardingRender.run(to: argv[i + 1]) } ? 0 : 1)
} else if let i = argv.firstIndex(of: "--shot"), i + 1 < argv.count {
    Shots.run(name: argv[i + 1], argv: argv)
} else if let i = argv.firstIndex(of: "--self-test"), i + 1 < argv.count {
    SelfTest.run(outDir: argv[i + 1])
} else {
    let delegate = AppDelegate()
    app.delegate = delegate
    app.setActivationPolicy(.accessory)
    withExtendedLifetime(delegate) { app.run() }
}

}
}
