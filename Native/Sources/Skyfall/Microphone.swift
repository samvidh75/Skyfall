import AppKit
import AVFoundation
import Speech
import Carbon
import LiveCore

@MainActor final class Shortcut {
    private var handler: EventHandlerRef?
    private var hotKey: EventHotKeyRef?
    private var down = false
    private var action: () -> Void = {}
    func install(_ action: @escaping () -> Void) -> Bool {
        self.action = action
        var events = [UInt32(kEventHotKeyPressed),UInt32(kEventHotKeyReleased)].map {
            EventTypeSpec(eventClass: OSType(kEventClassKeyboard), eventKind:$0)
        }
        let ok = InstallEventHandler(GetApplicationEventTarget(), { _,event,context in
            guard let event, let context else { return OSStatus(eventNotHandledErr) }
            var id = EventHotKeyID()
            guard GetEventParameter(event,EventParamName(kEventParamDirectObject),EventParamType(typeEventHotKeyID),nil,MemoryLayout<EventHotKeyID>.size,nil,&id) == noErr,
                  id.signature == 0x534B5946, id.id == 1 else { return OSStatus(eventNotHandledErr) }
            let pressed = GetEventKind(event) == kEventHotKeyPressed
            MainActor.assumeIsolated {
                let owner = Unmanaged<Shortcut>.fromOpaque(context).takeUnretainedValue()
                let trigger = pressed && !owner.down
                owner.down = pressed
                if trigger { owner.action() }
            }
            return noErr
        },2,&events,Unmanaged.passUnretained(self).toOpaque(),&handler)
        return ok == noErr && RegisterEventHotKey(UInt32(kVK_ANSI_K),UInt32(controlKey | optionKey),
            EventHotKeyID(signature:0x534B5946,id:1),GetApplicationEventTarget(),0,&hotKey) == noErr
    }
    func remove() {
        if let hotKey { UnregisterEventHotKey(hotKey) }
        if let handler { RemoveEventHandler(handler) }
    }
}

@MainActor final class Microphone {
    private let engine = AVAudioEngine()
    private var tapped = false
    private var recognition: SFSpeechRecognitionTask?
    private var recognizer: SFSpeechRecognizer?
    private var pending: Task<Void,Never>?
    private var generation = UUID()
    private var failures = 0
    private var revision: UUID?
    private var heard = ""
    private weak var service: Service?
    func start(_ live: Service) {
        guard !live.sharing else { return }
        service = live
        live.startLocal()
        live.online = false
        live.inputStatus = "Starting microphone…"
        let token = generation
        Task {
            guard generation == token else { return }
            guard AVCaptureDevice.authorizationStatus(for:.audio) == .authorized else {
                fail("Open Setup & Permissions to enable the microphone."); return
            }
            let speech = SFSpeechRecognizer.authorizationStatus()
            guard speech == .authorized else { fail("Enable Speech Recognition for Bossmouse in Privacy & Security."); return }
            recognizer = ["en-IN","en-US"].compactMap { SFSpeechRecognizer(locale: Locale(identifier:$0)) }
                .first { $0.supportsOnDeviceRecognition && $0.isAvailable }
            guard recognizer != nil else { fail("On-device English speech recognition unavailable."); return }
            live.status = "Listening"
            listen()
        }
    }
    private func listen() {
        guard let live = service, let recognizer else { return }
        let token = generation
        let input = engine.inputNode
        let format = input.outputFormat(forBus:0)
        guard format.channelCount > 0, format.sampleRate > 0 else { fail("No microphone input."); return }
        let request = SFSpeechAudioBufferRecognitionRequest()
        request.shouldReportPartialResults = true
        request.requiresOnDeviceRecognition = true
        request.contextualStrings = DirectLaunch.hints
        input.installTap(onBus:0,bufferSize:1024,format:format) { buffer,_ in request.append(buffer) }
        tapped = true
        do { try engine.start() } catch { fail("Could not start the microphone."); return }
        live.online = true
        live.inputStatus = "Listening on this Mac"
        UserDefaults.standard.set(true,forKey:"localMicResume")
        recognition = recognizer.recognitionTask(with:request) { [weak self] result,error in
            let text = result?.bestTranscription.formattedString ?? ""
            let final = result?.isFinal == true
            let code = (error as NSError?)?.code
            Task { @MainActor in
                guard let self, self.generation == token, let live = self.service else { return }
                if !text.isEmpty && text != self.heard {
                    self.failures = 0
                    if self.revision == nil { self.revision = live.plan.revision }
                    self.heard = text
                    live.inputStatus = text
                    self.pending?.cancel()
                    let delay = CommandLanguage.endpointDelay(text)
                    self.pending = Task {
                        do { try await Task.sleep(for:.milliseconds(delay)) } catch { return }
                        if self.generation == token { self.finish() }
                    }
                }
                if final || code != nil {
                    if code != nil && code != 1110 && self.heard.isEmpty { self.failures += 1 }
                    if self.failures > 3 { self.fail("Speech recognition stopped. Check the microphone."); return }
                    if code != nil { self.heard = "" }
                    self.finish()
                }
            }
        }
    }
    private func finish() {
        guard let live = service else { return }
        let command = heard.trimmingCharacters(in:.whitespacesAndNewlines.union(.punctuationCharacters))
        let version = revision ?? live.plan.revision
        reset()
        if ["stop listening","microphone off","pause bossmouse","pause boss mouse","pause skyfall"].contains(command.lowercased()) {
            stop(); return
        }
        if !command.isEmpty { live.issue = ""; live.submit(command,at:version) }
        let token = generation
        pending = Task {
            if command.isEmpty { try? await Task.sleep(for:.milliseconds(350)) }
            if !Task.isCancelled && generation == token { listen() }
        }
    }
    private func reset() {
        generation = UUID()
        pending?.cancel(); pending = nil
        if tapped { engine.inputNode.removeTap(onBus:0); tapped = false }
        engine.stop()
        recognition?.cancel(); recognition = nil
        heard = ""; revision = nil
    }
    private func fail(_ message:String) {
        stop()
        service?.issue = message
    }
    func stop(quitting:Bool = false) {
        reset()
        failures = 0; recognizer = nil
        if !quitting { UserDefaults.standard.set(false,forKey:"localMicResume") }
        service?.stop()
    }
}
