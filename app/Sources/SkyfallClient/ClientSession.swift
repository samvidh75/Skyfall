import AppKit
import Foundation
import os
import SkyfallCore

public struct SessionConfig {
    public var brainURL = URL(string: Skyfall.defaultBrainURL)!
    /// Background (acting, pointer untouched) by default; Dry-run on request.
    public var mode: InputMode = .background
    public var driveConsent = false
    /// Background may move the real pointer and bring apps forward. Never the default.
    public var usesRealMouse = false
    /// The owner token of the brain the app started (BrainProcess), proved
    /// (never sent) in session.create so that brain honors the user's Drive
    /// consent, confirmations and Live provider, and required back from it
    /// before anything else leaves the app. nil for any other brain: there
    /// the brain's own settings decide and this client can only be stricter.
    public var ownerToken: String?
    public var targetApp: String?
    /// `screen` (default): stream the whole display. `app`: Private mode.
    public var captureMode: CaptureMode = .defaultMode
    /// Ask before sending, deleting, paying or entering credentials. Off: ask
    /// only before quitting an app or closing a window or tab.
    public var confirmations = true
    /// How long the confirmation pill waits before answering no. The brain's
    /// countdown is a backstop (it keeps the request open longer); Settings
    /// picks this shorter one. 10 matches the old hard cap.
    public var confirmCountdown: Double = 10
    public var capture = CaptureOptions()
    /// Private mode with a target app: frames, element tables, AX answers and
    /// the reported frontmost app stay limited to that app.
    public var isPrivate: Bool { captureMode.guardsFrames(targetApp: targetApp) }
    /// Whole-screen Background mode: while a task runs, list the controls of
    /// the app in use for the planner (Settings > Privacy). Off for
    /// skyfall-client unless asked.
    public var readsFrontElements = false
    public var listsFrontElements: Bool {
        FrontElements.applies(enabled: readsFrontElements && captureEnabled, mode: mode, capture: captureMode, targetApp: targetApp)
    }
    public var captureEnabled = true
    /// Without an overlay (skyfall-client), confirmations are answered by this policy.
    public var autoConfirm: Bool? = nil
    public var staleMs: Double = 1500
    /// The companion flies to each pointer or element action. It flies
    /// alongside the action: the action never waits for it to land.
    public var flyToTargets = true
    /// Stop a running command when the user touches the mouse or keyboard.
    /// nil = by mode: on for drive and dry-run, off for background (the user
    /// keeps working while Bossmouse acts inside another app; Esc twice still
    /// stops everything).
    public var interruptOnUserInput: Bool? = nil
    /// Guide never acts, so the user's own clicks (following the pointer)
    /// never stop it.
    public var interruptsOnInput: Bool { interruptOnUserInput ?? (mode != .background && mode != .guide) }
    /// How much pointer motion counts as a takeover (Settings > Safety).
    /// Applies in Drive and Dry-run; Background keeps Standard.
    public var pointerTolerance: PointerTolerance = .standard
    public var takeoverTolerance: PointerTolerance { pointerTolerance.effective(for: mode) }
    /// Live mode: play the agent's voice (brain -> client PCM). Off for skyfall-client.
    public var speakLive = false
    /// This client streams the microphone (the app). The command-line client
    /// streams none, so its overlay never shows Listening: Live sees the
    /// screen there but hears nothing (public #1182).
    public var sendsMicrophone = true
    /// Spoken `say` lines (Settings > Voice). nil = silent (skyfall-client default).
    public var speech: SpeechSettings?
    /// The OpenAI key for the optional cloud voice, read only when it is picked.
    public var geminiSpeechKey: () -> String? = { nil }
    public var speechKey: () -> String? = { nil }
    /// Push to talk's last speech path (OnDeviceSpeech.swift): nil = none
    /// (skyfall-client). The app passes Apple's on-device recognizer.
    public var onDeviceSpeech: OnDeviceRecognizer?
    /// The language Apple's on-device speech listens for.
    public var speechLocale: Locale = .current
    /// Install the listen-only takeover tap. Drive always installs it; only
    /// the app's `--self-test` (a dry run) turns it off, so the test never
    /// asks for Input Monitoring.
    public var inputTap = true
    /// With capture off: send a plain gray frame twice a second instead of
    /// the screen. Only the app's `--self-test` uses it, with the scripted
    /// Demo model (which never looks at the frame), so the test proves the
    /// brain and the session without recording anything.
    public var blankFrames = false
    /// The model sees its own drawings in the frames (Settings > Drawings,
    /// on by default). Full-screen capture only: Private mode frames never
    /// hold the drawing layer.
    public var drawingsVisible = true
    public init() {}
}

/// Where Guide showed something, in global points (for logs and tests).
public struct GuideMark: Equatable, Sendable {
    public var kind: String  // point | clear | a draw shape (box, circle, arrow, step, answer...)
    public var point: CGPoint?
    public var rect: CGRect?
    public var label: String?
    public init(kind: String, point: CGPoint? = nil, rect: CGRect? = nil, label: String? = nil) {
        self.kind = kind
        self.point = point
        self.rect = rect
        self.label = label
    }
}

/// What the UI (or skyfall-client) hears about. All callbacks run on the main queue.
public struct SessionEvents {
    public var log: (String) -> Void = { _ in }
    public var connected: (SessionCreated) -> Void = { _ in }
    public var disconnected: (String) -> Void = { _ in }
    public var label: (LabelUpdated) -> Void = { _ in }
    public var task: (TaskUpdated) -> Void = { _ in }
    public var clock: (ClockReport) -> Void = { _ in }
    public var say: (String) -> Void = { _ in }
    public var error: (ErrorEvent) -> Void = { _ in }
    public var commandDone: (WireCommand, ExecOutcome) -> Void = { _, _ in }
    public var safety: (SafetyEvent, Bool) -> Void = { _, _ in }  // (event, finished)
    public var frame: (CapturedFrame) -> Void = { _ in }
    public var liveState: (LiveState) -> Void = { _ in }
    public var liveQueue: (LiveQueueState) -> Void = { _ in }
    public var liveTranscript: (LiveTranscript) -> Void = { _ in }
    public var liveActivity: (LiveActivity) -> Void = { _ in }
    public var liveVision: (LiveVision) -> Void = { _ in }
    public var axQuery: (AXQuery, Int, Double) -> Void = { _, _, _ in }  // (query, elements, ms)
    /// A point or ink line was shown on the overlay.
    public var guide: (GuideMark) -> Void = { _ in }
    public init() {}
}

/// The client half of PROTOCOL.md: streams frames up, runs commands down,
/// acknowledges every line, NACKs on user input, releases held input on stop.
public final class ClientSession {
    public let config: SessionConfig
    /// Pill timeout, copied from `config` so Settings can change it on the
    /// session that is already open.
    public var confirmCountdown: Double
    /// Live voice playback, copied from `config` so turning spoken replies off
    /// in Settings silences the session that is already open.
    public var speakLive: Bool { didSet { if oldValue, !speakLive { voice.flush() } } }
    public var events = SessionEvents()
    public var modelKeyLocked = false
    public var workPreview: ((String, [String:String]) -> Void)?
    public var searchHistory: ((String) -> Void)?
    public var localSettings: ((String) -> String)?
    private var verifiedVideos = [String]()
    public var playYouTube: ((String, Set<String>) async -> (String, String?))?
    private var videoJob: Task<Void,Never>?
    private var videoID: String?
    public let clock = SessionClock()
    public let executor: Executor
    public let connection: BrainConnection
    public let overlay: OverlayController?
    public private(set) var sessionID: String?
    public private(set) var busy = false
    private var pendingClose: (id: String, request: AppClose, receipt: String?)?
    public private(set) var stopped = false
    private var planning = false
    private var takeoverPending = false
    var acceptsTakeover: Bool {
        config.interruptsOnInput && !takeoverPending && !stopped &&
            (planning || busy || !executor.held.isEmpty)
    }
    var capturer: ScreenCapturer?
    var tap: UserInputTap?
    var history: FrameHistory
    var frames: [UInt32: Mapping] = [:]
    var latest: Mapping?
    /// Runs dry-run commands. Internal so tests can read what it recorded.
    let simulation = Executor(mode: .dryRun)
    /// Changes on every stop. A command checks it on the executor queue right
    /// before it runs, and `halt` changes it before it waits on that queue,
    /// so a command still queued when the user stops never posts input.
    private var generation: UUID {
        get { generationLock.withLock { _generation } }
        set { generationLock.withLock { _generation = newValue } }
    }
    private var _generation = UUID()
    private let generationLock = NSLock()

    func backend(for command: WireCommand) -> Executor? {
        guard !stopped else { return nil }
        if command.mode == InputMode.dryRun.rawValue { return simulation }
        guard command.mode == config.mode.rawValue,
              config.mode != .drive || config.driveConsent else { return nil }
        return executor
    }

    var queue: [WireCommand] = []
    var inFlight: WireCommand?
    /// Input this session started and has not finished: a command queued or
    /// running, or a key or mouse button still held. Stop clears all of it.
    public var inputUnfinished: Bool { inFlight != nil || !queue.isEmpty || !executor.held.isEmpty }
    let work = DispatchQueue(label: "skyfall.exec")
    let axWork = DispatchQueue(label: "skyfall.ax")
    /// Names of controls the user presses are looked up here, never on the queues that act.
    private let watchWork = DispatchQueue(label: "skyfall.watch", qos: .utility)
    private var watching = 0
    /// Memory and Learning are on: what the user does themselves teaches Bossmouse.
    private var learnsFromUser = false
    public private(set) var live: LiveState?
    /// Whether the app's microphone is capturing right now (push to talk
    /// held, or Live on). The app owns the microphone, so it answers; nil
    /// counts Live alone. Read on the main thread, where brain events land.
    public var microphoneOpen: (() -> Bool)?
    lazy var voice = VoicePlayer()
    var lastState: ClientState?
    var lastFocus: (role: String, title: String, context: String)?
    var lastFocusAfter: String?  // the last command run when `lastFocus` was read
    var lastRanCmd: String?  // cmd_id of the last command this client finished
    var seenCmds = SeenCommands()  // each cmd_id runs once per session
    var readingFocus = false
    var stateTimer: Timer?
    /// The brain answered session.created and, for the brain the app
    /// started, proved it holds the owner token. Until then nothing leaves
    /// this client but session.create, and nothing the brain sends runs.
    var brainVerified = false
    /// The owner proof the brain must send back (nil: no owner token, any brain).
    var expectedBrainProof: String?
    /// Events, frames, audio and state may go to the brain, and its events
    /// run. With an owner token only once the brain proved it; a brain the
    /// user chose (no token) as before, though capture still waits for
    /// session.created.
    var mayTalk: Bool { brainVerified || config.ownerToken == nil }

    /// Speaks `say` lines; nil = silent. Replaceable (tests use a fake).
    public var speaker: SpeechEngine?
    private var replaySpeaker: SpeechEngine?
    private var replySettings: SpeechSettings?

    /// For a drawing at a point: the window under it (the drawing follows it)
    /// and the password fields of the app to check (frames only). Tests
    /// replace it so they never read the real screen.
    public var drawLookup: (_ at: CGPoint, _ pid: pid_t?, _ window: Bool) -> (window: (id: UInt32, origin: CGPoint, pid: pid_t)?, fields: [CGRect]) = { p, pid, window in
        let win = window ? DrawOverlayController.window(at: p) : nil
        let owner = pid ?? win?.pid
        return (win, owner.map { SecureFields.rects(pid: $0) } ?? [])
    }

