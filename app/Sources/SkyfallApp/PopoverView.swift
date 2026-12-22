import SkyfallClient
import SkyfallCore
import SwiftUI

/// Menu-bar popover: ask, pick a mode, watch the steps. Width 360.
struct PopoverView: View {
    @ObservedObject var state: AppState
    var openSettings: () -> Void = {}
    var openHistory: () -> Void = {}
    /// The tallest the box may be on the screen it opens on
    /// (`CommandBox.maxHeight`); nil for previews and `--shot` renders.
    var collapse: () -> Void = {}
    var maximumHeight: CGFloat?
    @ViewState private var activityHeight: CGFloat = 0
    @FocusState var askFocused: Bool
    @State private var queueEntry = ""
    @State private var editingNext: String?

    /// The controller for the popover or the floating window. AppKit places
    /// the popover from the view's size when the controller is attached, so
    /// the measured size is set first: a size that changed after placing
    /// pushed the box past the screen edge or under the menu bar (#854, #1007).
    func makeController() -> NSHostingController<PopoverView> {
        let host = NSHostingController(rootView: self)
        host.sizingOptions = [.preferredContentSize]
        host.view.setFrameSize(host.preferredContentSize)
        return host
    }

    var body: some View {
        VStack(spacing: 0) {
            header.padding(.horizontal, 14).padding(.top, 12).padding(.bottom, 10)
            if let note = state.brainNote, state.status != .connected {
                brainProblem(note).padding(.horizontal, 14).padding(.bottom, 10)
            }
            if state.status == .connected {
                sending.padding(.horizontal, 14).padding(.bottom, 10)
            }
            if let offer = state.modelOffer {
                modelOffer(offer).padding(.horizontal, 14).padding(.bottom, 10)
            }
            if state.lockedModelAccount != nil {
                HStack {
                    Text(state.live ? "Stop Live to unlock the saved key" : "Saved key needs access").font(T.caption)
                    Spacer()
                    Button(state.unlockLabel) { state.unlockSelectedModel() }
                        .help("Read the saved key for this session.")
                        .disabled(state.unlockingModel || state.current != nil || state.live)
                }.padding(.horizontal,14).padding(.bottom,8)
            }
            askField.padding(.horizontal, 14)
            if !state.live { talkHint.padding(.horizontal, 14).padding(.top, 6) }
            if state.localLive || (state.mode == .background && state.sharedApp == nil) {
                if !state.localLive || state.waitingForWake {
                    Toggle(isOn: Binding(get: { state.waitingForWake }, set: { enabled in
                        state.setHandsFree(enabled, waitForWake: enabled)
                        if enabled && state.waitingForWake { collapse() }
                    })) {
                        VStack(alignment: .leading, spacing: 3) {
                            Text(state.waitingForWake ? "Mic on · Waiting for “Hey Skyfall”" : "Hey Skyfall")
                                .font(.system(size: 12, weight: .semibold))
                            Text("Listen on this Mac. Anyone nearby can start Live. After wake, commands and screen context go to your planner until you turn Live off.")
                                .font(T.caption).foregroundStyle(P.ink2).fixedSize(horizontal: false, vertical: true)
                        }
                    }.toggleStyle(.switch).controlSize(.small).padding(.horizontal, 14).padding(.top, 8)
                    .disabled(!state.waitingForWake && (state.listening || state.speechModel.isEmpty || state.status != .connected || !state.disclosureAccepted))
                }
                if !state.waitingForWake {
                Toggle(isOn: Binding(get: { state.localLive }, set: { enabled in
                    state.setHandsFree(enabled)
                    if state.localLive == enabled { collapse() }
                })) {
                    VStack(alignment: .leading, spacing: 3) {
                        Text("Live").font(.system(size: 12, weight: .semibold))
                        if state.localLive {
                            TimelineView(.periodic(from: .now, by: 0.5)) { tick in
                                Text(state.liveHealth(now: tick.date)).font(T.caption).foregroundStyle(P.canopy)
                            }
                            if !state.liveHeard.isEmpty {
                                Text(state.liveHeard).lineLimit(2).font(T.caption).foregroundStyle(P.ink2)
                            }
                        } else {
                            Text(state.speechModel.isEmpty ? "Select a local model in Settings → Voice." :
                                "Listen until stopped. Nearby voices can start tasks. Commands and screen context go to your planner.")
                                .font(T.caption).foregroundStyle(P.ink2).fixedSize(horizontal: false, vertical: true)
                        }
                    }
                }.toggleStyle(.switch).controlSize(.small).padding(.horizontal, 14).padding(.top, 8)
                .disabled(!state.localLive && (state.listening || state.speechModel.isEmpty || state.status != .connected || !state.disclosureAccepted))
                }
            }
            if let note = state.talkMovedNote ?? state.shortcutNote {
                shortcutNotice(note, dismissable: state.talkMovedNote != nil).padding(.horizontal, 14).padding(.top, 6)
            }
            if let note = state.updateNote {
                updateNotice(note).padding(.horizontal, 14).padding(.top, 6)
            }
            mode.padding(.horizontal, 14).padding(.top, 10).padding(.bottom, 12)
            if maximumHeight != nil {
                // Its natural height until the screen runs out; then only the
                // answer, the steps and Recent scroll, and the controls stay.
                ScrollView {
                    activity.onGeometryChange(for: CGFloat.self, of: { $0.size.height }) { activityHeight = $0 }
                }
                .frame(idealHeight: activityHeight, maxHeight: activityHeight)
                .scrollBounceBehavior(.basedOnSize)
            } else {
                activity
            }
            Divider().overlay(P.hairline)
            footer.padding(.horizontal, 14).padding(.vertical, 9)
        }
        .frame(width: 360)
        .frame(maxHeight: maximumHeight)
        .fixedSize(horizontal: false, vertical: true)
         .background(Color.black)
        .clipShape(RoundedRectangle(cornerRadius: 20, style: .continuous))
        .overlay(RoundedRectangle(cornerRadius: 20, style: .continuous).strokeBorder(.white.opacity(0.13)))
        .tint(P.canopy)
        .environment(\.colorScheme, .dark)
        .onExitCommand(perform: collapse)
    }

