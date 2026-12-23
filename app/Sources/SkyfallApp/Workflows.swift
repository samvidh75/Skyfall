import ScreenCaptureKit
import AppKit
import SkyfallClient
import SkyfallCore
import SwiftUI

@MainActor
final class ResultBanner: NSObject {
    private var panel: NSPanel?
    private var hide: Task<Void, Never>?
    private var lines: [String] = []
    private var contrast: Task<Void, Never>?
    private var offer: (title: String, run: () -> Void)?

    /// A question with one button. It stays on later messages until it is
    /// pressed or the banner goes away.
    func ask(_ text: String, button: String, run: @escaping () -> Void) {
        offer = (button, run)
        show(text)
    }

    @objc private func pressed() {
        let run = offer?.run
        offer = nil
        hide?.cancel()
        contrast?.cancel()
        panel?.orderOut(nil)
        lines.removeAll()
        run?()
    }

    // Downsample only the area under the banner. No image goes to the planner.
    private func adapt(_ box: NSVisualEffectView, _ label: NSTextField, screen: NSScreen, frame: NSRect) {
        contrast?.cancel()
        var dark = NSApp.effectiveAppearance.bestMatch(from: [.darkAqua, .aqua]) == .darkAqua
        func style() {
            box.appearance = NSAppearance(named: dark ? .darkAqua : .aqua)
            label.textColor = dark ? .white : .black
            box.layer?.backgroundColor = (dark ? NSColor.black : .white).withAlphaComponent(0.23).cgColor
            box.layer?.borderColor = (dark ? NSColor.white : .black).withAlphaComponent(0.16).cgColor
        }
        style()
        guard CGPreflightScreenCaptureAccess(),
              let id = screen.deviceDescription[NSDeviceDescriptionKey("NSScreenNumber")] as? NSNumber else { return }
        contrast = Task { @MainActor in
            guard let content = try? await SCShareableContent.excludingDesktopWindows(false, onScreenWindowsOnly: true),
                  let display = content.displays.first(where: { $0.displayID == id.uint32Value }),
                  let app = content.applications.first(where: { $0.processID == ProcessInfo.processInfo.processIdentifier }) else { return }
            let filter = SCContentFilter(display: display, excludingApplications: [app], exceptingWindows: [])
            let config = SCStreamConfiguration()
            config.sourceRect = CGRect(x: frame.minX-screen.frame.minX, y: screen.frame.maxY-frame.maxY,
                                       width: frame.width, height: frame.height)
            config.width = 32
            config.height = 16
            config.showsCursor = false
            while !Task.isCancelled {
                guard let image = try? await SCScreenshotManager.captureImage(contentFilter: filter, configuration: config),
                      !Task.isCancelled,
                      let ctx = CGContext(data: nil, width: 1, height: 1, bitsPerComponent: 8, bytesPerRow: 4,
                        space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue) else { return }
                ctx.interpolationQuality = .high
                ctx.draw(image, in: CGRect(x: 0, y: 0, width: 1, height: 1))
                guard let rgb = ctx.data?.assumingMemoryBound(to: UInt8.self) else { return }
                let light = 0.213 * Double(rgb[0]) + 0.715 * Double(rgb[1]) + 0.072 * Double(rgb[2])
                dark = light < (dark ? 141 : 116)
                style()
                try? await Task.sleep(for: .milliseconds(1500))
            }
        }
    }