    public init(config: SessionConfig, overlay: OverlayController? = nil) {
        self.config = config
        confirmCountdown = config.confirmCountdown
        speakLive = config.speakLive
        self.overlay = overlay
        executor = Executor(mode: config.mode, targetApp: config.targetApp, clock: clock)
        executor.isLocked = { ScreenLock.isOn }
        executor.refusesPasswords = !config.confirmations
        executor.realClicks = config.driveConsent && !config.confirmations && config.usesRealMouse
        executor.restrictClicksToTarget = config.captureMode.restrictsClicks(targetApp: config.targetApp)
        simulation.targetApp = config.targetApp  // element commands check the target even in dry-run
        executor.actsOnFrontElements = config.listsFrontElements
        simulation.actsOnFrontElements = config.listsFrontElements
        connection = BrainConnection(url: config.brainURL)
        history = FrameHistory(staleMs: config.staleMs)
        let browser: () -> URL? = { [weak self] in
            guard let self, let target = self.config.targetApp else { return nil }
            let bound = self.capturer?.bound
            guard !self.config.isPrivate || bound != nil,
                  let bundle = AXSearch.app(target: target, bound: bound)?.bundleURL?.standardizedFileURL else { return nil }
            // Only an app registered for both web schemes, never an arbitrary URL handler.
            for scheme in ["https", "http"] {
                guard let sample = URL(string: "\(scheme)://example.com"),
                      NSWorkspace.shared.urlsForApplications(toOpen: sample).contains(where: { $0.standardizedFileURL == bundle })
                else { return nil }
            }
            return bundle
        }
        executor.targetBrowser = browser
        // Private Drive types only while the app capture is bound to is in front.
        executor.boundTarget = { [weak self] in
            guard let self, self.config.isPrivate else { return nil }
            return self.capturer?.bound
        }
        simulation.targetBrowser = browser
        if let s = config.speech { setSpeech(s, key: config.speechKey) }
    }

    /// Swap the voice (Settings > Voice changed): stops the old one first.
    public func setSpeech(_ settings: SpeechSettings?, key: () -> String?) {
        stopSpeaking()
        replySettings = settings
        speaker = settings.flatMap { Speech.make($0, openAIKey: key, geminiKey: config.geminiSpeechKey) }
        if let cloud = speaker as? OpenAISpeech {
            cloud.onError = { [weak self] m in DispatchQueue.main.async { self?.events.log(m) } }
        }
    }

    /// Silence now (talk shortcut, Esc). Queued lines are dropped too.
    public func stopSpeaking() {
        speaker?.stop()
        replaySpeaker?.stop()
        replaySpeaker = nil
    }

    private func replayOnce(_ text: String) {
        stopSpeaking()
        if speaker == nil, var settings = replySettings {
            settings.enabled = true
            replaySpeaker = Speech.make(settings, openAIKey: config.speechKey, geminiKey: config.geminiSpeechKey)
        }
        guard let output = speaker ?? replaySpeaker else {
            events.say("Voice unavailable. Check your selected voice in Settings.")
            return
        }
        output.speak(text)
    }

    /// One Esc: stop talking and wipe the drawings (the brain hears it).
    /// Esc twice still stops everything.
    func escapePressed() {
        stopSpeaking()
        overlay?.model.clearInk()
        overlay?.drawing.store.clear(byUser: true)
    }

    /// What this client tells the brain it can do.
    var capabilities: [String] {
        var c = Skyfall.capabilities + ["native.result", "visible.close", SystemControl.capability, UserActions.capability, MenuPath.capability]
        if config.listsFrontElements { c.append(FrontElements.capability) }
        if overlay != nil {
            c.append("draw")
            if config.drawingsVisible && config.captureMode == .screen && !config.isPrivate { c.append("draw.visible") }
        }
        return c
    }

    // MARK: - Lifecycle

    public func start() {
        if config.targetApp == nil, !config.isPrivate { TextReader.shared.prepare() }
        KeyboardLayout.shared.warmUp()
        connection.onOpen = { [weak self] in self?.opened() }
        connection.onEvent = { [weak self] in self?.handle($0) }
        connection.onMedia = { [weak self] m in
            guard let self, self.mayTalk, m.kind == .voice, self.speakLive, !self.stopped else { return }
            self.voice.play(m.payload)
        }
        connection.onClose = { [weak self] why in
            self?.events.disconnected(why)
            self?.close()
        }
        // Connect only after the takeover tap is installed in drive mode.
        if config.inputTap || config.mode == .drive {
            let t = UserInputTap(clock: clock)
            t.tolerance = config.takeoverTolerance
            t.agentBusy = { [weak self] in self?.acceptsTakeover ?? false }
            t.onDecision = { [weak self] d, _ in
                DispatchQueue.main.async { self?.userInput(d) }
            }
            t.onEscape = { [weak self] in
                DispatchQueue.main.async { self?.escapePressed() }
            }
            t.onPress = { [weak self] point in DispatchQueue.main.async { self?.userDid { UserActions.pressed(at: point) } } }
            t.onShortcut = { [weak self] keys in DispatchQueue.main.async { self?.userDid { UserActions.used(keys) } } }
            if !t.start() {
                if config.mode == .drive {
                    events.disconnected("Drive requires Input Monitoring")
                    return
                }
                events.log("input tap unavailable; user takeover detection is off")
            }
            tap = t
        } else {
            events.log("input tap off for this session")
        }
        connection.connect()
        overlay?.model.onStop = { [weak self] in self?.userStop() }
        overlay?.model.onLog = { [weak self] line in self?.events.log(line) }
        overlay?.model.onConfirm = { [weak self] id, ok in
            if let self, let pending = self.pendingClose, id == pending.id {
                self.pendingClose = nil
                guard self.brainVerified, !self.stopped else { return }
                guard ok else {
                    self.nativeResult(pending.receipt, false)
                    self.events.say("Close request cancelled or expired. I left it open.")
                    return
                }
                Task { @MainActor [weak self] in
                    guard let self, self.brainVerified, !self.stopped else { return }
                    guard self.config.mode == .background, self.config.targetApp == nil, self.config.ownerToken != nil else {
                        self.nativeResult(pending.receipt, false)
                        self.events.say("Control mode changed. I cancelled the close request.")
                        return
                    }
                    var verified = false
                    let result = await pending.request.perform { verified = true }
                    self.nativeResult(pending.receipt, verified)
                    guard self.brainVerified, !self.stopped else { return }
                    if self.overlay?.model.confirm == nil { self.overlay?.model.set(state: .idle) }
                    self.say(result)
                }
                return
            }
            self?.send(EventType.confirmReply, ConfirmReply(confirmID: id, approved: ok))
        }
        overlay?.drawing.store.onEvent = { [weak self] e in
            guard let self, !self.stopped else { return }
            self.send(EventType.drawEvent, e)
        }
        installCrashRelease()
    }

    public func close() {
        stopped = true
        connection.onEvent = nil
        connection.onOpen = nil
        connection.onClose = nil
        halt(nack: nil)
        appObservers.forEach { NSWorkspace.shared.notificationCenter.removeObserver($0) }
        appObservers.removeAll()
        capturing = true  // no more retries
        capturer?.stop()
        // Electron apps and browsers asked for their accessibility tree go
        // back as they were: here, not on a capture restart inside the session.
        if capturer != nil { SecureFieldMask.restoreManualAccessibility() }
        tap?.stop()
        stateTimer?.invalidate()
        blankTimer?.invalidate()
        connection.close()
    }

    func opened() {
        let displays = Displays.all().map(Displays.info)
        let create = SessionCreate(displays: displays, mode: config.mode, inputBackend: executor.inputBackend, targetApp: config.targetApp,
                                   capture: config.captureMode, confirmations: config.confirmations, capabilities: capabilities)
        var data = (try? JSONValue.from(create)) ?? [:]
        if case .object(var o) = data {
            o["drive_consent"] = .bool(config.driveConsent)
            if let token = config.ownerToken {
                // Prove the token without sending it, and ask the brain to prove it too.
                let nonce = BrainLaunch.newOwnerToken()
                o["owner_nonce"] = .string(nonce)
                o["owner_proof"] = .string(BrainLaunch.ownerProof(token: token, role: .app, nonce: nonce))
                expectedBrainProof = BrainLaunch.ownerProof(token: token, role: .brain, nonce: nonce)
            }
            data = .object(o)
        }
        connection.send(Envelope(type: EventType.sessionCreate, ts: clock.now(), data: data))
        events.log("connected to brain, mode \(config.mode.rawValue)")
        // A listener that never answers session.created gets nothing either;
        // the session ends instead of waiting forever.
        DispatchQueue.main.asyncAfter(deadline: .now() + createdTimeout) { [weak self] in
            guard let self, !self.brainVerified, !self.stopped else { return }
            self.events.log("no session.created in time; closing")
            self.events.disconnected(Self.noAnswer)
            self.close()
        }
    }

    /// How long the brain has to answer session.create.
    var createdTimeout: Double = 10
    public static let noAnswer = "The brain did not answer in time, so nothing was sent to it."

    /// session.created arrived. The brain the app started must prove it holds
    /// the owner token first; anything else listening on its port gets no
    /// frame, no state and no input.
    func created(_ c: SessionCreated) -> Bool {
        if let expected = expectedBrainProof {
            guard let proof = c.owner_proof, BrainLaunch.proofsMatch(proof, expected) else {
                events.log("brain did not prove it is the one this app started; closing")
                overlay?.model.showError("Another program answered as the brain")
                events.disconnected(Self.unverifiedBrain)
                close()
                return false
            }
        }
        brainVerified = true
        if config.captureEnabled {
            startCapture()
        } else if config.blankFrames {
            startBlankFrames()
        }
        stateTimer = Timer.scheduledTimer(withTimeInterval: 0.5, repeats: true) { [weak self] _ in self?.publishState() }
        return true
    }

    public static let unverifiedBrain = "Another program is answering on the brain's port and could not prove it is the brain Bossmouse started. Nothing was sent to it."

    /// Live was started with "Watch the screen during Live" on.
    private var liveWatches = false
    static let liveFPS = 12.0
    private var askedForInput = false
    private var captureRate: Double {
        // While a task runs too: the change after a click then arrives sooner.
        busy || planning || (live?.on == true && liveWatches) ? max(Self.liveFPS, config.capture.maxFPS) : config.capture.maxFPS
    }

    /// A capturer for this session. A restart (Private mode retry) continues
    /// the numbering: the brain refuses a frame whose seq is not above the
    /// last one it has.
    func newCapturer() -> ScreenCapturer {
        let c = ScreenCapturer(options: configCapture(), clock: clock) { [weak self] f in
            DispatchQueue.main.async {
                self?.noteScreenFrame()
                self?.sendFrame(f)
            }
        }
        c.seq = max(c.seq, lastFrameSeq)
        c.setRate(captureRate)
        if config.targetApp == nil, !config.isPrivate, config.ownerToken != nil { readScreen(c) }
        return c
    }

    // MARK: what is on the screen (screen.map)

    private let screenMap = ScreenMap()
    /// The newest reading: lines with words, whether all were read, the size, and when its picture came.
    private var screenRead: (text: [SeenText], whole: Bool, size: [Int], at: Date)?
    private var screenSent: (text: [SeenText], at: Date)?
    private var mapReads: [Double] = []
    private var sendingMap = false

    /// Every picture is read on this Mac, with or without Live or a task.
    private func readScreen(_ c: ScreenCapturer) {
        let map = screenMap, still = Stillness()
        c.onPicture = { [weak self] picture, _ in
            guard let r = map.read(picture) else { return }
            let at = Date(), size = [CVPixelBufferGetWidth(picture), CVPixelBufferGetHeight(picture)]
            let text = r.parts.compactMap { p in p.isBox ? nil : p.words.map { SeenText(s: String($0.prefix(200)), x: p.x, y: p.y, w: p.w, h: p.h) } }
            let icons = r.parts.filter(\.isBox).count
            DispatchQueue.main.async { self?.noteScreen(text, icons: icons, whole: r.unread == 0, size: size, at: at, ms: r.ms) }
            // The screen came to rest: the words still missing, and lines the quick search overlooked.
            still.settle(after: 0.25) {
                map.lookAgain(picture)
                guard let r = map.read(picture, complete: true) else { return }
                let text = r.parts.compactMap { p in p.isBox ? nil : p.words.map { SeenText(s: String($0.prefix(200)), x: p.x, y: p.y, w: p.w, h: p.h) } }
                DispatchQueue.main.async { self?.noteScreen(text, icons: icons, whole: true, size: size, at: at, ms: nil) }
            }
        }
    }