    private var activity: some View {
        VStack(spacing: 0) {
            if state.live && !state.waitingForWake {
                Divider().overlay(P.hairline)
                liveQueueCard.padding(14)
            }
            if !state.workDrafts.isEmpty || !state.proposedWork.isEmpty || !state.scheduledWork.isEmpty {
                workCards
            }
            if let a = state.answer {
                Divider().overlay(P.hairline)
                answerCard(a).padding(14)
            }
            if let t = state.current {
                Divider().overlay(P.hairline)
                now(t).padding(14)
            }
            Color.clear.frame(height: 1)
        }
    }

    private var liveQueueCard: some View {
        let queue = state.liveQueue
        let pending = queue?.pending ?? []
        return VStack(alignment: .leading, spacing: 8) {
            HStack {
                Label("Live queue", systemImage: "list.bullet.rectangle")
                    .font(T.callout).foregroundStyle(P.canopy)
                Spacer()
                if !(queue?.running.isEmpty ?? true) || !pending.isEmpty {
                    Button("Stop work") { state.session?.stopLiveQueue() }
                        .controlSize(.small)
                        .help("Stop current Live work and clear the waiting tasks.")
                }
            }
            if let running = queue?.running, !running.isEmpty {
                Text("Running · " + running).font(T.caption).lineLimit(2)
            }
            ForEach(Array(pending.enumerated()), id: \.offset) { row in
                HStack {
                    Text("\(row.offset + 1). " + row.element)
                        .font(T.caption).lineLimit(2).foregroundStyle(P.ink2)
                    Spacer(minLength: 6)
                    if row.offset == 0 {
                        Button("Edit next") {
                            editingNext = row.element
                            queueEntry = row.element
                        }.controlSize(.small)
                    }
                }
            }
            if let note = state.liveQueueError ?? queue?.note, !note.isEmpty {
                Text(note).font(T.caption).foregroundStyle(P.ink2)
                    .fixedSize(horizontal: false, vertical: true)
            }
            HStack(spacing: 6) {
                TextField(editingNext == nil ? "Add a task" : "Edit the next task", text: $queueEntry, axis: .vertical)
                    .lineLimit(1...4)
                    .textFieldStyle(.roundedBorder)
                    .accessibilityLabel(editingNext == nil ? "Add a task to the Live queue" : "Edit the next Live task")
                Button(editingNext == nil ? "Add" : "Save") {
                    let text = queueEntry.trimmingCharacters(in: .whitespacesAndNewlines)
                    if let expected = editingNext {
                        state.session?.replaceNextLiveTask(expected: expected, with: text)
                    } else {
                        let tasks = text.split(separator: "\n").map {
                            $0.trimmingCharacters(in: .whitespacesAndNewlines)
                        }.filter { !$0.isEmpty }
                        state.session?.enqueueLive(tasks)
                    }
                    queueEntry = ""
                    editingNext = nil
                }
                .disabled(queueEntry.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
                if editingNext != nil {
                    Button("Cancel") { queueEntry = ""; editingNext = nil }
                }
            }
            if editingNext == nil {
                Text("Use one line per task.").font(T.caption).foregroundStyle(P.ink2)
            }
        }
    }

    var statusText: (String, Color) {
        if state.unlockingModel { return ("Waiting for Keychain", P.hold) }
        switch state.status {
        case .off: return ("Not connected", P.ink3)
        case .connecting: return ("Connecting", P.hold)
        case .unreachable: return ("Not reachable", P.cutaway)
        case .connected:
            if state.lockedModelAccount != nil { return ("Key locked", P.hold) }
            let s = state.menuBarActivity.displayLabel
            return s == .idle ? ("Ready", P.landed) : (s.word, s.dot)
        }
    }

    /// Why the brain is not there, in plain words, with a retry.
    func brainProblem(_ note: String) -> some View {
        let failed: Bool = { if case .unreachable = state.status { return true }; return false }()
        return HStack(alignment: .top, spacing: 8) {
            if failed {
                Image(systemName: "exclamationmark.triangle.fill").font(.system(size: 11)).foregroundStyle(P.cutaway)
            } else {
                ProgressView().controlSize(.mini)
            }
            Text(note).font(T.callout).foregroundStyle(P.ink2).fixedSize(horizontal: false, vertical: true)
                .textSelection(.enabled)
            Spacer(minLength: 0)
            if failed { Button("Retry") { state.connect() }.buttonStyle(LinkButton()) }
        }
        .accessibilityElement(children: .combine)
    }

    /// The selected model cannot do real work (the Demo model, or no key):
    /// say so plainly and offer one click to a model that can.
    func modelOffer(_ offer: ModelChoice.Offer) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack(alignment: .top, spacing: 8) {
                Image(systemName: "exclamationmark.triangle.fill").font(.system(size: 11)).foregroundStyle(P.hold)
                Text(offer.note).font(T.callout).foregroundStyle(P.ink).fixedSize(horizontal: false, vertical: true)
                Spacer(minLength: 0)
            }
            .accessibilityElement(children: .combine)
            HStack(spacing: 10) {
                Button(offer.title) { if !state.acceptModelOffer() { openSettings() } }.buttonStyle(PrimaryButton())
                if offer.provider != nil {
                    Button("Other models") { openSettings() }.buttonStyle(LinkButton())
                }
            }
        }
        .padding(10)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(RoundedRectangle(cornerRadius: Theme.Radius.card).fill(P.surfaceSunken))
        .overlay(RoundedRectangle(cornerRadius: Theme.Radius.card).stroke(P.hold.opacity(0.6), lineWidth: 1))
        .onAppear { if state.chatgptSignIn == .unchecked { state.checkChatGPTPlan() } }
    }

    /// What streams, and to whom, while connected.
    var sending: some View {
        HStack(spacing: 6) {
            Circle().fill(P.canopy).frame(width: 6, height: 6)
            Text(state.sendingText).font(T.callout).foregroundStyle(P.ink2).lineLimit(2)
            Spacer(minLength: 0)
        }
        .accessibilityElement(children: .combine)
    }

    var header: some View {
        HStack(spacing: 8) {
            Image(systemName: "waveform").font(T.headline).foregroundStyle(P.canopy)
            Text("Skyfall").font(T.headline).foregroundStyle(P.ink)
            Spacer()
            HStack(spacing: 5) {
                Circle().fill(statusText.1).frame(width: 6, height: 6)
                Text(statusText.0).font(T.caption).foregroundStyle(statusText.1)
            }
            .accessibilityElement(children: .combine)
            Button(action: openSettings) {
                Image(systemName: "gearshape").font(.system(size: 13)).foregroundStyle(P.ink2).frame(width: 24, height: 24)
            }
            .buttonStyle(.plain)
            .accessibilityLabel("Settings")
            Button(action: collapse) {
                Image(systemName: "chevron.up").font(T.label).foregroundStyle(P.ink2).frame(width: 24, height: 24)
            }.buttonStyle(.plain).accessibilityLabel("Collapse Skyfall").help("Collapse (Esc)")
        }
    }

    private func submitDraft() {
        guard !state.draft.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else { return }
        state.ask(state.draft)
        if state.draft.isEmpty { collapse() }
    }

    var askField: some View {
        HStack(spacing: 8) {
            Image(systemName: (state.live || state.listening) ? "mic.fill" : "mic.slash")
                .foregroundStyle((state.live || state.listening) ? P.canopy : P.ink2)
                .frame(width: 28, height: 28).help("Hold ⌃⌥K to talk")
            Menu {
                ForEach(["Draft a professional email about ", "Search Gmail for ", "Write a LinkedIn post about ",
                         "In Photoshop, duplicate the layer and ", "In Canva, design a ",
                         "Write a Python function to validate a date", "Remind me to review the draft tomorrow at 9 AM", "Schedule open Canva in 10 minutes"], id: \.self) { prompt in
                    Button(prompt) { state.draft = prompt; askFocused = true }
                }
            } label: { Image(systemName: "plus.circle").foregroundStyle(P.canopy) }
                .menuStyle(.borderlessButton).menuIndicator(.hidden).fixedSize().help("Start a task")
            TextField("Ask Skyfall to do something", text: $state.draft)
                .textFieldStyle(.plain)
                .font(T.body)
                .foregroundStyle(P.ink)
                .focused($askFocused)
                .onSubmit { submitDraft() }
            if !state.draft.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
                Button { submitDraft() } label: {
                    Image(systemName: "arrow.up.circle.fill").font(.system(size: 22)).foregroundStyle(P.canopy)
                }.buttonStyle(.plain).accessibilityLabel("Send")
            }
        }
        .padding(.leading, 6)
        .padding(.trailing, 8)
        .frame(height: 40)
        .background(RoundedRectangle(cornerRadius: Theme.Radius.field).fill(P.surfaceSunken))
        .overlay(RoundedRectangle(cornerRadius: Theme.Radius.field).stroke(askFocused ? P.canopy.opacity(0.6) : P.hairline, lineWidth: askFocused ? 1.5 : 0.5))
    }

    /// The talk shortcut, in words, right under the field (users asked for a
    /// shortcut that already existed), plus the instant commands.
    var talkHint: some View {
        HStack(spacing: 6) {
            Text(state.listening ? "Release to send" : "Hold").font(T.caption).foregroundStyle(P.ink2)
            if !state.listening {
                Keycap(text: state.companion.talk.display)
                Text("to talk").font(T.caption).foregroundStyle(P.ink2)
            }
            Spacer()
            Text(state.listening ? "Mic on" : "Mic off").font(T.caption).foregroundStyle((state.live || state.listening) ? P.canopy : P.ink2)
        }
        .accessibilityElement(children: .combine)
        .accessibilityLabel("Talk shortcut: hold \(state.companion.talk.words), from any app")
    }

    /// Under the talk hint: the shortcut was changed for this Mac, or the
    /// chosen one is held by macOS or another app (also in Settings > Shortcuts).
    func shortcutNotice(_ note: String, dismissable: Bool) -> some View {
        HStack(alignment: .top, spacing: 6) {
            Image(systemName: "keyboard").font(.system(size: 10)).foregroundStyle(P.hold)
            Text(note).font(T.caption).foregroundStyle(P.ink2).fixedSize(horizontal: false, vertical: true)
            Spacer(minLength: 0)
            if dismissable {
                Button("OK") { state.talkMovedNote = nil }.buttonStyle(LinkButton())
            } else {
                Button("Change") { openSettings() }.buttonStyle(LinkButton())
            }
        }
    }

    /// The opt-in daily check found a newer release: it only tells, the user downloads.
    func updateNotice(_ note: String) -> some View {
        HStack(alignment: .top, spacing: 6) {
            Image(systemName: "arrow.down.circle").font(.system(size: 10)).foregroundStyle(P.sky)
            Text(note).font(T.caption).foregroundStyle(P.ink2).fixedSize(horizontal: false, vertical: true)
            Spacer(minLength: 0)
            Button("Download…") { state.openUpdate() }.buttonStyle(LinkButton())
            Button("Later") { state.updateNote = nil }.buttonStyle(LinkButton())
        }
        .accessibilityElement(children: .contain)
    }

    var mode: some View {
        VStack(alignment: .leading, spacing: 7) {
            ModeSegments(mode: $state.mode, driveAllowed: state.driveConsent)
            Text(BrainLaunch.provider(named: state.provider).scripted && state.mode != .guide
                 ? "The Demo model always runs as a dry run (or Guide): it plans and clicks nothing."
                 : state.mode.note).font(T.callout).foregroundStyle(P.ink2)
                .animation(Theme.Motion.snappy, value: state.mode)
        }
    }

    /// The latest answer in words: copy it, or type it into the field you were in.
    func answerCard(_ text: String) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            SectionHeader(text: state.answerIsProblem ? "What happened" : "Answer",
                          trailing: AnyView(Button("Dismiss") { state.answer = nil }.buttonStyle(LinkButton())))
            Text(text).font(T.body).foregroundStyle(P.ink).lineLimit(6).textSelection(.enabled)
                .frame(maxWidth: .infinity, alignment: .leading)
            HStack(spacing: 8) {
                Button("Copy") { state.copyAnswer() }.buttonStyle(SecondaryButton())
                if !state.answerIsProblem {  // an error is for reading, never for typing into an app
                    Button("Insert") { state.insertAnswer() }.buttonStyle(SecondaryButton())
                        .help("Types the answer into the field you were in, through the safety checks, in the current mode.")
                } else {
                    Button("Copy a report") { state.copyReport() }.buttonStyle(SecondaryButton())
                        .help(DiagnosticReport.contents)
                }
                Spacer()
                if let note = state.answerNote { Text(note).font(T.caption).foregroundStyle(P.ink2) }
            }
        }
        .padding(10)
        .background(RoundedRectangle(cornerRadius: Theme.Radius.card).fill(P.surfaceSunken))
    }

    func now(_ t: TaskRecord) -> some View {
        TimelineView(.periodic(from: .now, by: 0.25)) { ctx in
            VStack(alignment: .leading, spacing: 8) {
                SectionHeader(text: "Now")
                VStack(alignment: .leading, spacing: 0) {
                    HStack {
                        Text(t.title).font(T.headline).foregroundStyle(P.ink).lineLimit(1)
                        Spacer()
                        Text(elapsed(t.duration)).font(T.mono.monospacedDigit()).foregroundStyle(P.ink2)
                        Button { state.stop() } label: {
                            HStack(spacing: 4) {
                                RoundedRectangle(cornerRadius: 1.5).fill(P.cutaway).frame(width: 7, height: 7)
                                Text("Stop").font(T.label).foregroundStyle(P.ink)
                            }
                            .padding(.horizontal, 7).frame(height: 22)
                            .background(Capsule().fill(P.surface))
                            .overlay(Capsule().stroke(P.hairlineStrong, lineWidth: 0.5))
                        }
                        .buttonStyle(.plain)
                        .accessibilityLabel("Stop task")
                    }
                    .padding(.bottom, 8)
                    ZStack(alignment: .topLeading) {
                        Rectangle().fill(P.hairlineStrong).frame(width: 1).padding(.leading, 7.5).padding(.vertical, 8)
                        VStack(alignment: .leading, spacing: 0) {
                            ForEach(t.steps) { s in
                                stepRow(s, time: ctx.date.timeIntervalSinceReferenceDate)
                                    .transition(.move(edge: .top).combined(with: .opacity))
                            }
                        }
                    }
                }
                .padding(10)
                .background(RoundedRectangle(cornerRadius: Theme.Radius.card).fill(P.surfaceSunken))
                .animation(Theme.Motion.soft, value: t.steps)
            }
        }
    }

    func stepRow(_ s: Step, time: Double) -> some View {
        HStack(spacing: 8) {
            StepGlyph(status: s.status, time: time).background(Circle().fill(P.surfaceSunken))
            Text(s.text).font(s.status == .active || s.status == .waiting ? T.headline : T.body)
                .foregroundStyle(s.status == .todo ? P.ink3 : P.ink).lineLimit(1)
            Spacer()
            if s.status == .waiting {
                Text("in \(state.countdown) s").font(T.mono).foregroundStyle(P.hold)
            } else if s.totalMs > 0 {
                Text(String(format: "%.1f s", s.totalMs / 1000)).font(T.mono.monospacedDigit()).foregroundStyle(P.ink3)
            }
        }
        .frame(height: 24)
        .accessibilityElement(children: .combine)
        .accessibilityValue("\(s.status.rawValue), \(String(format: "%.1f", s.totalMs / 1000)) seconds")
    }

    var recent: some View {
        VStack(alignment: .leading, spacing: 6) {
            SectionHeader(text: "Recent", trailing: AnyView(Button("See all", action: openHistory).buttonStyle(LinkButton())))
            if state.recent.isEmpty {
                Text("Nothing yet. Ask for something above.").font(T.callout).foregroundStyle(P.ink2).frame(height: 26)
            }
            ForEach(state.recent) { t in
                HStack(spacing: 8) {
                    StepGlyph(status: t.landed ? .done : .failed)
                    Text(t.title).font(T.body).foregroundStyle(P.ink).lineLimit(1).truncationMode(.middle)
                    Spacer()
                    Text(formatDuration(t.duration)).font(T.mono.monospacedDigit()).foregroundStyle(P.ink3)
                    Text(ago(t.started)).font(T.caption).foregroundStyle(P.ink3).frame(width: 34, alignment: .trailing)
                }
                .frame(height: 26)
                .accessibilityElement(children: .combine)
            }
        }
    }

    var footer: some View {
        HStack(spacing: 14) {
            Button("History", action: openHistory).buttonStyle(LinkButton())
            Spacer()
            Button("Quit") { NSApp.terminate(nil) }.buttonStyle(LinkButton())
        }
    }

    func elapsed(_ s: Double) -> String { String(format: "%d:%02d", Int(s) / 60, Int(s) % 60) }

    func ago(_ d: Date) -> String {
        let s = Date().timeIntervalSince(d)
        if s < 3600 { return "\(max(1, Int(s / 60))) m" }
        if s < 86400 { return "\(Int(s / 3600)) h" }
        let f = DateFormatter()
        f.dateFormat = "EEE"
        return f.string(from: d)
    }
}