    func show(_ text: String) {
        guard let screen = NSScreen.screens.first(where: { $0.frame.contains(NSEvent.mouseLocation) }) ?? NSScreen.main else { return }
        hide?.cancel()
        // Replace progress as soon as a result arrives. Keep related outputs
        // together, with a limit so the banner never covers the whole screen.
        lines.removeAll { $0.hasSuffix("…") || $0 == text }
        lines = Array((lines + [text]).suffix(6))
        while lines.count > 1 && lines.joined().count > 800 { lines.removeFirst() }
        let label = NSTextField(wrappingLabelWithString: lines.joined(separator: "\n"))
        label.font = .systemFont(ofSize: 16, weight: .semibold)
        label.lineBreakMode = .byWordWrapping
        label.alignment = .natural
        let area = screen.visibleFrame
        let maxWidth = min(text.count > 512 ? 560 : 410, area.width - 80)
        let size = label.cell?.cellSize(forBounds: NSRect(x: 0, y: 0, width: maxWidth, height: 800)) ?? NSSize(width: maxWidth, height: 30)
        let width = min(maxWidth, ceil(size.width) + 8)
        let height = ceil(size.height) + 4
        let extra: CGFloat = offer == nil ? 0 : 38
        label.frame = NSRect(x: 18, y: 10 + extra, width: width, height: height)
        let frame = NSRect(x: area.maxX - width - 56, y: area.maxY - height - 62 - extra, width: width+36, height: height+20+extra)
        let box = NSVisualEffectView(frame: NSRect(origin: .zero, size: frame.size))
        box.wantsLayer = true
        box.layer?.cornerRadius = 17
        box.material = .popover
        box.state = .active
        box.blendingMode = .behindWindow
        box.layer?.masksToBounds = true
        box.layer?.borderWidth = 0.8
        adapt(box, label, screen: screen, frame: frame)
        box.addSubview(label)
        if let offer {
            let button = NSButton(title: offer.title, target: self, action: #selector(pressed))
            button.bezelStyle = .rounded
            button.sizeToFit()
            button.setFrameOrigin(NSPoint(x: 14, y: 8))
            box.addSubview(button)
        }
        let win = panel ?? NSPanel(contentRect: frame, styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: false)
        win.title = "Bossmouse result"
        win.isOpaque = false
        win.backgroundColor = .clear
        win.level = .statusBar
        win.ignoresMouseEvents = offer == nil
        win.hidesOnDeactivate = false
        win.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .ignoresCycle]
        win.setFrame(frame, display: false)
        win.contentView = box
        win.orderFrontRegardless()
        panel = win
        let seconds = min(90, max(12, lines.joined().count / 15))
        hide = Task { [weak self] in
            do { try await Task.sleep(for: .seconds(seconds)) } catch { return }
            self?.contrast?.cancel()
            self?.contrast = nil
            self?.panel?.orderOut(nil)
            self?.lines.removeAll()
            self?.offer = nil
        }
    }
}

struct WorkDraft: Identifiable, Codable {
    var id = UUID()
    var pinned = false
    let email: Bool
    var text: String
    var code = false

    // A research report: a title, a verdict and numbered sources (research.py).
    var report: Bool { !email && !code && text.hasPrefix("# ") && text.contains("\n## Verdict\n") && text.contains("\n## Sources\n") }

    // Save a single complete fenced source, or preserve a multi-file response as notes.
    var export: (name: String, content: String) {
        if report { return ("Research.md", text) }
        let parts = text.components(separatedBy: "```")
        guard parts.count == 3, let newline = parts[1].firstIndex(of: "\n") else {
            return ("Draft.md", text)
        }
        let language = parts[1][..<newline].trimmingCharacters(in: .whitespaces).lowercased()
        let extensions = ["swift":"swift", "python":"py", "py":"py", "javascript":"js", "typescript":"ts",
                          "html":"html", "css":"css", "json":"json", "sql":"sql", "java":"java", "rust":"rs",
                          "cpp":"cpp", "c++":"cpp", "go":"go", "ruby":"rb", "tsx":"tsx", "jsx":"jsx"]
        guard let ext = extensions[language] else { return ("Draft.md", text) }
        return ("Draft." + ext, String(parts[1][parts[1].index(after: newline)...]))
    }

    var gmailURL: URL? {
        guard email, !message.body.isEmpty else { return nil }
        var parts = URLComponents(string: "https://mail.google.com/mail/u/0/")
        parts?.queryItems = [
            URLQueryItem(name: "view", value: "cm"), URLQueryItem(name: "fs", value: "1"),
            URLQueryItem(name: "su", value: message.subject), URLQueryItem(name: "body", value: message.body)
        ]
        let query = parts?.percentEncodedQuery?.replacingOccurrences(of: "+", with: "%2B")
        parts?.percentEncodedQuery = query
        return parts?.url
    }

    @MainActor func composeGmail(_ failed: @escaping () -> Void) {
        guard let url = gmailURL,
              let chrome = NSWorkspace.shared.urlForApplication(withBundleIdentifier: "com.google.Chrome") else {
            failed()
            return
        }
        let config = NSWorkspace.OpenConfiguration()
        config.activates = true
        NSWorkspace.shared.open([url], withApplicationAt: chrome, configuration: config) { app, error in
            if error != nil || app == nil {
                DispatchQueue.main.async { failed() }
            } else if let pid = app?.processIdentifier {
                let subject = self.message.subject, body = self.message.body
                DispatchQueue.global(qos: .utility).async {
                    Self.activateDraft(pid: pid, subject: subject, body: body)
                }
            }
        }
    }