    /// Runs only the last of what it is given, once nothing newer came for a moment.
    private final class Stillness: @unchecked Sendable {
        private let queue = DispatchQueue(label: "skyfall.still", qos: .userInitiated)
        private var work: DispatchWorkItem?
        private let lock = NSLock()
        func settle(after: Double, _ run: @escaping () -> Void) {
            let w = DispatchWorkItem(block: run)
            lock.withLock {
                work?.cancel()
                work = w
            }
            queue.asyncAfter(deadline: .now() + after, execute: w)
        }
    }

    private func noteScreen(_ text: [SeenText], icons: Int, whole: Bool, size: [Int], at: Date, ms: Double?) {
        if let ms { mapReads.append(ms) }
        guard screenRead.map({ $0.at <= at }) ?? true, framesHeld == nil, !stopped else { return }
        screenRead = (text, whole, size, at)
        guard !sendingMap else { return }
        // Ten lists a second are more than any answer needs.
        let wait = max(0, 0.1 - Date().timeIntervalSince(screenSent?.at ?? .distantPast))
        sendingMap = true
        DispatchQueue.main.asyncAfter(deadline: .now() + wait) { [weak self] in
            guard let self else { return }
            self.sendingMap = false
            self.sendScreen(icons: icons)
        }
    }

    /// `again`: also when it did not change, so the brain knows it still holds.
    private func sendScreen(icons: Int? = nil, again: Bool = false) {
        guard let r = screenRead, connection.isOpen, mayTalk, brainVerified, framesHeld == nil, !stopped, config.targetApp == nil, !config.isPrivate,
              again || r.text != screenSent?.text else { return }
        screenSent = (r.text, Date())
        send(EventType.screenMap, ScreenWords(frameSeq: lastFrameSeq, frame: r.size, text: r.text, icons: icons))
    }

    func startCapture() {
        let c = newCapturer()
        c.onLog = { [weak self] m in DispatchQueue.main.async { self?.events.log(m) } }
        c.onHold = { [weak self] why, since in
            DispatchQueue.main.async { self?.heldFrames(why, since: since) }
        }
        c.onError = { [weak self] e in
            DispatchQueue.main.async {
                self?.events.log(e)
                if e.contains("target app exited") { self?.capturing = false }
                if e == ScreenCapturer.needsAccessibility {
                    self?.overlay?.model.showError("Allow Accessibility to share the screen")
                    self?.events.error(ErrorEvent(code: "accessibility", message: e))
                }
            }
        }
        c.onStall = { [weak self, weak c] in
            DispatchQueue.main.async { if let c { self?.restartStalled(c) } }
        }
        watchRate()
        capturer = c
        capturing = true
        Task {
            do { try await c.start() } catch {
                await MainActor.run {
                    self.captureStartFailed(c, error: error, permitted: ScreenCapturer.hasPermission)
                }
            }
        }
        watchTargetApp()
    }

    private var lastStallRestart: Double?
    private var rateTimer: Timer?
    private var mapTimer: Timer?
    private static let rateLog = Logger(subsystem: "ai.skyfall.desktop", category: "pictures")

    /// macOS stopped sending pictures although the screen changes. Without a
    /// new stream only the backup snapshots are left: one every second or two.
    func restartStalled(_ stuck: ScreenCapturer) {
        guard capturer === stuck, !config.isPrivate, !stopped, connection.isOpen,
              lastStallRestart.map({ clock.now() - $0 > 5 }) ?? true else { return }
        lastStallRestart = clock.now()
        Self.rateLog.notice("stream silent while the screen changed: starting a new one")
        stuck.stop()
        startCapture()
    }

    /// While Live watches or a task runs: how many pictures really went out,
    /// every ten seconds. Numbers and fixed reasons only, never content.
    private func watchRate() {
        guard rateTimer == nil else { return }
        mapTimer?.invalidate()
        mapTimer = Timer.scheduledTimer(withTimeInterval: 2, repeats: true) { [weak self] timer in
            MainActor.assumeIsolated {
                guard let self, self.connection.isOpen else { timer.invalidate(); return }
                if Date().timeIntervalSince(self.screenSent?.at ?? .distantPast) >= 1.9 { self.sendScreen(again: true) }
            }
        }
        rateTimer = Timer.scheduledTimer(withTimeInterval: 10, repeats: true) { [weak self] timer in
            MainActor.assumeIsolated {
                guard let self, self.connection.isOpen else { timer.invalidate(); self?.rateTimer = nil; return }
                let watching = self.captureRate >= Self.liveFPS
                if !self.mapReads.isEmpty {
                    let s = self.mapReads.sorted()
                    self.mapReads = []
                    Self.rateLog.notice("10 s: read=\(s.count) pictures, median \(Int(s[s.count / 2])) ms, slowest \(Int(s.last ?? 0)) ms, lines=\(self.screenRead?.text.count ?? 0)")
                }
                self.capturer?.takeCounts { sent, callbacks, snapshots, held in
                    guard watching else { return }
                    Self.rateLog.notice("10 s: sent=\(sent) callbacks=\(callbacks) snapshots=\(snapshots) held=\(held ?? "no", privacy: .public)")
                }
            }
        }
    }

    private var lastCaptureFailure: String?

    /// The socket can be healthy even when capture never produced a frame.
    /// Keep system error text and private app names out of the overlay.
    func captureStartFailed(_ source: ScreenCapturer, error: Error, permitted: Bool) {
        guard capturer === source, !source.stopped else { return }
        capturing = false
        let cause = error as NSError
        let message: String
        if !permitted {
            message = "Check Screen Recording permission"
        } else if cause.domain == "Bossmouse", cause.code == 2 {
            message = source.options.targetApp == nil ? "Choose an app to share" : "Show the shared app's window"
        } else {
            message = "Screen capture failed. Try reconnecting."
        }
        events.log("capture failed: \(cause.domain) (\(cause.code))")
        // Launching any app can trigger a retry in Private mode.
        guard lastCaptureFailure != message else { return }
        lastCaptureFailure = message
        overlay?.model.showError(message)
        events.error(ErrorEvent(code: "capture_start", message: message))
    }

    /// False when target-app capture refused (app not on screen yet) or the
    /// bound process exited.
    var capturing = false
    var appObservers: [NSObjectProtocol] = []

