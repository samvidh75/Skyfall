import SkyfallClient
import SwiftUI

/// Everything Skyfall may do on this Mac without asking each time, as one
/// choice. Sending, paying, deleting, posting and passwords are not in it:
/// `confirmRisky` asks for those, and force quit always asks.
@MainActor
enum ComputerUse {
    static let title = "Computer use"
    static let why = "Quit apps, close windows, control Chrome, read buttons and use your mouse and keyboard in Drive mode, without asking each time."
    static let limits = "Skyfall still asks before it sends, posts, pays, deletes or enters a password. Anyone heard during Live can use these. Press Esc twice to stop."

    static let choices = [QuitPreference.key, QuitPreference.windows, QuitPreference.groups]

    static func allowed(_ state: AppState, store: UserDefaults = .standard) -> Bool {
        choices.allSatisfy { store.bool(forKey: $0) } && state.driveConsent && state.readsControls
    }

    /// Reading buttons stays as it was when this is turned off: it lets
    /// Skyfall see, not act, and has its own switch in Settings > Privacy.
    static func set(_ on: Bool, _ state: AppState, store: UserDefaults = .standard) {
        for key in choices { store.set(on, forKey: key) }
        if on { state.readsControls = true }
        state.driveConsent = on
    }

    /// The Allow button. macOS itself asks about Chrome, once.
    static func allow(_ state: AppState) {
        set(true, state)
        ChromeMediaTab.requestControl()
    }
}

/// Settings > Safety: the one switch, and each part for who wants to choose.
struct ComputerUseSettings: View {
    @ObservedObject var state: AppState
    @AppStorage(QuitPreference.key) var quit = false
    @AppStorage(QuitPreference.windows) var windows = false
    @AppStorage(QuitPreference.groups) var groups = false

    var body: some View {
        Toggle(isOn: Binding(get: { quit && windows && groups && state.driveConsent && state.readsControls },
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