    // Gmail may leave a prefilled compose URL unsaved until an edit. Touch
    // only this exact compose form, without synthetic keys or focus changes.
    private static func activateDraft(pid: pid_t, subject: String, body: String) {
        guard !subject.isEmpty, AXIsProcessTrusted() else { return }
        let browser = AXNode.application(pid: pid)
        AXUIElementSetMessagingTimeout(browser.element, 0.25)
        let until = Date().addingTimeInterval(10)
        while Date() < until {
            Thread.sleep(forTimeInterval: 0.35)
            guard let window = browser.windows.first,
                  let web = window.first(maxNodes: 60, where: { $0.role == "AXWebArea" }),
                  let location = web.attr("AXURL") as? URL,
                  location.scheme == "https", location.host == "mail.google.com",
                  location.path.hasPrefix("/mail/"),
                  let parts = URLComponents(url: location, resolvingAgainstBaseURL: false),
                  let query = parts.percentEncodedQuery else { continue }
            var form = URLComponents()
            form.percentEncodedQuery = query.replacingOccurrences(of: "+", with: "%20")
            guard let items = form.queryItems,
                  items.contains(URLQueryItem(name: "su", value: subject)),
                  items.contains(URLQueryItem(name: "body", value: body)),
                  let field = web.first(maxNodes: 80, where: {
                      $0.role == "AXTextField" && $0.string("AXValue") == subject &&
                      ($0.string("AXDescription") == "Subject" || $0.title == "Subject")
                  }) else { continue }
            guard field.string("AXValue") == subject, field.isSettable("AXValue"),
                  (web.attr("AXURL") as? URL) == location,
                  (field.attr("AXFocused") as? Bool) != true else { return }
            _ = field.set("AXValue", (subject + " ") as CFString)
            return
        }
    }

    var message: (subject: String, body: String) {
        let lines = text.components(separatedBy: .newlines)
        guard let first = lines.first, first.lowercased().hasPrefix("subject:") else { return ("", text) }
        return (String(first.dropFirst(8)).trimmingCharacters(in: .whitespaces),
                lines.dropFirst().joined(separator: "\n").trimmingCharacters(in: .whitespacesAndNewlines))
    }
}

struct WorkSchedule: Codable, Identifiable, Equatable {
    let id: UUID
    let title: String
    var date: Date
    var frequency: String?

    var summary: String {
        let rule = ["weekly":"Weekly", "daily":"Daily", "weekdays":"Weekdays"]
        return (frequency.flatMap { rule[$0] }.map { $0 + " · " } ?? "") + date.formatted()
    }

    mutating func advance(after now: Date, calendar: Calendar = .current) {
        guard let frequency else { delivered = true; return }
        // Catch up once after a long sleep, keeping the local wall clock.
        var time = calendar.dateComponents([.hour,.minute,.second], from: date)
        if frequency == "weekly" { time.weekday = calendar.component(.weekday, from: date) }
        var cursor = now
        for _ in 0..<4 {
            guard let next = calendar.nextDate(after: cursor, matching: time, matchingPolicy: .nextTime) else { break }
            if frequency != "weekdays" || ![1,7].contains(calendar.component(.weekday, from: next)) {
                date = next
                return
            }
            cursor = next
        }
        delivered = true
    }
    let task: Bool
    var delivered = false

    init?(_ data: [String:String], now: Date = Date()) {
        guard let title = data["title"], !title.isEmpty, title.count <= 280,
              !title.unicodeScalars.contains(where: { CharacterSet.controlCharacters.contains($0) }),
              let stamp = Double(data["when"] ?? ""), stamp.isFinite,
              stamp > now.timeIntervalSince1970, stamp - now.timeIntervalSince1970 <= 367*86400,
              let format = data["format"], ["task","reminder"].contains(format) else { return nil }
        id = UUID()
        self.title = title
        date = Date(timeIntervalSince1970: stamp)
        task = format == "task"
        if let rule = data["repeat"] {
            guard ["weekly","daily","weekdays"].contains(rule) else { return nil }
            frequency = rule
        }
    }

    /// No free-form commands, model output, external arguments or user-provided URLs run on a timer.
    var destination: URL? {
        guard task, title.lowercased().hasPrefix("open "),
              let address = WorkSites.addresses[String(title.lowercased().dropFirst(5))] else { return nil }
        return URL(string: address)
    }

    static func load(_ defaults: UserDefaults) -> [Self] {
        guard let data = defaults.data(forKey: "workSchedule.v1"),
              let values = try? JSONDecoder().decode([Self].self, from: data) else { return [] }
        return values
    }
}