    /// Private mode: when the target app launches (or relaunches) after the
    /// session started, or the user switches Space, try capture again. Each
    /// start() binds to the new process instance (pid + start time) from scratch.
    func watchTargetApp() {
        guard config.isPrivate, appObservers.isEmpty else { return }
        let ws = NSWorkspace.shared.notificationCenter
        let retry: (Notification) -> Void = { [weak self] _ in
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) {
                guard let self, self.connection.isOpen, !self.capturing else { return }
                self.capturer?.stop()
                self.events.log("capture: retrying target app")
                self.startCapture()
            }
        }
        appObservers = [
            ws.addObserver(forName: NSWorkspace.didLaunchApplicationNotification, object: nil, queue: .main, using: retry),
            ws.addObserver(forName: NSWorkspace.activeSpaceDidChangeNotification, object: nil, queue: .main, using: retry),
        ]
    }

    func configCapture() -> CaptureOptions {
        var o = config.capture
        if o.targetApp == nil { o.targetApp = config.targetApp }
        o.mode = config.captureMode
        // Screen mode: the display the user is working on (the pointer's).
        if o.mode == .screen, let d = Displays.containing(Displays.pointer) { o.displayID = d.id }
        return o
    }

    // MARK: - Outgoing

    func send<T: Encodable>(_ type: String, _ payload: T) {
        guard mayTalk, let data = try? JSONValue.from(payload) else { return }
        connection.send(Envelope(type: type, session: sessionID, ts: clock.now(), data: data))
    }

    public func resumeInput() {
        stopped = false
        tap?.resetKillSwitch()
    }

    /// `replay: true` (History's replay) asks the brain to start it as a
    /// model task: the title may be model text, so it is never remembered.
    public func sendText(_ text: String, replay: Bool = false) {
        resumeInput()
        send(EventType.inputTextAppend, InputTextAppend(text: text, replay: replay ? true : nil))
    }

    private let liveDecoder = LiveDecoder()
    public var decoderPreview: ((String) -> Void)?
    public var echoCancelledLive = false
    private var reportingReply = false

    public func sendAudio(_ chunk: Data, seq: UInt32) {
        guard mayTalk else { return }
        let speaking = live?.provider == "local:stream" && (speaker?.suppressMic == true || replaySpeaker?.suppressMic == true)
        if !speaking && live?.provider == "local:stream" && speakLive {
            (speaker as? GeminiSpeech)?.observeLiveAudio(chunk)
        }
        if live?.provider == "local:stream" { liveDecoder.append(chunk, muted: speaking) }
        let interruptible = echoCancelledLive && config.ownerToken != nil && brainVerified
        if interruptible && reportingReply != speaking {
            reportingReply = speaking
            send(EventType.liveReply, ["active": speaking])
        }
        if speaking && !interruptible {
            connection.send(media: MediaFrame(kind: .pcm16, ts: clock.now(), seq: seq, payload: Data(count: chunk.count)))
            return
        }
        talk.keep(chunk)
        connection.send(media: MediaFrame(kind: .pcm16, ts: clock.now(), seq: seq, payload: chunk))
    }

    /// This push to talk's audio, kept on this Mac only for the on-device
    /// fallback; replaced by the next push to talk. The microphone's thread
    /// appends while the main thread starts, ends and takes it: one lock.
    final class TalkAudio: @unchecked Sendable {
        private let lock = NSLock()
        private var pcm = Data()
        private var keeping = false

        func begin(keeping on: Bool) { lock.withLock { pcm = Data(); keeping = on } }
        func end() { lock.withLock { keeping = false } }
        func keep(_ chunk: Data) {
            lock.withLock {
                if keeping, pcm.count + chunk.count <= SpeechFallback.maxBytes { pcm.append(chunk) }
            }
        }
        /// The recording, emptied: used once.
        func take() -> Data { lock.withLock { defer { pcm = Data() }; return pcm } }
        var copy: Data { lock.withLock { pcm } }
    }

    let talk = TalkAudio()
    /// The kept recording (tests).
    var talkPCM: Data { talk.copy }
    var saidOnDeviceNotice = false

    /// The brain could not transcribe this recording (`speech_fallback`):
    /// Apple's on-device speech tries the copy kept on this Mac. The text goes
    /// to the brain like a typed request; when nothing on this Mac can
    /// transcribe it, the brain's message (which says what to set up) shows.
    func transcribeOnDevice(_ pcm: Data, after e: ErrorEvent) async {
        let recognizer = config.onDeviceSpeech
        let locale = config.speechLocale
        let choice = await SpeechFallback.choose(brainAsked: e.speech_fallback == true, recognizer: recognizer,
                                                 locale: locale, hasAudio: !pcm.isEmpty)
        var text: String?
        if choice == .appleOnDevice, let recognizer {
            text = try? await recognizer.transcribe(pcm, locale: locale)
        }
        let heard = text?.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
        await MainActor.run { self.finishOnDevice(heard, after: e) }
    }

    func finishOnDevice(_ text: String, after e: ErrorEvent) {
        guard !text.isEmpty else {
            overlay?.model.showError(CompanionNotice.error(code: e.code, message: e.message).short)
            events.error(e)
            return
        }
        events.log("push to talk: transcribed with Apple's on-device speech (\(e.message))")
        if saidOnDeviceNotice {
            overlay?.model.transcript(text)
        } else {
            saidOnDeviceNotice = true
            overlay?.model.say(SpeechFallback.notice)
        }
        resumeInput()
        send(EventType.inputTextAppend, InputTextAppend(text: text, spoken: true))
    }

    /// Push to talk pressed (not Live, which streams continuously).
    public func beginTalk() {
        talk.begin(keeping: config.onDeviceSpeech != nil)
    }

    /// Push to talk released. Carries the pointer at that moment, so a spoken
    /// "click" (an instant command) lands where the user points. Typed text
    /// carries none: the pointer is then on the popover, not on the app.
    public func endAudio() {
        talk.end()
        let p = Displays.pointer
        send(EventType.inputAudioEnd, ["pointer": ClientState.Point(x: Double(p.x).rounded(), y: Double(p.y).rounded())])
    }

    public func taskAction(_ type: String, id: String) { send(type, ["task_id": id]) }

    /// Planner context from the local memory ("" clears it on the brain).
    public func setConversationMemory(_ enabled: Bool, learning: Bool = false, resetLearning: Bool = false, forgetHistory: Bool = false) {
        learnsFromUser = enabled && learning
        send(EventType.conversationMemory, ["enabled": enabled, "learning": enabled && learning, "resetLearning": resetLearning,
                                            "forgetHistory": forgetHistory])
    }

    /// Main thread. Only with Memory and Learning on, in the user's own whole-screen session.
    private func userDid(_ look: @escaping @Sendable () -> [String: String]?) {
        guard learnsFromUser, brainVerified, !stopped, watching < 3, config.ownerToken != nil, config.mode == .background,
              config.targetApp == nil, !config.isPrivate else { return }
        watching += 1
        watchWork.async { [weak self] in
            let found = look()
            DispatchQueue.main.async {
                guard let self else { return }
                self.watching -= 1
                if let found, self.learnsFromUser, self.brainVerified, !self.stopped { self.send(EventType.userAction, found) }
            }
        }
    }

    public func setMemory(_ text: String) {
        if text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty { verifiedVideos.removeAll() }
        send(EventType.memorySet, ["text": text.prefixScalars(WireLimits.memoryChars)])  // the brain refuses longer
    }

    /// Ask the brain to type `text` into the focused field. It runs as a
    /// `type` command through the safety gate in the session's mode, and
    /// comes back down as a normal command. False when there is nothing to type.
    @discardableResult
    public func insertAnswer(_ text: String) -> Bool {
        guard let t = AnswerText.forInsert(text) else { return false }
        resumeInput()
        insertPending = true
        send(EventType.answerInsert, ["text": t])
        return true
    }

    /// Set while an Insert waits for its `type` line (the brain refuses an
    /// Insert while anything else runs, so the next `type` is the Insert's).
    var insertPending = false

    /// Tests replace this; the app asks macOS which app is frontmost.
    var targetFrontmostCheck: (() -> Bool)?

    func targetFrontmost() -> Bool {
        if let check = targetFrontmostCheck { return check() }
        guard let t = config.targetApp, let pid = Apps.find(t)?.processIdentifier else { return false }
        return Apps.frontmost?.processIdentifier == pid
    }

    /// Private mode: Insert types only into the shared app. Background mode
    /// already types into that app's process alone; Drive types into the
    /// frontmost app, so there the shared app must be frontmost. Nil = allowed.
    static func insertRefusal(mode: InputMode, targetApp: String?, targetFrontmost: Bool) -> String? {
        guard let app = targetApp, !app.isEmpty, mode == .drive, !targetFrontmost else { return nil }
        return "off_target_app: Private mode inserts only into \(app); switch to it and try again"
    }

    /// Start the always-on live session (voice + screen). Audio then goes to
    /// the live model continuously via `sendAudio`; no `endAudio` needed.
    public func enqueueLive(_ items: [String]) {
        guard live?.on == true, brainVerified, config.ownerToken != nil else { return }
        send(EventType.liveEnqueue, ["op": JSONValue.string("queue"), "items": .array(items.map { .string($0) })])
    }

    public func replaceNextLiveTask(expected: String, with text: String) {
        guard live?.on == true, brainVerified, config.ownerToken != nil else { return }
        send(EventType.liveEnqueue, ["op": "replace_next", "expected": expected, "text": text])
    }

    public func stopLiveQueue() {
        guard live?.on == true, brainVerified, config.ownerToken != nil else { return }
        send(EventType.liveEnqueue, ["op": "stop"])
    }

    public func startLive(provider: String? = nil, vision: Bool = false) {
        stopped = false
        tap?.resetKillSwitch()
        reportingReply = false
        liveWatches = vision
        send(EventType.liveStart, LiveStart(provider: provider, speak: speakLive, vision: vision ? true : nil))
    }

    public func stopLive() {
        liveDecoder.disable()
        send(EventType.liveStop, [String: String]())
        voice.flush()
    }

    func answerAX(_ q: AXQuery) {
        // A session with a target app answers about that target only (in
        // Private mode, the process the capture is bound to); the query's own
        // `app` is ignored.
        let target = config.targetApp ?? q.app
        let bound = config.isPrivate ? capturer?.bound : nil
        let mapping = latest
        let t0 = Date()
        axWork.async { [weak self] in
            let app = AXSearch.app(target: target, bound: bound)
            let (name, els): (String?, [AXElementInfo])
            if q.query_id.hasPrefix("media_") {
                let (browser, controls) = AXSearch.collect(of: app, mapping: mapping, limit: 300, maxNodes: 4000, mediaOnly: true)
                name = browser
                els = controls.map(\.1)
            } else {
                (name, els) = AXSearch.elements(of: app, mapping: mapping)
            }
            let wins = AXSearch.windowRects(of: app, mapping: mapping)
            DispatchQueue.main.async {
                guard let self else { return }
                self.send(EventType.axResult, AXResult(queryID: q.query_id, app: name, elements: els, windows: wins,
                                                          frame: mapping.map { [$0.shotW, $0.shotH] }))
                self.events.axQuery(q, els.count, Date().timeIntervalSince(t0) * 1000)
            }
        }
    }

    var blankTimer: Timer?

    /// Gray frames shaped like the main display (no pixels from the screen).
    /// With no active display (screen locked and asleep, or a headless
    /// machine) they take a fixed 1440 x 900 point shape instead.
    func startBlankFrames() {
        let display = Displays.all().first
            ?? DisplayGeometry(id: CGMainDisplayID(), x: 0, y: 0, widthPt: 1440, heightPt: 900, scale: 2)
        let map = Displays.mapping(for: display)
        guard let jpeg = Self.grayJPEG(width: map.shotW, height: map.shotH) else { return }
        var seq: UInt32 = 0
        let tick = { [weak self] in
            guard let self, !self.stopped else { return }
            seq &+= 1
            self.sendFrame(CapturedFrame(jpeg: jpeg, seq: seq, ts: self.clock.now(), width: map.shotW, height: map.shotH,
                                         display: display))
        }
        tick()
        blankTimer = Timer.scheduledTimer(withTimeInterval: 0.5, repeats: true) { _ in tick() }
    }

    static func grayJPEG(width: Int, height: Int) -> Data? {
        guard width > 0, height > 0,
              let ctx = CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 0,
                                  space: CGColorSpaceCreateDeviceRGB(),
                                  bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue) else { return nil }
        ctx.setFillColor(CGColor(gray: 0.85, alpha: 1))
        ctx.fill(CGRect(x: 0, y: 0, width: width, height: height))
        guard let img = ctx.makeImage() else { return nil }
        return NSBitmapImageRep(cgImage: img).representation(using: .jpeg, properties: [.compressionFactor: 0.7])
    }

    func sendFrame(_ f: CapturedFrame) {
        guard connection.isOpen, mayTalk else { return }
        lastCaptureFailure = nil
        lastFrameSeq = max(lastFrameSeq, f.seq)
        // A frame goes out: whatever held frames before (even a capture that
        // was restarted while holding) is over.
        if framesHeld != nil { heldFrames(nil, since: 0) }
        connection.send(media: MediaFrame(kind: .jpeg, ts: f.ts, seq: f.seq, payload: f.jpeg))
        send(EventType.mediaFrameMeta, f.meta)
        history.record(seq: f.seq, ts: f.ts, changedRect: f.changedRect)
        frames[f.seq] = f.mapping
        if frames.count > 64, let oldest = frames.keys.min() { frames[oldest] = nil }
        latest = f.mapping
        lastPicture = f.jpeg
        events.frame(f)
        refreshElements(seq: f.seq, mapping: f.mapping, jpeg: f.jpeg)
    }

    // MARK: element tables (ax.elements)

    var tables = ElementTableStore<AXNode>()
    private var lastPicture: Data?
    var lastTable: (id: String, entries: [ElementEntry<AXNode>], size: [Int])?
    var readingElements = false
    var pendingElements: (seq: UInt32, mapping: Mapping, jpeg: Data?)?
    public private(set) var elementReads: [Double] = []  // ms per table read, for logs and benches

    /// After each frame, read the target app's element table for it and send
    /// it when it changed (else a short `unchanged` note, so the brain knows
    /// the table it has still holds for this frame). With a target app the
    /// table holds that app's elements and nothing else (in Private mode, of
    /// the process instance the capture is bound to). On the whole screen
    /// only while a task runs, and only what shows of the app in use
    /// (`FrontElements`). One read at a time; the newest frame waiting goes next.
    func refreshElements(seq: UInt32, mapping: Mapping, jpeg: Data? = nil) {
        guard config.targetApp != nil || readsFrontNow, !stopped else { return }
        let bound = capturer?.bound
        if config.isPrivate && bound == nil { return }
        if readingElements {
            pendingElements = (seq, mapping, jpeg)
            return
        }
        readingElements = true
        let target = config.targetApp
        let work = executor.workWindow
        let pids = target == nil ? FrontElements.order(working: actedInTask ? executor.workingPID : nil,
                                                       front: Apps.frontmost?.processIdentifier,
                                                       own: ProcessInfo.processInfo.processIdentifier) : []
        let reads = config.targetApp == nil && !config.isPrivate
        // The words were read already when the picture came.
        let seen = screenRead.flatMap { r in r.whole && r.size == [mapping.shotW, mapping.shotH] ? Array(r.text.prefix(TextReader.limit)) : nil }
        axWork.async { [weak self] in
            let t0 = Date()
            // Behind another app Chrome stops drawing: its picture is old then.
            let frozen = work.map { ChromeDraw.frozen($0.pid) } ?? false
            // The words in the picture are read next to the controls.
            let words = reads && !frozen && seen == nil ? jpeg.map { TextReader.shared.start($0) } : nil
            let (entries, truncated) = work != nil
                ? ElementReader.table(of: work.flatMap { NSRunningApplication(processIdentifier: $0.pid) }, mapping: mapping)
                : target == nil
                ? ElementReader.front(pids, mapping: mapping)
                : ElementReader.table(of: AXSearch.app(target: target, bound: bound), mapping: mapping)
            let text = seen ?? words?.wait(TextReader.patience)
            let ms = Date().timeIntervalSince(t0) * 1000
            DispatchQueue.main.async {
                guard let self else { return }
                self.readingElements = false
                self.elementReads.append(ms)
                if self.elementReads.count > 200 { self.elementReads.removeFirst(100) }
                // The task may have ended during the read: then nothing is sent.
                // Nor when it went on in another window: these are not its controls.
                let moved = self.executor.workWindow?.pid != work?.pid
                if moved, self.pendingElements == nil, let latest = self.latest {
                    self.pendingElements = (self.lastFrameSeq, latest, nil)
                }
                if !moved, target != nil || self.readsFrontNow {
                    self.publishTable(seq: seq, mapping: mapping, entries: entries, truncated: truncated, text: frozen ? [] : text, frozen: frozen,
                                      blank: frozen && work.map { CoveredPage.blank($0.pid) } ?? false)
                    if frozen, self.pendingElements == nil {
                        // No new picture will come to say that something changed.
                        DispatchQueue.main.asyncAfter(deadline: .now() + 0.35) { [weak self] in
                            guard let self, self.readsFrontNow, !self.readingElements, let latest = self.latest else { return }
                            self.refreshElements(seq: self.lastFrameSeq, mapping: latest)
                        }
                    }
                }
                if let next = self.pendingElements {
                    self.pendingElements = nil
                    self.refreshElements(seq: next.seq, mapping: next.mapping, jpeg: next.jpeg)
                }
            }
        }
    }

    // MARK: Working behind the user

    /// Work in the app called `name` without bringing it forward: pictures,
    /// controls, clicks and keys are its window's. When that window is in full
    /// view already, the picture of the display is kept. "" ends it.
    func workIn(_ name: String, receipt: String? = nil) {
        workName = name
        watchFront()
        guard !name.isEmpty, let app = Apps.find(name), app.processIdentifier != ProcessInfo.processInfo.processIdentifier else {
            follow(nil)
            nativeResult(receipt, name.isEmpty)
            return
        }
        let windows = WorkWindow.all()
        guard let window = WorkWindow.main(of: app.processIdentifier, in: windows) else {
            follow(nil)
            nativeResult(receipt, false)
            return
        }
        if Apps.frontmost?.processIdentifier == window.pid, WorkWindow.inFullView(window, in: windows) {
            follow(nil)
            nativeResult(receipt, true)
            return
        }
        // Chrome lists what is on its pages a moment after it is first asked.
        Task { @MainActor [weak self] in
            await SecureFieldMask.describePages(window.pid)
            guard let self, self.workName == name else { self?.nativeResult(receipt, false); return }
            self.follow(window) { ok in self.nativeResult(receipt, ok) }
        }
    }

    /// The user may go to another app or space in the middle of a task: the
    /// work stays in its own window, and what they type stays theirs.
    private func watchFront() {
        guard frontObserver == nil else { return }
        frontObserver = NSWorkspace.shared.notificationCenter.addObserver(
            forName: NSWorkspace.didActivateApplicationNotification, object: nil, queue: .main
        ) { [weak self] _ in
            // Wait: an app that came forward by itself is sent back meanwhile.
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.3) {
                guard let self, self.planning, !self.stopped, !self.workName.isEmpty else { return }
                let working = self.executor.workWindow?.pid
                if working == nil || Apps.frontmost?.processIdentifier == working { self.workIn(self.workName) }
            }
        }
    }

    /// Its first window can take a moment.
    private func followOpened(tries: Int = 12) {
        if let pid = executor.workingPID {
            if let name = NSRunningApplication(processIdentifier: pid)?.localizedName { workName = name; watchFront() }
            guard Apps.frontmost?.processIdentifier != pid else { return follow(nil) }
            let windows = WorkWindow.all()
            if let window = WorkWindow.main(of: pid, in: windows) { return follow(window) }
        }
        guard tries > 0 else { return }
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.25) { [weak self] in
            guard let self, self.planning, !self.stopped else { return }
            self.followOpened(tries: tries - 1)
        }
    }

    private func follow(_ window: WorkWindow?, done: @escaping (Bool) -> Void = { _ in }) {
        executor.workWindow = window
        guard let capturer else { return done(window == nil) }
        capturer.work(in: window) { ok in
            DispatchQueue.main.async { [weak self] in
                if !ok, window != nil { self?.executor.workWindow = nil }
                self?.lastState = nil
                self?.publishState(force: true)
                done(ok)
            }
        }
    }

    /// The agent acted in some app during this task, so its table comes first.
    private var actedInTask = false
    /// The app the current task works in, and what notices the user leaving it.
    private var workName = ""
    private var frontObserver: NSObjectProtocol?

    /// On the whole screen the controls are read only while the agent plans
    /// or acts, and never while frames are held back.
    var readsFrontNow: Bool { config.listsFrontElements && (planning || busy) && framesHeld == nil }

    /// A task just started: list the controls for the frame it starts on.
    func readFrontElements() {
        guard readsFrontNow, lastFrameSeq > 0, let latest else { return }
        refreshElements(seq: lastFrameSeq, mapping: latest, jpeg: lastPicture)
    }

    func publishTable(seq: UInt32, mapping: Mapping, entries: [ElementEntry<AXNode>], truncated: Bool, text: [SeenText]? = nil, frozen: Bool = false, blank: Bool = false) {
        guard connection.isOpen else { return }
        let size = [mapping.shotW, mapping.shotH]
        if let last = lastTable, last.size == size, ElementOrdering.sameTable(last.entries, entries) {
            send(EventType.axElements, AXElements(table: last.id, frameSeq: seq, frame: size, elements: nil, unchanged: true, text: text, frozen: frozen ? true : nil,
                                                  blank: blank ? true : nil))
            return
        }
        let id = tables.add(entries)
        lastTable = (id, entries, size)
        send(EventType.axElements, AXElements(table: id, frameSeq: seq, frame: size, elements: entries.map(\.info),
                                              truncated: truncated ? true : nil, text: text, frozen: frozen ? true : nil, blank: blank ? true : nil))
    }

    /// The label the overlay shows for the brain's `label`. "Listening" is
    /// the brain's resting label: it sends it between tasks whether or not
    /// anything is heard. It shows only while this client's microphone is
    /// capturing, and as idle otherwise (public #1242). A client that
    /// streams no microphone never shows it (public #1182).
    static func shownLabel(_ label: String, microphoneOpen: Bool) -> String {
        !microphoneOpen && label == AgentLabel.listening.rawValue ? AgentLabel.idle.rawValue : label
    }

    /// This client's microphone is capturing now: the app's answer
    /// (`microphoneOpen`) when it gives one, else whether Live is on.
    var microphoneCapturing: Bool {
        config.sendsMicrophone && (microphoneOpen?() ?? (live != nil))
    }

    /// The frontmost app name the brain may see (it goes into the planner's
    /// context): in Private mode only the target's own name, never another
    /// app's; on the whole screen, whichever app is in front.
    static func reportedFrontmost(name: String?, pid: pid_t?, hasTarget: Bool, targetPID: pid_t?) -> String? {
        guard hasTarget else { return name }
        guard let pid, let targetPID, pid == targetPID else { return nil }
        return name
    }

    /// The front app's bundle id for client.state, only while a key line
    /// would go to that same app (`keysPID`: `Executor.targetPID(at: nil)`).
    /// In Background mode keys go to the app last acted on, which need not be
    /// in front: a Return for a chat window behind must not borrow the
    /// exemption of the editor in front. Unknown or over 255 characters: nil.
    static func reportedBundle(_ bundle: String?, frontPID: pid_t?, keysPID: pid_t?) -> String? {
        guard let bundle, bundle.count <= 255, let frontPID, let keysPID, frontPID == keysPID else { return nil }
        return bundle
    }

    /// Frames held for a while (SecureFieldMask): the brain pauses until they
    /// flow again, and the user sees why.
    var framesHeld: (why: SecureFieldMask.Hold, since: Double)?
    /// The last frame seq sent this session, across capture restarts.
    var lastFrameSeq: UInt32 = 0

    /// When ScreenCaptureKit last delivered a real frame (never the gray
    /// self-test frames). Proof that Screen Recording works even when
    /// `CGPreflightScreenCaptureAccess()` says it does not.
    public private(set) var lastScreenFrameAt: Date?

    /// Called on the main queue for every captured screen frame.
    public func noteScreenFrame(at date: Date = Date()) {
        lastScreenFrameAt = date
        recentFrames = recentFrames.suffix(63) + [date]
    }
    private var recentFrames: [Date] = []

    /// Pictures a second over the last two seconds, counted, not configured.
    /// macOS sends one only when something on the screen changed: 0 is a still screen.
    public func screenRate(now: Date = Date()) -> Int {
        Int((Double(recentFrames.filter { (0..<2).contains(now.timeIntervalSince($0)) }.count) / 2).rounded(.up))
    }

    func heldFrames(_ why: SecureFieldMask.Hold?, since: Double) {
        framesHeld = why.map { ($0, since) }
        if let why {
            events.log("frames held for \(Int(clock.now() - since)) s: \(why.rawValue)")
            overlay?.model.showError(why.overlayText)
        } else {
            events.log("frames flow again")
        }
        lastState = nil  // report the change now
        publishState(force: true)
    }

    func publishState(force: Bool = false) {
        guard mayTalk else { return }
        // Working behind the user: the app worked in, not the one they are using.
        let front = executor.workWindow.flatMap { NSRunningApplication(processIdentifier: $0.pid) } ?? Apps.frontmost
        let p = Displays.pointer
        guard !busy || force else { return }
        let targetPID = config.targetApp.flatMap { t in capturer?.bound?.pid ?? ScreenCapturer.targetProcess(t)?.processIdentifier }
        let frontName = Self.reportedFrontmost(name: front?.localizedName, pid: front?.processIdentifier,
                                               hasTarget: config.isPrivate, targetPID: targetPID)
        // What Space or Return would press, for the brain's safety gate: read
        // only from the app AX may read (the target; else in Background the
        // app keys go to, which can be behind; else the frontmost app),
        // off the main thread so an app that hangs cannot stall the client;
        // the next report carries it.
        // Each read carries the last command that had run when it started
        // (`after_cmd`): the brain discards a read that a later focus-moving
        // command may have made stale, however late the read arrives.
        if AXPermission.trusted, !readingFocus {
            readingFocus = true
            let app: NSRunningApplication?
            if config.mode == .background, config.targetApp == nil, let keysPID = executor.workingPID {
                app = NSRunningApplication(processIdentifier: keysPID)  // gone: no focus, so the gate asks
            } else {
                app = AXSearch.app(target: config.targetApp, bound: capturer?.bound)
            }
            let after = lastRanCmd
            DispatchQueue.global(qos: .utility).async { [weak self] in
                let f = AXSearch.focus(of: app)
                DispatchQueue.main.async {
                    self?.lastFocus = f
                    self?.lastFocusAfter = after
                    self?.readingFocus = false
                }
            }
        }
        let focus = lastFocus
        var s = ClientState(held: executor.held.names, frontmostApp: frontName, pointerX: p.x.rounded(), pointerY: p.y.rounded(),
                            axFocus: focus.map { ($0.role, $0.title) }, focusContext: focus?.context,
                            focusAfterCmd: lastFocusAfter)
        // Its bundle id under the same rule, and only while keys go to it:
        // the safety gate lets Return in a text area run only in a short list
        // of editor apps it names.
        s.frontmost_bundle = Self.reportedBundle(
            Self.reportedFrontmost(name: front?.bundleIdentifier, pid: front?.processIdentifier,
                                   hasTarget: config.isPrivate, targetPID: targetPID),
            frontPID: front?.processIdentifier, keysPID: executor.targetPID(at: nil))
        s.frames_held = framesHeld?.why.rawValue
        s.frames_held_since = framesHeld?.since
        // Only on change, and the pointer only coarsely, to keep traffic low.
        var coarse = s
        coarse.pointer = .init(x: (p.x / 50).rounded() * 50, y: (p.y / 50).rounded() * 50)
        guard coarse != lastState else { return }
        lastState = coarse
        var data = (try? JSONValue.from(s)) ?? [:]
        if case .object(var o) = data {
            o["drive_consent"] = .bool(config.driveConsent)
            data = .object(o)
        }
        connection.send(Envelope(type: EventType.clientState, session: sessionID, ts: clock.now(), data: data))
    }

    // MARK: - Incoming

    public func nativeResult(_ id: String?, _ verified: Bool, text: String? = nil) {
        guard let id, id.hasPrefix("native_"), brainVerified, !stopped else { return }
        var result = ["id": JSONValue.string(id), "ok": .bool(verified)]
        if let text { result["text"] = .string(String(text.prefix(4000))) }
        send(EventType.nativeResult, result)
    }

    /// Without Automation, Chrome's tabs are read and pressed through
    /// Accessibility (`ChromeTabs`). Only when neither is allowed does macOS
    /// show its question, and the request goes on after it.
    private func withChrome(needed: Bool = true, _ work: @escaping () -> Void) {
        guard needed, ChromeAccess.undecided, !ChromeTabs.available else { work(); return }
        Task { @MainActor [weak self] in
            _ = await ChromeAccess.ensure()
            guard let self, self.config.ownerToken != nil, self.brainVerified, self.config.mode == .background,
                  self.config.targetApp == nil, !self.stopped else { return }
            work()
        }
    }

    private func closeApps(names: String, action: String, receipt: String?) {
        guard let overlay, overlay.model.confirm == nil else {
            nativeResult(receipt, false); say("Finish the current confirmation first."); return
        }
        if action == "allTabs" || action == "otherTabs" {
            Task { @MainActor [weak self] in
                let result = await ChromeTabs.closeAll(keepingCurrent: action == "otherTabs")
                guard let self, !self.stopped else { return }
                self.nativeResult(receipt, result?.left == 0)
                self.say(ChromeTabs.closedAll(result, keepingCurrent: action == "otherTabs"))
            }
            return
        }
        let request = AppClose(names: names.components(separatedBy: "\n"), action: action)
        guard request.available else { nativeResult(receipt, false); say(request.failure); return }
        let count = names.components(separatedBy: "\n").count
        let directQuit = QuitPreference.allows(action:action, names:count,
            complete:request.targets.count == count && request.failure.isEmpty)
        if ["namedTab", "namedTabs", "focusTab"].contains(action) || request.closesVisibleTab || directQuit || !config.confirmations {
            Task { @MainActor [weak self] in
                guard let self, self.config.ownerToken != nil, self.brainVerified,
                      self.config.mode == .background, self.config.targetApp == nil,
                      !self.stopped else { return }
                guard self.pendingClose == nil else {
                    self.nativeResult(receipt, false)
                    self.say("Finish the previous close request first.")
                    return
                }
                var verified = false
                if directQuit && self.config.confirmations && (!QuitPreference.allows(action:action, names:count, complete:true)
                    || (["frontApp", "frontItem", "frontWindow"].contains(action) && request.targets.first?.isActive != true)) {
                    self.nativeResult(receipt, false)
                    self.say("The active app or quit permission changed. I left it open.")
                    return
                }
                let outcome = await request.perform { verified = true }
                self.nativeResult(receipt, verified)
                // The selected tab is the feedback. A long-lived success
                // banner could refer to an earlier tab after another switch.
                if !self.stopped && !(verified && action == "focusTab") { self.say(outcome) }
            }
            return
        }
        let id = UUID().uuidString
        pendingClose = (id, request, receipt)
        overlay.model.requestConfirm(id: id, summary: request.summary, countdown: confirmCountdown)
    }

    func handle(_ env: Envelope) {
        // Before the brain is verified only session.created counts: no
        // command, AX query or confirmation from it runs.
        guard mayTalk || env.type == EventType.sessionCreated else { return }
        switch env.type {
        case EventType.appsClose:
            guard config.ownerToken != nil, brainVerified, config.mode == .background,
                  config.targetApp == nil, !stopped, let data = try? env.payload([String:String].self),
                  let names = data["names"], let action = data["action"] else { return }
            withChrome(needed: ["namedTab", "namedTabs", "focusTab", "tab", "allTabs", "otherTabs"].contains(action)) { [weak self] in
                self?.closeApps(names: names, action: action, receipt: data["id"])
            }
        case EventType.systemControl:
            guard config.ownerToken != nil, brainVerified, config.mode == .background,
                  config.targetApp == nil, !stopped, let data = try? env.payload([String:String].self) else { return }
            guard let control = SystemControl(action: data["action"] ?? "", value: data["value"] ?? "") else {
                nativeResult(data["id"], false)
                return
            }
            if control.action == .showNextOpen || control.action == .openNextBehind {
                executor.showNextOpen(control.action == .showNextOpen)
                nativeResult(data["id"], true)
                return
            }
            if control.action == .workIn {
                workIn(control.value, receipt: data["id"])
                return
            }
            Task { @MainActor [weak self] in
                guard let self, self.brainVerified, !self.stopped, self.config.mode == .background,
                      self.config.targetApp == nil else { return }
                let outcome = await SystemControls.perform(control)
                self.nativeResult(data["id"], outcome.done)
                if !self.stopped, !outcome.say.isEmpty { self.say(outcome.say) }
            }
        case EventType.appMenu:
            guard config.ownerToken != nil, brainVerified, config.mode == .background,
                  config.targetApp == nil, !stopped, let data = try? env.payload([String:String].self) else { return }
            let id = data["id"], name = data["app"] ?? ""
            let app = name.isEmpty ? Apps.frontmost : Apps.find(name)
            guard let path = MenuPath(data["path"] ?? ""), let app, app.processIdentifier != ProcessInfo.processInfo.processIdentifier else {
                nativeResult(id, false, text: "no such app is running")
                return
            }
            let pid = app.processIdentifier, press = data["press"] == "yes"
            Task { [weak self] in
                let result = await Task.detached { AppMenu.run(pid: pid, path: path, press: press) }.value
                await MainActor.run { self?.nativeResult(id, result.ok, text: result.text) }
            }
        case EventType.desktopNavigate:
            guard config.ownerToken != nil, brainVerified, config.mode == .background,
                  config.targetApp == nil, !stopped, pendingClose == nil,
                  let data = try? env.payload([String:String].self),
                  let value = data["value"], value.count <= 80 else { return }
            switch data["destination"] {
            case "history": searchHistory?(value)
            case "tab":
                if !ChromeAccess.granted, ChromeTabs.available {
                    Task { @MainActor [weak self] in
                        let outcome = await ChromeTabs.select(value)
                        if let self, !self.stopped { self.say(outcome) }
                    }
                } else { withChrome { [weak self] in self?.say(ChromeMediaTab.selectTab(value)) } }
            default: return
            }
        case EventType.browserInspect:
            guard config.ownerToken != nil, brainVerified, config.mode == .background, config.targetApp == nil,
                  !stopped, let data = try? env.payload([String:String].self), let action=data["action"],
                  let field=Int(data["field"] ?? "0") else { return }
            if action == "tabs" {
                if !ChromeAccess.granted, let tabs = ChromeTabs.list() { events.say(tabs); return }
                if ChromeAccess.undecided, !ChromeTabs.available {
                    withChrome { [weak self] in if !ChromeAccess.undecided { self?.handle(env) } }
                    return
                }
                guard let tabs = NamedChromeTab.read() else { events.say("I couldn’t read Chrome’s tabs."); return }
                let titles = tabs.filter { !$0.host.isEmpty && ($0.url.hasPrefix("https://") || $0.url.hasPrefix("http://")) }
                let line = titles.prefix(10).map { String($0.title.prefix(48)) }.joined(separator:" • ")
                events.say(line.isEmpty ? "No web tabs in normal Chrome windows." : String(titles.count) + " web tabs. " + line)
                return
            }
            if action == "controls" {
                guard let pid = Apps.frontmost?.processIdentifier, pid != ProcessInfo.processInfo.processIdentifier else {
                    overlay?.model.say("Bring the app forward and try again.")
                    return
                }
                axWork.async { [weak self] in
                    let report = ElementReader.controls(pid: pid)
                    DispatchQueue.main.async {
                        guard let self, !self.stopped, self.config.targetApp == nil,
                              self.config.mode == .background, self.brainVerified,
                              Apps.frontmost?.processIdentifier == pid else { return }
                        // Labels stay local, including when cloud speech is enabled.
                        self.overlay?.model.say(report)
                        self.events.say(report)
                    }
                }
                return
            }
            say(ChromeMediaTab.inspect(action,field:field))
        case EventType.canvasManage:
            guard config.ownerToken != nil, brainVerified, config.targetApp == nil, !stopped,
                  let data = try? env.payload([String:String].self), let action = data["action"],
                  let store = overlay?.drawing.store else { return }
            say(store.canvas(action,name:data["name"] ?? ""))
        case EventType.tabsManage:
            guard config.ownerToken != nil, brainVerified, config.mode == .background,
                  config.targetApp == nil, !stopped, let data = try? env.payload([String:String].self),
                  let action=data["action"], ["list","close"].contains(action) else { return }
            say(ChromeMediaTab.manage(close:action=="close"))
        case EventType.conversationRemember, EventType.canvasSize, EventType.writingPreview, EventType.schedulePreview, EventType.calculationPreview, EventType.answerPreview:
            guard config.ownerToken != nil, brainVerified, config.mode == .background,
                  config.targetApp == nil, !stopped, let data = try? env.payload([String:String].self) else { return }
            if env.type == EventType.answerPreview, data["replay"] == "once" {
                guard let text = data["text"], !text.isEmpty, text.count <= 4000 else { return }
                replayOnce(text)
                return
            }
            workPreview?(env.type, data)
            if env.type == EventType.canvasSize || env.type == EventType.conversationRemember { return }
            if live == nil || (live?.provider == "local:stream" && speakLive) {
                switch env.type {
                case EventType.calculationPreview, EventType.answerPreview:
                    if let text = data["text"], text.count <= 4000, !text.hasSuffix("…") {
                        // A long first sentence used to drop the entire voice reply.
                        // The speech engine queues complete answers and supports interruption.
                        speaker?.speak(text)
                    }
                case EventType.writingPreview:
                    let summary = data["combined"].flatMap { $0.count <= 512 ? $0 : nil }
                    speaker?.speak(summary ?? "Your draft is ready for review.")
                default: speaker?.speak("Check the time and click Schedule in Bossmouse.")
                }
            }
        case EventType.speechCancel:
            guard config.ownerToken != nil, brainVerified else { return }
            stopSpeaking()
            voice.flush()
            pendingClose = nil
            overlay?.model.answerConfirm(false)
            halt(nack: nil)
        case EventType.speechInterrupt:
            if live?.provider == "local:stream" && brainVerified { stopSpeaking() }
        case EventType.settingsRequest:
            guard config.ownerToken != nil, brainVerified, config.targetApp == nil,
                  !stopped, let localSettings,
                  let data = try? env.payload([String:String].self), let action = data["action"] else { return }
            let reply = localSettings(action)
            // Let the answer be the first thing heard. Keep setup errors visible.
            if data["followedBy"] == "answer" {
                if speaker == nil || !speakLive || reply.contains("Nothing changed") || reply.contains("unchanged") {
                    events.say(reply)
                }
            } else {
                say(reply)
            }
        case EventType.videoCancel:
            if let data = try? env.payload([String:String].self), data["id"] == videoID {
                videoJob?.cancel()
                videoID = nil
            }
        case EventType.videoRequest:
            guard config.ownerToken != nil, brainVerified, config.mode == .background,
                  config.targetApp == nil, !stopped, let playYouTube,
                  let data = try? env.payload([String:String].self),
                  let id = data["id"], let title = data["title"], !title.isEmpty, title.count <= 180 else { return }
            videoJob?.cancel()
            videoID = id
            videoJob = Task { @MainActor [weak self] in
                let another = data["another"] == "yes"
                let (result, verified) = await playYouTube(title, another ? Set(self?.verifiedVideos ?? []) : [])
                guard let self, !Task.isCancelled, !self.stopped, self.videoID == id else { return }
                self.videoID = nil
                if result == "playing", let verified {
                    if !another { self.verifiedVideos.removeAll() }
                    self.verifiedVideos = Array((self.verifiedVideos + [verified]).suffix(20))
                }
                self.send(EventType.videoResult, ["id":id,"result":result])
            }
        case EventType.sessionCreated:
            guard !brainVerified else { return }  // one per session
            if let c = try? env.payload(SessionCreated.self), created(c) {
                sessionID = c.session
                seenCmds.reset()  // a new session numbers its commands from 1 again
                events.connected(c)
            }
        case EventType.labelUpdated:
            if let l = try? env.payload(LabelUpdated.self) {
                // The first response can take seconds. A confirmation
                // is waiting for the user to click or type.
                if let pendingClose, overlay?.model.confirm?.id == pendingClose.id,
                   l.label == "Listening" || l.label == "Idle" { return }
                let wasPlanning = planning
                planning = l.label == "Thinking" || l.label == "Working"
                capturer?.setRate(captureRate)
                if planning && !wasPlanning { readFrontElements() }
                if l.label == "Listening" || l.label == "Idle" { actedInTask = false }
                if l.label == "Paused" || l.label == "Listening" {
                    takeoverPending = false
                    halt(nack: nil)
                }
                overlay?.model.setLabel(Self.shownLabel(l.label, microphoneOpen: microphoneCapturing), detail: l.detail)
                events.label(l)
            }
        case EventType.commands:
            guard !takeoverPending else { return }  // old commands may still be in flight
            if let c = try? env.payload(CommandsEvent.self) {
                // A command delivered again never runs twice; the brain
                // already has (or will get) the first run's result.
                let fresh = c.cmds.filter { cmd in
                    if seenCmds.take(cmd.cmd_id) { return true }
                    events.log("cmd \(cmd.cmd_id): delivered again, not run")
                    return false
                }
                queue += fresh.map { var w = $0; if w.frame_seq == nil { w.frame_seq = c.frame_seq }; return w }
                pump()
            }
        case EventType.safetyStarted, EventType.safetyFinished:
            if let s = try? env.payload(SafetyEvent.self) {
                if env.type == EventType.safetyStarted { preview(s) }
                events.safety(s, env.type == EventType.safetyFinished)
                // Blocked, or allowed and then not sent after all (stale target,
                // repeat guard): no click comes, so the Drop goes back now.
                if s.outcome == "block" || s.withdrawn == true { overlay?.model.cancelPreview() }
                if s.outcome == "block" { overlay?.model.showError(s.reason ?? "Blocked for safety") }  // showError fits it in 40
            }
        case EventType.confirmRequest:
            guard !takeoverPending else { return }
            if let r = try? env.payload(ConfirmRequest.self) { confirm(r) }
        case EventType.inkDraw:
            if let i = try? env.payload(InkDraw.self) { ink(i) }
        case EventType.say:
            if let s = try? env.payload(SayEvent.self) { say(s.text) }
        case EventType.taskUpdated:
            if let t = try? env.payload(TaskUpdated.self) {
                if t.state == "done", overlay?.model.state != .error { overlay?.model.set(state: .done) }
                events.task(t)
            }
        case EventType.axQuery:
            if let q = try? env.payload(AXQuery.self) { answerAX(q) }
        case EventType.liveState:
            if let l = try? env.payload(LiveState.self) {
                live = l.on ? l : nil
                capturer?.setRate(captureRate)
                if l.on, l.provider == "local:stream", config.onDeviceSpeech != nil, config.ownerToken != nil, brainVerified {
                    liveDecoder.enable(config.speechLocale) { [weak self] text in
                        DispatchQueue.main.async {
                            guard let self, !self.stopped, self.live?.provider == "local:stream" else { return }
                            self.decoderPreview?(text)
                        }
                    }
                } else { liveDecoder.disable() }
                if !l.on { voice.flush() }
                overlay?.model.set(state: l.on && config.sendsMicrophone ? .listening : .idle)
                if let e = l.error { overlay?.model.showError(e) }
                events.liveState(l)
            }
        case EventType.liveQueue:
            guard brainVerified, config.ownerToken != nil,
                  let state = try? env.payload(LiveQueueState.self) else { return }
            events.liveQueue(state)
        case EventType.liveTranscript:
            if let t = try? env.payload(LiveTranscript.self) {
                if t.role == "user" { overlay?.model.transcript(t.text) } else { overlay?.model.say(t.text) }
                events.liveTranscript(t)
            }
        case EventType.liveVision:
            if let v = try? env.payload(LiveVision.self) { events.liveVision(v) }
        case EventType.liveActivity:
            if let a = try? env.payload(LiveActivity.self) {
                if a.interrupted == true { voice.flush() }
                if a.who == "user", a.active, !busy { overlay?.model.set(state: .listening) }
                events.liveActivity(a)
            }
        case EventType.clockReport:
            if let c = try? env.payload(ClockReport.self) { events.clock(c) }
        case EventType.error:
            if var e = try? env.payload(ErrorEvent.self) {
                if modelKeyLocked && e.message.hasPrefix("No key for Gemini.") {
                    e.message = "Add your Gemini API key in Settings → Models."
                }
                if e.code == "audio", e.speech_fallback == true, config.onDeviceSpeech != nil {
                    let pcm = talk.take()
                    if !pcm.isEmpty {
                        Task { await self.transcribeOnDevice(pcm, after: e) }
                        return
                    }
                }
                if e.code == "insert" || e.code == "bad_event" { insertPending = false }  // that Insert will not come down
                // A plain line that fits; the app puts the whole reason in the answer card.
                overlay?.model.showError(CompanionNotice.error(code: e.code, message: e.message).short)
                events.error(e)
            }
        default:
            events.log("unhandled event \(env.type)")
        }
    }

    /// The gate is deciding a line that acts at a point: fly the Drop there
    /// now, so the user sees where it will act before the decision lands.
    /// Feedback only: nothing is posted until the line itself arrives, and
    /// the preview lands with no click ripple. A block, a declined or timed
    /// out confirmation, a withdrawn line or Stop takes it back
    /// (`BuddyModel.cancelPreview`).
    func preview(_ s: SafetyEvent) {
        guard !takeoverPending, !stopped, config.flyToTargets, let o = overlay,
              let p = Self.previewPoint(s, mapping: s.frame_seq.flatMap { frames[$0] } ?? latest) else { return }
        o.model.preview(to: p)
    }

    /// The global point a `computer.safety.started` target names, or nil.
    static func previewPoint(_ s: SafetyEvent, mapping: Mapping?) -> CGPoint? {
        guard let t = s.target, let m = mapping, t.x.isFinite, t.y.isFinite else { return nil }
        let g = m.toGlobal(t.x, t.y)
        return CGPoint(x: g.x, y: g.y)
    }

    /// The pill waits the shorter of the brain's countdown and Settings.
    /// A missing or nonsense value falls back to the 10 s cap.
    static func confirmWait(requested: Double, limit: Double) -> Double {
        let cap = limit.isFinite && limit > 0 ? limit : 10
        let asked = requested.isFinite && requested > 0 ? requested : cap
        return min(asked, cap)
    }

    func confirm(_ r: ConfirmRequest) {
        if let o = overlay {
            o.model.requestConfirm(id: r.confirm_id, summary: r.summary,
                                   // A question that belongs to no command can wait for the user.
                                   countdown: Self.confirmWait(requested: r.countdown_s, limit: r.cmd_id == nil ? 60 : confirmCountdown))
        } else {
            let ok = config.autoConfirm ?? false
            events.log("confirmation \(ok ? "approved" : "denied") by --confirm policy")
            send(EventType.confirmReply, ConfirmReply(confirmID: r.confirm_id, approved: ok))
        }
    }

    func ink(_ i: InkDraw) {
        guard let o = overlay, let m = latest else { return }
        let x = i.params["x"]?.double ?? 0, y = i.params["y"]?.double ?? 0
        let w = i.params["w"]?.double ?? i.params["r"].map { ($0.double ?? 10) * 2 } ?? 40
        let h = i.params["h"]?.double ?? w
        let a = m.toGlobal(x, y), b = m.toGlobal(x + w, y + h)
        let color = Theme.Palette.canopy
        o.model.draw(.init(shape: i.shape, rect: CGRect(x: a.x, y: a.y, width: b.x - a.x, height: b.y - a.y), color: color,
                           until: BuddyModel.now + Double(i.ttl_ms ?? 1200) / 1000, text: i.params["text"]?.string,
                           clip: inkClip(m)))
    }

    /// A `say` line: the bubble, and the voice unless Live is talking itself.
    func say(_ text: String) {
        if config.mode != .background || config.targetApp != nil || workPreview == nil {
            overlay?.model.say(text)
        }
        if !stopped && (live == nil || (live?.provider == "local:stream" && speakLive)) { speaker?.speak(text) }
        events.say(text)
    }

    /// Where ink may land: the target app's windows (the process the capture
    /// is bound to), else the frame's area. Global points.
    func inkClip(_ m: Mapping?) -> [CGRect]? {
        if config.targetApp != nil {
            guard let pid = capturer?.bound?.pid else { return m.map { [Self.area($0)] } ?? [] }
            return ScreenCapturer.windowBounds(pid: pid).map { CGRect(x: $0.x, y: $0.y, width: $0.w, height: $0.h) }
        }
        return m.map { [Self.area($0)] }
    }

    static func area(_ m: Mapping) -> CGRect {
        CGRect(x: m.display.x, y: m.display.y, width: m.display.widthPt, height: m.display.heightPt)
    }

    /// Point and draw lines: what they show, in global points (pure, testable).
    /// `area`: the element's frame for `#N` lines; `bounds`: its display.
    static func mark(for c: Command, mapping m: Mapping?, area: CGRect? = nil, at center: CGPoint? = nil,
                     bounds: CGRect? = nil) -> GuideMark? {
        func g(_ x: Int, _ y: Int) -> CGPoint? { m.map { let p = $0.toGlobal(Double(x), Double(y)); return CGPoint(x: p.x, y: p.y) } }
        switch c {
        case .pointAt(let x, let y, let label):
            guard let p = g(x, y) else { return nil }
            return GuideMark(kind: "point", point: p, rect: CGRect(origin: p, size: .zero), label: label)
        case .pointElement(_, let label):
            guard let p = center else { return nil }
            return GuideMark(kind: "point", point: p, rect: area ?? CGRect(origin: p, size: .zero), label: label)
        case .draw(let d):
            guard let place = DrawGeometry.place(d, mapping: m, element: d.element != nil ? area : nil, bounds: bounds) else {
                return d.shape == .answer || d.shape == .erase ? GuideMark(kind: d.shape.rawValue, label: d.text ?? d.id) : nil
            }
            let point = d.shape == .arrow || d.shape == .line ? place.points.last : place.anchor
            return GuideMark(kind: d.shape.rawValue, point: point, rect: place.rect, label: d.text)
        case .clearInk:
            return GuideMark(kind: "clear")
        default:
            return nil
        }
    }

    /// Show a point or `clear`. The overlay flies, the real pointer never moves.
    /// Draw lines go through `runDraw`, which can refuse them.
    func show(_ c: Command, mapping: Mapping?, outcome out: ExecOutcome) {
        guard let mark = Self.mark(for: c, mapping: mapping, area: out.area, at: out.cursor) else { return }
        events.guide(mark)
        guard let o = overlay else { return }
        let store = o.drawing.store
        let now = BuddyModel.now
        switch mark.kind {
        case "clear":
            o.model.clearInk()
            store.clear(byUser: false)
        case "point":
            guard let p = mark.point else { return }
            o.model.point(to: p)
            var below = p.y + 34  // under the companion, which lands on the point
            if let r = mark.rect, r.width > 2, r.height > 2 {  // an element: outline it too
                try? store.add(DrawItem(spec: DrawSpec(shape: .box), place: DrawPlacement(rect: r.insetBy(dx: -4, dy: -4)), start: now))
                below = max(below, r.maxY + 8)
            }
            if let label = mark.label, !label.isEmpty {
                try? store.add(DrawItem(spec: DrawSpec(shape: .label, text: label),
                                        place: DrawPlacement(rect: CGRect(origin: p, size: .zero), anchor: CGPoint(x: p.x, y: below)),
                                        start: now))
            }
        default:
            break
        }
    }

    /// A draw line: place it, check it (drawing paused, password fields,
    /// limits), show it, then acknowledge. A refusal is an ordinary error
    /// (draw_secure_field, draw_limit, draw_paused); the brain only tells the
    /// model, the run goes on.
    func runDraw(_ cmd: WireCommand, _ spec: DrawSpec, mapping: Mapping?, element: (node: AXNode, frame: CGRect)?, ticket: UUID) {
        func done(_ out: ExecOutcome) { if generation == ticket { finish(cmd, out) } }
        guard let o = overlay else {
            done(ExecOutcome(ok: true, via: "overlay", postedAt: clock.now()))
            return
        }
        let store = o.drawing.store
        if spec.shape == .erase {
            if let name = spec.id {
                store.erase(name: name)
            } else if let place = DrawGeometry.place(spec, mapping: mapping) {
                store.erase(touching: place.rect)
            }
            events.guide(GuideMark(kind: "erase", label: spec.id))
            done(ExecOutcome(ok: true, via: "overlay", postedAt: clock.now()))
            return
        }
        let pointer = Displays.pointer
        let displays = Displays.all()
        var guess = pointer
        if let e = element {
            guess = CGPoint(x: e.frame.midX, y: e.frame.midY)
        } else if let m = mapping, spec.nums.count >= 2 {
            let g = m.toGlobal(Double(spec.nums[0]), Double(spec.nums[1]))
            guess = CGPoint(x: g.x, y: g.y)
        }
        let bounds = OverlayGeometry.display(for: guess, in: displays).map(OverlayGeometry.frame(of:))
        let placed = DrawGeometry.place(spec, mapping: mapping, element: element?.frame, bounds: bounds)
            ?? (spec.shape == .answer ? DrawPlacement(rect: CGRect(origin: pointer, size: .zero), anchor: pointer) : nil)
        guard let place = placed else {
            done(ExecOutcome(ok: false, error: "no_frame_mapping", via: "none"))
            return
        }
        if store.paused {
            done(ExecOutcome(ok: false, error: "draw_paused: the user turned drawing off", via: "none"))
            return
        }
        let target = config.targetApp
        let free = spec.shape == .answer && spec.nums.isEmpty && element == nil
        let center = CGPoint(x: place.rect.midX, y: place.rect.midY)
        axWork.async { [weak self] in
            // The window it sits on (it follows that window), and that app's
            // password fields: frames only, never values, never sent.
            guard let self else { return }
            let pid = target.flatMap { Apps.find($0)?.processIdentifier } ?? element?.node.pid
            let found = free ? (window: nil, fields: []) : self.drawLookup(center, pid, element == nil)
            let win = found.window
            let covers = SecureFields.covers(place, shape: spec.shape, fields: found.fields)
            DispatchQueue.main.async {
                guard self.generation == ticket else { return }
                if covers {
                    done(ExecOutcome(ok: false, error: "draw_secure_field: never drawn over a password field", via: "none"))
                    return
                }
                var start = BuddyModel.now
                var drawTime = 0.45
                if spec.shape.isInk || spec.shape == .stroke {
                    let speed = Double(spec.speed ?? (spec.shape == .marker ? 900 : spec.shape == .stroke ? 1400 : 700))
                    drawTime = Polyline.duration(place.points, speed: speed)
                    if spec.shape.isInk { start += o.model.trace(place.points, duration: drawTime) }
                }
                let item = DrawItem(spec: spec, place: place, start: start, drawTime: drawTime, window: win?.id,
                                    onElement: element != nil)
                do {
                    try store.add(item, element: element?.node)
                } catch DrawError.limit(let why) {
                    done(ExecOutcome(ok: false, error: why, via: "none"))
                    return
                } catch {
                    done(ExecOutcome(ok: false, error: "draw_limit", via: "none"))
                    return
                }
                if let w = win { o.drawing.anchor(window: w.id, origin: w.origin) }
                self.events.guide(GuideMark(kind: spec.shape.rawValue,
                                            point: spec.shape == .arrow || spec.shape == .line ? place.points.last : place.anchor,
                                            rect: place.rect, label: spec.text))
                done(ExecOutcome(ok: true, via: "overlay", postedAt: self.clock.now(), cursor: place.anchor))
            }
        }
    }

    // MARK: - Commands

    /// Run queued commands one at a time; acknowledge each.
    func pump() {
        guard inFlight == nil, !queue.isEmpty else { return }
        let cmd = queue.removeFirst()
        inFlight = cmd
        busy = true
        // An Insert's `type` line, checked before any backend is picked.
        if insertPending, case .type? = CommandParser.parse(cmd.line)?.command {
            insertPending = false
            let mode = cmd.mode.flatMap(InputMode.init(rawValue:)) ?? config.mode
            if let refusal = Self.insertRefusal(mode: mode, targetApp: config.targetApp, targetFrontmost: targetFrontmost()) {
                finish(cmd, ExecOutcome(ok: false, error: refusal, via: "none"))
                return
            }
        }
        guard let backend = backend(for: cmd) else {
            finish(cmd, ExecOutcome(ok: false, error: "mode_unavailable", via: "none"))
            return
        }
        let ticket = generation
        let mapping = cmd.frame_seq.flatMap { frames[$0] } ?? latest
        let parsed = CommandParser.parse(cmd.line, width: mapping?.shotW, height: mapping?.shotH)
        guard let p = parsed, let command = p.command else {
            var reason = "unparsed"
            if case .rejected(let r)? = parsed?.result { reason = r }
            finish(cmd, ExecOutcome(ok: false, error: "bad_command: \(reason)", via: "none"))
            return
        }
        if command.element != nil {
            runElement(cmd, command, backend: backend, ticket: ticket)
            return
        }
        if case .copyRegion = command {
            // No screen point to act on, so no stale check: the picture is the
            // frame region the model chose, cut by the brain.
            finish(cmd, backend.copyPicture(cmd.image.flatMap { Data(base64Encoded: $0.png) }))
            return
        }
        // inspect posts no input, and the brain cuts its zoom from the turn's
        // own frame: a screen that changed since is not a reason to fail it
        // (public #938).
        let readsItsFrame: Bool = { if case .inspect = command { return true } else { return false } }()
        if !readsItsFrame, let pt = command.point, history.isStale(seq: cmd.frame_seq, now: clock.now(), point: pt) {
            finish(cmd, ExecOutcome(ok: false, error: "stale_target", via: "none"))
            return
        }
        // Never block the serial input queue (and therefore Stop) on a wait.
        if case .wait(let ms) = command {
            DispatchQueue.main.asyncAfter(deadline: .now() + .milliseconds(ms)) { [weak self] in
                guard let self, self.generation == ticket else { return }
                self.finish(cmd, ExecOutcome(ok: true, via: "noop", postedAt: self.clock.now()))
            }
            return
        }
        if command.isShow {
            // Point and ink: the executor checks the mode (and posts nothing),
            // then the overlay shows it; the ack does not wait for the flight.
            let out = backend.execute(command, mapping: mapping)
            if out.ok, case .draw(let d) = command {
                runDraw(cmd, d, mapping: mapping, element: nil, ticket: ticket)
                return
            }
            if out.ok { show(command, mapping: mapping, outcome: out) }
            finish(cmd, out)
            return
        }
        // The action runs now; the Drop flies to the target alongside it.
        if let pt = command.point, let m = mapping, let o = overlay, config.flyToTargets {
            let g = m.toGlobal(Double(pt.x), Double(pt.y))
            o.model.fly(to: CGPoint(x: g.x, y: g.y))
        }
        work.async { [weak self] in
            // Stopped while this waited on the queue: post nothing.
            guard let self, self.generation == ticket else { return }
            let out = backend.execute(command, mapping: mapping)
            DispatchQueue.main.async {
                guard self.generation == ticket else { return }
                self.finish(cmd, out)
            }
        }
    }

    /// What the brain gets for one command: `error` and `observed` only,
    /// never `localNote`.
    /// `press #N` and friends: resolve N in the table the brain named, then
    /// re-read and act on the executor's queue (never on the main thread).
    func runElement(_ cmd: WireCommand, _ command: Command, backend: Executor, ticket: UUID) {
        guard let ref = cmd.element, ref.n == command.element, let entry = tables.lookup(table: ref.table, n: ref.n) else {
            // An unknown or dropped table: the brain replans on a newer one.
            finish(cmd, ExecOutcome(ok: false, error: "stale_target", via: "none"))
            return
        }
        let mapping = latest
        if let o = overlay, let c = entry.snapshot.center, config.flyToTargets, !command.isShow {
            o.model.fly(to: CGPoint(x: c.x, y: c.y))
        }
        work.async { [weak self] in
            // Stopped while this waited on the queue: post nothing.
            guard let self, self.generation == ticket else { return }
            let out = backend.executeElement(command, node: entry.ref, expected: entry.snapshot, mapping: mapping,
                                             axOnly: cmd.ax_only == true)
            DispatchQueue.main.async {
                guard self.generation == ticket else { return }
                if out.ok, case .draw(let d) = command, let area = out.area {
                    self.runDraw(cmd, d, mapping: mapping, element: (entry.ref, area), ticket: ticket)
                    return
                }
                if out.ok, command.isShow { self.show(command, mapping: mapping, outcome: out) }
                self.finish(cmd, out)
            }
        }
    }

    func commandResult(_ cmd: WireCommand, _ out: ExecOutcome) -> CommandResult {
        var obs = out.observedJSON
        if case .object(var o) = obs, !out.planned.isEmpty, config.mode == .dryRun {
            o["planned"] = .array(out.planned.prefix(12).map { .string($0.describe) })
            obs = .object(o)
        }
        return CommandResult(cmdID: cmd.cmd_id, ok: out.ok, at: out.postedAt ?? clock.now(), error: out.error, observed: obs)
    }

    func finish(_ cmd: WireCommand, _ out: ExecOutcome) {
        guard inFlight?.cmd_id == cmd.cmd_id else { return }  // NACKed meanwhile
        inFlight = nil
        busy = !queue.isEmpty
        lastRanCmd = cmd.cmd_id
        if out.ok, FrontElements.acted(via: out.via) {
            // An app opened behind the user: the work goes on in its window.
            if config.mode == .background, config.targetApp == nil, planning, ["app", "url"].contains(out.observed["open"]) { followOpened() }
            actedInTask = out.observed["open"] != "folder"  // a folder opens in Finder, not in the app used before
        }
        send(EventType.commandResults, CommandResults(results: [commandResult(cmd, out)]))
        // The local note may name another app: log and show it, never send it.
        // While the model may see Bossmouse the pill can land in a frame, so
        // it then shows the error without the name.
        if let note = out.localNote {
            events.log("cmd \(cmd.cmd_id): \(note)")
            if let o = overlay { o.model.showError(o.visibleToCapture ? "Blocked by another app" : note) }
        }
        if out.error == Executor.inputNotAllowed, !askedForInput {
            askedForInput = true  // once per session: open the switch that is off
            events.log("Accessibility is off for this copy of Bossmouse: clicks and keys are dropped by macOS")
            overlay?.model.showError("Allow Accessibility for Bossmouse")
            if let pane = URL(string: "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility") {
                NSWorkspace.shared.open(pane)
            }
        }
        events.commandDone(cmd, out)
        if !queue.isEmpty {
            DispatchQueue.main.async { [weak self] in self?.pump() }
        }
    }

    // MARK: - Stop paths

    func userInput(_ d: InputArbiter.Decision) {
        switch d {
        case .ignore: return
        case .interrupt: halt(nack: .userInput)
        case .killAll:
            halt(nack: .escape)
            stopped = true
            overlay?.model.set(state: .paused, text: "Stopped")
        }
    }

    public func userStop() {
        stopped = true
        halt(nack: .escape)
    }

    /// Cancel pending work, release held input, tell the brain.
    func halt(nack scope: NackScope?) {
        liveDecoder.disable()
        if scope != .userInput { pendingClose = nil }
        if scope != .userInput {
            videoJob?.cancel()
            videoID = nil
        }
        let interruptPlan = scope == .userInput && config.interruptsOnInput && planning && !takeoverPending
        planning = false
        overlay?.model.cancelPreview()  // nothing previewed runs after a stop
        let ids = ([inFlight] + queue.map { Optional($0) }).compactMap { $0?.cmd_id }
        queue.removeAll()
        insertPending = false
        if scope == .escape {
            voice.flush()
            escapePressed()
        }
        inFlight = nil
        busy = false
        generation = UUID()
        let released = work.sync {
            simulation.releaseAll()
            return executor.releaseAll()
        }
        guard let scope else { return }
        if interruptPlan || !ids.isEmpty || scope == .escape || !released.isEmpty {
            if scope == .userInput { takeoverPending = true }
            send(EventType.inputNack, InputNack(scope: scope, cmdIDs: ids, released: released))
            events.log("nack \(scope.rawValue) cmds=\(ids) released=\(released)")
        }
    }

    /// Release held keys and buttons if the process dies with them down.
    func installCrashRelease() {
        ClientSession.current = self
        atexit { ClientSession.current?.executor.releaseAll() }
        for sig in [SIGINT, SIGTERM, SIGHUP] {
            signal(sig) { s in
                ClientSession.current?.executor.releaseAll()
                signal(s, SIG_DFL)
                raise(s)
            }
        }
    }

    nonisolated(unsafe) static weak var current: ClientSession?
}
