import Foundation
import SkyfallCore
import SkyfallClient

extension AppState {
    // Only the selected preferences and live client state are evidence.
    // Never interpolate screen content, task memory or arbitrary action text.
    var replySummary: String {
        guard voiceOn else { return "Spoken replies are off." }
        switch voiceEngine {
        case .gemini:
            let selected = GeminiSpeech.voices.contains(voiceName) ? voiceName : "Sulafat"
            let label = "Google Gemini, " + selected + ", is selected for replies."
            guard providerSpec.hasPrefix("gemini:") else { return label + " Select Gemini in Models to use it." }
            guard disclosureAccepted else { return label + " Google sharing needs approval." }
            if lockedModelAccount != nil { return label + " The saved key is locked. Choose \(unlockLabel)." }
            guard session?.speaker is GeminiSpeech else { return label + " Speech is unavailable. Check Gemini access in Models." }
            if geminiVoiceStatus.contains("unavailable") { return label + " The last speech request failed." }
            return label
        case .system: return "The Mac system voice is selected."
        case .openai:
            return session?.speaker is SystemSpeech ? "OpenAI is selected, but the Mac voice is active." : "OpenAI is selected for replies."
        }
    }

    func localSettings(_ action: String) -> String {
        if action == "shortcut" { return "Hold " + companion.talk.words + " to talk. Release to send." }
        if action == "capabilities" {
            return "I'm Bossmouse, a Mac assistant. I can calculate, search Gmail, draft emails and posts, schedule reminders and open supported sites. I can try guided tasks in Canva and Photoshop with a connected planner and access to the app. I can switch reply voices and mute or unmute spoken replies. Model and permission changes require setup."
        }
        if action == "info" {
            let input = LocalSpeechModel.named(speechModel).map { $0.name + " on this Mac" }
                ?? (voiceLocal ? "on this Mac" : "not verified")
            let planner = providerSpec.isEmpty ? "not verified" : providerSpec
            let mic = listening ? "Listening." : (live ? "Live is on." : "Push to talk with " + companion.talk.words + ".")
            return "Speech recognition is configured for " + input + ". Selected planner: " + planner
                + ". " + replySummary + " Mode: " + mode.rawValue + ". " + mic
        }
        guard mode == .background || mode == .drive, !firstLook, !quietSessions else {
            return "Settings are unchanged in this mode. Use Settings, then Voice."
        }
        switch action {
        case "offer_live":
            let text = "Turn on Live so I can see what you mean. Say yes, or press the button, and I’ll do it."
            offerLive?(text)
            return text
        case "live":
            setHandsFree(true)
            return live ? "Live is on. I can see your screen." : "Live did not start. Check the speech model in Settings, then Voice."
        case "mute": voiceOn = false
        case "unmute": voiceOn = true
        case "system":
            voiceEngine = .system
            voiceName = ""
            voiceOn = true
        default:
            guard let name = GeminiSpeech.voices.first(where: { $0.lowercased() == action }) else {
                return "I haven't changed anything. I can switch reply voices or turn spoken replies on or off."
            }
            guard geminiVoiceAllowed else {
                return "To use Google speech, select Gemini in Models and approve sharing first. Nothing changed."
            }
            voiceEngine = .gemini
            voiceName = name == "Sulafat" ? "" : name
            voiceOn = true
        }
        return replySummary
    }
}