extension AppState {
    func receiveWork(_ type: String, _ data: [String:String]) {
        guard mode == .background, sharedApp == nil, !firstLook else { return }
        if type == "conversation.remember" {
            if companion.memoryEnabled, let request = data["request"], !request.isEmpty { remember(task: request) }
            return
        }
        if type == "canvas.size" {
            guard let app = data["app"], let width = data["width"].flatMap(Int.init),
                  let height = data["height"].flatMap(Int.init), (40...8000).contains(width),
                  (40...8000).contains(height), ["canva","photoshop"].contains(app),
                  let session, !session.stopped else { return }
            Task { @MainActor [weak self, weak session] in
                guard let self, let session, self.session === session else { return }
                var verified = false
                let status = await self.prepareCanvas(app, width, height, session, create: data["intent"] == "create") { verified = true }
                session.nativeResult(data["id"], verified)
                if self.session === session && !session.stopped { self.resultBanner?(status) }
            }
            return
        }
        if type == "calculation.preview" || type == "answer.preview" {
            guard let text = data["text"], !text.isEmpty, text.count <= 4000 else { return }
            resultBanner?(text)
            return
        }
        if type == "writing.preview", data["format"] == "email", let text = data["text"],
           !text.isEmpty, text.count <= 12000 {
            let draft = WorkDraft(email: true, text: text)
            openGmail?(draft)
            return
        }
        let summary = data["combined"].flatMap { $0.count <= 512 ? $0 : nil }
        if type == "writing.preview", data["format"] == "code", let presentCode {
            guard let text = data["text"], !text.isEmpty, text.count <= 64000 else { return }
            if let summary { resultBanner?(summary) }
            presentCode(WorkDraft(email: false, text: text, code: true))
            return
        }
        if type == "writing.preview", data["format"] == "report", summary == nil { return }
        resultBanner?(summary ?? (type == "writing.preview" ? "Draft ready · Open Bossmouse to review" : "Open Bossmouse to confirm the time"))
        if type == "writing.preview", let copy = data["text"], !copy.isEmpty, copy.count <= (data["format"] == "code" ? 64000 : 12000) {
            workDrafts.insert(WorkDraft(email: data["format"] == "email", text: copy, code: data["format"] == "code"), at: 0)
            showAnswer(summary ?? (data["format"] == "code" ? "Code ready for review. It hasn’t been run." : "Draft ready for review. Nothing has been sent."))
        } else if type == "schedule.preview", let item = WorkSchedule(data) {
            proposedWork.append(item)
            showAnswer("Review the time and click Schedule in Bossmouse.")
        }
    }

    func restoreDrafts() {
        guard let data = defaults.data(forKey: "workDrafts.v1"),
              let drafts = try? JSONDecoder().decode([WorkDraft].self, from: data) else { return }
        workDrafts = drafts.filter { $0.pinned }
    }

    func checkpointDrafts() {
        let saved = workDrafts.filter { $0.pinned }
        if saved.isEmpty { defaults.removeObject(forKey: "workDrafts.v1"); return }
        if let data = try? JSONEncoder().encode(saved) {
            defaults.set(data, forKey: "workDrafts.v1")
        }
    }

    func saveWork() {
        if let data = try? JSONEncoder().encode(scheduledWork) { defaults.set(data, forKey: "workSchedule.v1") }
    }

    func acceptWork(_ item: WorkSchedule) {
        guard proposedWork.contains(item), mode == .background, sharedApp == nil else { return }
        proposedWork.removeAll { $0.id == item.id }
        guard item.date > Date() else { showProblem("That time has passed. Choose a new time."); return }
        guard !scheduledWork.contains(where: { $0.title == item.title && $0.date == item.date }) else {
            showAnswer("Already scheduled.")
            return
        }
        scheduledWork.append(item)
        scheduledWork.sort { $0.date < $1.date }
        saveWork()
        showAnswer(item.destination == nil ? "Reminder saved on this Mac." : "Scheduled to open in the background.")
    }

    func removeWork(_ id: UUID) {
        scheduledWork.removeAll { $0.id == id }
        saveWork()
    }

    func checkWork(now: Date = Date()) {
        for item in scheduledWork where !item.delivered && item.date <= now {
            guard let index = scheduledWork.firstIndex(where: { $0.id == item.id }) else { continue }
            scheduledWork[index].advance(after: now)
            scheduledWork.sort { $0.date < $1.date }
            saveWork()
            if let url = item.destination, now.timeIntervalSince(item.date) < 120,
               mode == .background, sharedApp == nil, !firstLook, current == nil, !listening,
               let browser = NSWorkspace.shared.urlForApplication(toOpen: url) {
                let config = NSWorkspace.OpenConfiguration()
                config.activates = false
                NSWorkspace.shared.open([url], withApplicationAt: browser, configuration: config) { [weak self] _, error in
                    DispatchQueue.main.async {
                        if error == nil { self?.showAnswer("Opening \(url.host ?? "the site") in the background.") }
                        else { self?.showProblem("Couldn’t open the scheduled site. Review it in Bossmouse.") }
                    }
                }
            } else {
                showAnswer("Reminder · " + item.title)
                overlay.model.say("Reminder · " + item.title)
            }
        }
    }
}

