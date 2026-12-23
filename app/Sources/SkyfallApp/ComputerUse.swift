import SkyfallClient
import SwiftUI

/// The one approval: after it, Skyfall carries out what the user asks and
/// never shows an approval again, sending, posting, paying and deleting
/// included. Settings > Safety can turn asking back on. Passwords stay out.
@MainActor
enum ComputerUse {
    static let title = "Computer use"
    static let why = "Quit apps, close windows, control Chrome, read buttons, and use your mouse and keyboard to do what you ask, without asking again."
    static let limits = "This includes sending, posting, paying and deleting when you ask for them. Skyfall never enters passwords. Anyone heard during Live can use these. Press Esc twice to stop. macOS asks once about Chrome and your Desktop, Documents and Downloads folders."

    static let choices = [QuitPreference.key, QuitPreference.windows, QuitPreference.groups]

    static func allowed(_ state: AppState, store: UserDefaults = .standard) -> Bool {
        choices.allSatisfy { store.bool(forKey: $0) } && state.driveConsent && state.readsControls && !state.confirmRisky
    }

    /// Reading buttons stays as it was when this is turned off: it lets
    /// Skyfall see, not act, and has its own switch in Settings > Privacy.
    static func set(_ on: Bool, _ state: AppState, store: UserDefaults = .standard) {
        for key in choices { store.set(on, forKey: key) }
        if on { state.readsControls = true }
        state.driveConsent = on
        state.confirmRisky = !on
    }

    /// The Allow button. macOS itself asks about Chrome and each folder, once,
    /// and now, so none of it interrupts a task later.
    static func allow(_ state: AppState) {
        set(true, state)
        ChromeMediaTab.requestControl(launch: true) {
            if ChromeMediaTab.controlRefused,
               let pane = URL(string: "x-apple.systempreferences:com.apple.preference.security?Privacy_Automation") {
                DispatchQueue.main.async { NSWorkspace.shared.open(pane) }  // turn on Google Chrome under Skyfall
            }
            let files = FileManager.default
            for folder in folders {  // reading a folder's list is what makes macOS ask
                _ = try? files.contentsOfDirectory(atPath: files.homeDirectoryForCurrentUser.appendingPathComponent(folder).path)
            }
        }
    }

    nonisolated static let folders = ["Desktop", "Documents", "Downloads"]
}

/// Settings > Safety: the one switch, and each part for who wants to choose.
struct ComputerUseSettings: View {
    @ObservedObject var state: AppState
    @AppStorage(QuitPreference.key) var quit = false
    @AppStorage(QuitPreference.windows) var windows = false
    @AppStorage(QuitPreference.groups) var groups = false

    var body: some View {
        Toggle(isOn: Binding(get: { quit && windows && groups && state.driveConsent && state.readsControls && !state.confirmRisky },
                             set: { on in
                                 if on { ComputerUse.allow(state) } else { ComputerUse.set(false, state) }
                             })) {
            VStack(alignment: .leading, spacing: 2) {
                Text(ComputerUse.title)
                Text(ComputerUse.why + " " + ComputerUse.limits).font(T.callout).foregroundStyle(P.ink2)
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
        DisclosureGroup("Choose one by one") {
            Toggle("Quit one app without asking", isOn: $quit)
            Toggle("Close one identified window without asking", isOn: $windows)
            Toggle("Quit 2–5 explicitly named apps without asking", isOn: $groups)
            Toggle("Allow Drive mode: your real mouse and keyboard", isOn: $state.driveConsent)
        }
    }
}