/// A research report to read: headings, reasons and sources that open in the
/// browser. Everything in it came from the web, so only https links are live
/// and no other markup is interpreted.
struct ReportView: View {
    let text: String

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 6) {
                ForEach(Array(text.split(separator: "\n").enumerated()), id: \.offset) { _, line in
                    row(String(line))
                }
            }.frame(maxWidth: .infinity, alignment: .leading).padding(10)
        }
        .frame(height: 260).background(P.surfaceSunken, in: RoundedRectangle(cornerRadius: 8))
        .textSelection(.enabled)
    }

    @ViewBuilder private func row(_ line: String) -> some View {
        if line.hasPrefix("## ") {
            Text(verbatim: String(line.dropFirst(3))).font(T.body.weight(.semibold)).foregroundStyle(P.canopy)
                .padding(.top, 6).accessibilityAddTraits(.isHeader)
        } else if line.hasPrefix("# ") {
            Text(verbatim: String(line.dropFirst(2))).font(T.body.weight(.bold)).accessibilityAddTraits(.isHeader)
        } else if line.hasPrefix("- ") {
            Text(verbatim: "• " + line.dropFirst(2)).font(T.body)
        } else if let at = line.range(of: " https://", options: .backwards), let url = URL(string: String(line[at.lowerBound...].dropFirst())) {
            Link(destination: url) { Text(verbatim: String(line[..<at.lowerBound])).font(T.caption).multilineTextAlignment(.leading) }
                .help(url.absoluteString)
        } else {
            Text(verbatim: line).font(T.body)
        }
    }
}

struct DraftEditor: View {
    @Binding var draft: WorkDraft
    @State private var note = ""
    var checkpoint: () -> Void
    var dismiss: () -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack {
                Label(draft.code ? "Code · Unrun" : draft.email ? "Email draft" : draft.report ? "Research report" : "Writing draft", systemImage: draft.code ? "chevron.left.forwardslash.chevron.right" : draft.email ? "envelope" : draft.report ? "doc.text.magnifyingglass" : "pencil")
                    .font(T.body).foregroundStyle(P.canopy)
                Spacer()
                Button(draft.pinned ? "Unpin" : "Keep") {
                    draft.pinned.toggle()
                    checkpoint()
                }.buttonStyle(LinkButton()).help("Save this draft in local preferences across restarts. Avoid confidential data.")
                Button("Discard", action: dismiss).buttonStyle(LinkButton())
            }
            if draft.pinned {
                Text("Saved on this Mac · Unpin to remove the saved copy").font(T.caption)
            }
            if draft.report {
                ReportView(text: draft.text)
            } else {
                TextEditor(text: $draft.text).font(draft.code ? .system(size: 13, design: .monospaced) : T.body).scrollContentBackground(.hidden)
                    .onChange(of: draft.text) { _, _ in if draft.pinned { checkpoint() } }
                    .frame(height: draft.code ? 230 : 152).padding(6).background(P.surfaceSunken, in: RoundedRectangle(cornerRadius: 8))
            }
            HStack {
                Button("Copy") {
                    NSPasteboard.general.clearContents()
                    NSPasteboard.general.setString(draft.text, forType: .string)
                    note = "Copied"
                }.buttonStyle(SecondaryButton())
                if draft.email {
                    Button("Open in Gmail") {
                        draft.composeGmail { note = "Couldn’t open Gmail in Chrome" }
                    }.buttonStyle(SecondaryButton()).disabled(draft.text.isEmpty)
                }
                if draft.code || draft.report {
                    Button("Save As…") {
                        let file = draft.export
                        let panel = NSSavePanel()
                        panel.nameFieldStringValue = file.name
                        panel.message = draft.report ? "Save the report with its sources." : file.name == "Draft.md" ? "Save the full reply as notes." : "Save the source block only."
                        panel.begin { response in
                            guard response == .OK, let url = panel.url else { return }
                            do {
                                try file.content.write(to: url, atomically: true, encoding: .utf8)
                                note = "Saved"
                            } catch { note = "Save failed" }
                        }
                    }.buttonStyle(SecondaryButton()).disabled(draft.text.isEmpty)
                } else if !draft.email {
                    Menu("Copy and open") {
                        ForEach(["LinkedIn", "Instagram", "Canva"], id: \.self) { app in
                            Button(app) {
                                guard let address = WorkSites.addresses[app.lowercased()], let url = URL(string: address) else { return }
                                NSPasteboard.general.clearContents()
                                NSPasteboard.general.setString(draft.text, forType: .string)
                                note = NSWorkspace.shared.open(url) ? "Copied" : "Copied · Open failed"
                            }
                        }
                    }.fixedSize().disabled(draft.text.isEmpty)
                }
                Text(note).font(T.caption).foregroundStyle(P.ink2)
            }
        }.padding(14)
    }
}

extension PopoverView {
    var workCards: some View {
        VStack(alignment: .leading, spacing: 8) {
            ForEach($state.workDrafts) { $item in
                let id = item.id
                let editor = DraftEditor(draft: $item, checkpoint: { state.checkpointDrafts() }) {
                    state.workDrafts.removeAll { $0.id == id }
                    state.checkpointDrafts()
                }
                if item.email && item.pinned {
                    DisclosureGroup("Previously saved email") { editor }.padding(12)
                } else { editor }
            }
            ForEach(state.proposedWork) { item in
                VStack(alignment: .leading, spacing: 6) {
                    Text(item.title).font(T.body)
                    Text(item.summary).foregroundStyle(P.canopy)
                    Text(item.destination.map { "Open \($0.host ?? "site") in the default browser." }
                         ?? "Reminder only. Review the task when due.")
                    Text("Saved on this Mac. Keep Bossmouse running. Missed tasks appear as reminders.")
                    HStack {
                        Button("Schedule") { state.acceptWork(item) }.buttonStyle(SecondaryButton())
                        Button("Cancel") { state.proposedWork.removeAll { $0.id == item.id } }.buttonStyle(LinkButton())
                    }
                }.font(T.caption).padding(14)
            }
            ForEach(state.scheduledWork) { item in
                HStack {
                    VStack(alignment: .leading) {
                        Text(item.title).font(T.body)
                        Text((item.delivered ? "Due · " : "") + item.summary).font(T.caption).foregroundStyle(P.ink2)
                    }
                    Spacer()
                    if item.delivered {
                        Button("Review") { state.draft = item.title; askFocused = true }.buttonStyle(LinkButton())
                    }
                    Button(item.delivered ? "Dismiss" : "Cancel") { state.removeWork(item.id) }.buttonStyle(LinkButton())
                }.padding(.horizontal, 14)
            }
        }
    }
}

// Work only in the active web document on the intended origin. Never press
// Create without explicit intent, touch the clipboard or fall back to global keys.
enum CanvasEvidence {
    static func editor(_ url: URL, app: String) -> Bool {
        guard url.scheme == "https", url.user == nil, url.password == nil, url.port == nil || url.port == 443 else { return false }
        let path = url.pathComponents
        if app == "canva" {
            return ["www.canva.com","canva.com"].contains(url.host ?? "") &&
                path.count >= 4 && path[1] == "design" && path.last == "edit"
        }
        return app == "photoshop" && url.host == "photoshop.adobe.com" &&
            path.count >= 3 && ["id","editor","document"].contains(path[1])
    }

    static func creationLabel(_ label: String, app: String) -> Bool {
        let names = app == "canva" ? ["create new design","create design","create a new design"] : ["create","create new document","create document"]
        return names.contains(label.lowercased().trimmingCharacters(in:.whitespacesAndNewlines))
    }
}

extension AppState {
    @MainActor
    func prepareCanvas(_ app: String, _ width: Int, _ height: Int, _ client: ClientSession, create: Bool = false, verified: () -> Void) async -> String {
        let name = app == "canva" ? "Canva" : "Photoshop"
        let hosts = app == "canva" ? ["www.canva.com","canva.com"] : ["photoshop.adobe.com"]
        let missing = "Open \(name) in the current Chrome tab and choose Custom size."
        guard let pid = NSRunningApplication.runningApplications(withBundleIdentifier: "com.google.Chrome").first?.processIdentifier else { return missing }
        let browser = AXNode.application(pid: pid)
        AXUIElementSetMessagingTimeout(browser.element, 1.0)
        var issue = missing
        let enabledHere = (browser.attr("AXManualAccessibility") as? Bool) != true && browser.set("AXManualAccessibility", kCFBooleanTrue)
        defer { if enabledHere { _ = browser.set("AXManualAccessibility", kCFBooleanFalse) } }
        if enabledHere { try? await Task.sleep(for: .milliseconds(200)) }
        func current(editor: Bool = false) -> AXNode? {
            guard !Task.isCancelled, session === client, !client.stopped, mode == .background, sharedApp == nil, !firstLook else { return nil }
            guard let raw = browser.attr(kAXFocusedWindowAttribute),
                  CFGetTypeID(raw) == AXUIElementGetTypeID() else {
                var attr: CFTypeRef?
                let error = AXUIElementCopyAttributeValue(browser.element, kAXWindowsAttribute as CFString, &attr)
                issue = "Chrome window unavailable (AX \(error.rawValue), trusted \(AXIsProcessTrusted()))."
                return nil
            }
            let win = AXNode(raw as! AXUIElement)
            guard let web = win.first(maxNodes: 240, where: { $0.role == "AXWebArea" }) else {
                issue = "Chrome hasn’t exposed the page controls."; return nil
            }
            let location = (web.attr("AXURL") as? URL) ?? web.string("AXURL").flatMap(URL.init(string:))
            let document = (win.attr("AXDocument") as? URL) ?? win.string("AXDocument").flatMap(URL.init(string:))
            if let location, let document, location.host != document.host || location.path != document.path {
                issue = "Chrome is changing pages. No edit was verified."
                return nil
            }
            guard let url = location ?? document else { issue = "Chrome didn’t return the page address."; return nil }
            if editor {
                guard CanvasEvidence.editor(url, app:app),
                      web.first(maxNodes:450, where: { node in
                          let label = (node.label.isEmpty ? node.title : node.label).lowercased()
                          return ["layers","add page","add a page","undo","position","move tool"].contains(label)
                      }) != nil else { return nil }
                return web
            }
            guard url.scheme == "https", url.user == nil, url.password == nil, url.port == nil || url.port == 443, let host = url.host, hosts.contains(host),
                  url.path.isEmpty || url.path == "/" else { issue = missing; return nil }
            return web
        }
        var found = current()
        for _ in 0..<3 where found == nil {
            try? await Task.sleep(for: .milliseconds(250))
            found = current()
        }
        guard let initial = found else { return issue }
        var tried = Set<String>()
        var writes = [String:Int]()
        var verifiedOnce = false
        issue = "Couldn’t locate Width and Height in \(name). Open Custom size."
        for _ in 0..<12 {
            guard let web = current(), CFEqual(web.element, initial.element) else { return missing }
            var controls = [String:AXNode]()
            var pixels = false
            var stack = [web]
            for _ in 0..<180 {
                guard let n = stack.popLast() else { break }
                let role = n.role
                if role == "AXWebArea" && !CFEqual(n.element, web.element) { continue }
                if role != "AXStaticText" && role != "AXGroup" {
                    let key = (n.label.isEmpty ? n.title : n.label).lowercased()
                    if key.contains("pixels") || key.contains("units: px") || (role == "AXComboBox" && n.value == "px") { pixels = true }
                    if ["width","height","new","custom size","create new design with custom size"].contains(key) {
                        controls[key] = n
                    }
                }
                if pixels && controls["width"] != nil && controls["height"] != nil { break }
                stack.append(contentsOf:n.children.reversed())
            }
            if let w = controls["width"], let h = controls["height"] {
                guard pixels else { return "Choose pixels in Custom size and try again." }
                // Reactive web forms can recreate either field after a change.
                // Reacquire both nodes after every write, and compare two fresh reads.
                let pending = [("width",w,width),("height",h,height)].first { _,node,value in
                    node.value.flatMap(Double.init) != Double(value)
                }
                if let (key,node,value) = pending {
                    verifiedOnce = false
                    guard writes[key,default:0] < 2, let fresh = current(),
                          CFEqual(fresh.element, web.element), !node.isSecure, node.isSettable("AXValue"),
                          node.set("AXValue", String(value) as CFString) else {
                        return "Check the size fields. The editor didn’t retain both values."
                    }
                    writes[key,default:0] += 1
                } else if verifiedOnce {
                    if create {
                        // Only press a unique creation control in the same form as both fields.
                        var parent = w.parent
                        var form: AXNode?
                        for _ in 0..<7 {
                            guard let node = parent, node.role != "AXWebArea" else { break }
                            if node.first(maxNodes:120, where:{ CFEqual($0.element,h.element) }) != nil {
                                var stack = [node]
                                var buttons = [AXNode]()
                                for _ in 0..<180 {
                                    guard let item = stack.popLast() else { break }
                                    if item.role == "AXButton", item.enabled,
                                       CanvasEvidence.creationLabel(item.label.isEmpty ? item.title : item.label, app:app) {
                                        buttons.append(item)
                                    }
                                    stack.append(contentsOf:item.children)
                                }
                                if buttons.count > 1 || !stack.isEmpty { break }
                                if let button = buttons.first { form = button; break }
                            }
                            parent = node.parent
                        }
                        guard let button = form, let fresh = current(), CFEqual(fresh.element,web.element),
                              w.value.flatMap(Double.init) == Double(width), h.value.flatMap(Double.init) == Double(height),
                              button.perform("AXPress") else {
                            return "The size is ready. I couldn’t verify one Create button in this form."
                        }
                        for _ in 0..<24 {
                            try? await Task.sleep(for:.milliseconds(300))
                            guard !Task.isCancelled, session === client, !client.stopped else { return "Stopped checking the editor." }
                            if current(editor:true) != nil {
                                verified()
                                return "Opened the \(name) editor after submitting \(width) × \(height) px."
                            }
                        }
                        return "Submitted the size once. I couldn’t verify that the editor opened."
                    }
                    verified()
                    return "\(name) · Verified \(width) × \(height) px · Ready to create"
                } else {
                    verifiedOnce = true
                }
                try? await Task.sleep(for: .milliseconds(380))
                continue
            }
            if !writes.isEmpty { return "The size form changed. Check the current dimensions." }
            let choices = app == "canva" ? ["create new design with custom size","custom size"] : ["custom size","new"]
            if let key = choices.first(where: { controls[$0] != nil && !tried.contains($0) }),
               let n = controls[key], ["AXButton","AXLink"].contains(n.role) {
                tried.insert(key)
                _ = n.perform("AXPress")
            }
            try? await Task.sleep(for: .milliseconds(280))
        }
        return issue
    }
}

@MainActor
final class CodeWindows: NSObject, NSWindowDelegate {
    private var windows: [ObjectIdentifier: NSPanel] = [:]

    func show(_ draft: WorkDraft, keep: @escaping (WorkDraft) -> Void) {
        let screen = NSScreen.screens.first { $0.frame.contains(NSEvent.mouseLocation) } ?? NSScreen.main
        let area = screen?.visibleFrame ?? NSRect(x: 0, y: 0, width: 1024, height: 768)
        let size = NSSize(width: min(690, area.width * 0.65), height: min(510, area.height * 0.67))
        let offset = CGFloat(windows.count % 4) * 24
        let rect = NSRect(x: area.maxX-size.width-24-offset, y: area.minY+26+offset,
                          width: size.width, height: size.height)
        let window = NSPanel(contentRect: rect, styleMask: [.titled,.closable,.resizable,.nonactivatingPanel],
                             backing: .buffered, defer: false)
        window.title = "Bossmouse code"
        window.isReleasedWhenClosed = false
        window.isFloatingPanel = true
        window.hidesOnDeactivate = false
        window.collectionBehavior = [.moveToActiveSpace,.fullScreenAuxiliary]
        window.delegate = self
        window.contentMinSize = NSSize(width: 410, height: 220)
        let view = CodeSheet(draft: draft, keep: keep)
        window.contentView = NSHostingView(rootView: view)
        window.setFrame(window.frameRect(forContentRect: rect), display: true)
        windows[ObjectIdentifier(window)] = window
        window.orderFrontRegardless()
    }

    func windowWillClose(_ notification: Notification) {
        if let window = notification.object as? NSWindow {
            windows.removeValue(forKey: ObjectIdentifier(window))
        }
    }
}

private struct CodeSheet: View {
    let draft: WorkDraft
    let keep: (WorkDraft) -> Void
    @State private var notes = false
    @State private var kept = false
    @State private var notice = ""

    var body: some View {
        let file = draft.export
        let content = notes ? draft.text : file.content
        VStack(spacing: 0) {
            HStack {
                Label(file.name, systemImage: "chevron.left.forwardslash.chevron.right")
                    .font(.headline)
                Spacer()
                if file.name != "Draft.md" {
                    Button(notes ? "Source only" : "Full reply") { notes.toggle(); notice = "" }
                }
                Button("Copy") {
                    let board = NSPasteboard.general
                    board.clearContents()
                    notice = board.setString(content, forType: .string) ? "Copied" : "Copy failed"
                }
                Button("Save As…") {
                    let panel = NSSavePanel()
                    panel.nameFieldStringValue = notes ? "Draft.md" : file.name
                    panel.begin { response in
                        guard response == .OK, let url = panel.url else { return }
                        do {
                            try content.write(to: url, atomically: true, encoding: .utf8)
                            notice = "Saved"
                        } catch { notice = "Save failed" }
                    }
                }
            }.padding(12)
            Divider()
            ScrollView {
                Text(verbatim: content).font(.system(size: 13, design: .monospaced))
                    .textSelection(.enabled).lineSpacing(4)
                    .frame(maxWidth: .infinity, alignment: .leading).padding(16)
            }.frame(maxWidth: .infinity, maxHeight: .infinity)
            Divider()
            HStack {
                Text("Not run").foregroundStyle(.secondary)
                Spacer()
                Text(notice)
                Button(kept ? "Kept" : "Keep in Bossmouse") {
                    var copy = draft
                    copy.pinned = true
                    keep(copy)
                    kept = true
                }.disabled(kept)
            }.padding(12)
        }.background(.regularMaterial)
    }
}
