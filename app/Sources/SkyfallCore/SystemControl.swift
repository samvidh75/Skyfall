import Foundation

/// One everyday control of the Mac itself (`system.control`): sound, media
/// keys, windows, brightness, a screenshot. What it means is here, so it is
/// tested without a Mac; `SystemControls` in SkyfallClient carries it out.
public struct SystemControl: Equatable, Sendable {
    public enum Action: String, CaseIterable, Sendable {
        case volumeUp = "volume_up", volumeDown = "volume_down", volumeSet = "volume_set", mute, unmute
        case pause, resume, nextTrack = "next_track", previousTrack = "previous_track"
        case minimize, hide, fullScreen = "full_screen", exitFullScreen = "exit_full_screen"
        case screenshot, showScreenshot = "show_screenshot", brightnessUp = "brightness_up", brightnessDown = "brightness_down"
        case lockScreen = "lock_screen", showDesktop = "show_desktop", missionControl = "mission_control"
        /// The user asked for the next `open` in words: bring it to the front,
        /// although Background mode otherwise opens behind their work.
        case showNextOpen = "show_next_open"
        /// The next website opens behind what the user is doing.
        case openNextBehind = "open_next_behind"
        /// Skip in the video on the page: "10" ahead, "-30" back.
        case seek
        /// Go to a moment of that video: "70" is 1:10.
        case seekTo = "seek_to"
        /// Work in this app's window wherever it is, without bringing it to
        /// the front ("" is back to what is on the screen).
        case workIn = "work_in"
        /// A second tab with the page of the current one.
        case duplicateTab = "duplicate_tab"
        /// Quit Chrome and open it again so that it draws behind other apps.
        case reopenChrome = "reopen_chrome"
    }

    public static let capability = "system.control"
    /// One "louder" or "quieter": about one and a half presses of the key.
    public static let volumeStep = 10

    public let action: Action
    /// The level for `volumeSet`, an app's name for `minimize`, `hide` and the
    /// full screen pair ("" is the app in front), else "".
    public let value: String

    /// nil for anything this version does not know: nothing is guessed.
    public init?(action: String, value: String) {
        guard let action = Action(rawValue: action), value.count <= 60,
              !value.unicodeScalars.contains(where: { $0.properties.generalCategory == .control }) else { return nil }
        switch action {
        case .volumeSet:
            guard !value.isEmpty, value.allSatisfy({ $0.isASCII && $0.isNumber }), let level = Int(value), level <= 100 else { return nil }
        case .seek: guard let seconds = Int(value), String(seconds) == value, seconds != 0, abs(seconds) <= 900 else { return nil }
        case .seekTo: guard let seconds = Int(value), String(seconds) == value, (0...86_400).contains(seconds) else { return nil }
        case .minimize, .hide, .fullScreen, .exitFullScreen, .workIn: break
        default: guard value.isEmpty else { return nil }
        }
        self.action = action
        self.value = value
    }

    /// The key on an Apple keyboard that does this (NX_KEYTYPE_*). Play and
    /// pause are one key: macOS gives no way to ask what is playing.
    public var mediaKey: Int? {
        switch action {
        case .pause, .resume: return 16
        case .nextTrack: return 17
        case .previousTrack: return 18
        case .brightnessUp: return 2
        case .brightnessDown: return 3
        default: return nil
        }
    }

    /// `data1` of the system-defined event for a media key going down or up.
    public static func keyData(_ key: Int, down: Bool) -> Int {
        (key << 16) | ((down ? 0xA : 0xB) << 8)
    }

    /// The volume to set when it is `now`, else nil.
    public func volume(from now: Int) -> Int? {
        switch action {
        case .volumeUp: return min(100, max(0, now) + Self.volumeStep)
        case .volumeDown: return max(0, min(100, now) - Self.volumeStep)
        case .volumeSet: return Int(value)
        default: return nil
        }
    }

    /// The script that sets the sound. Only numbers and fixed words go in it.
    public static func soundScript(volume: Int? = nil, muted: Bool? = nil) -> String {
        var line = "set volume"
        if let volume { line += " output volume \(min(100, max(0, volume)))" }
        if let muted { line += muted ? " with output muted" : " without output muted" }
        return line
    }

    /// The newest of `names` that is a screenshot: ones from macOS or Bossmouse.
    public static func newestScreenshot(_ files: [(name: String, date: Date)]) -> String? {
        files.filter { file in
            let low = file.name.lowercased()
            return ["png", "jpg", "jpeg", "heic"].contains((low as NSString).pathExtension)
                && (low.hasPrefix("screenshot") || low.hasPrefix("screen shot"))
        }.max { $0.date < $1.date }?.name
    }

    /// A screenshot's name, like the one macOS gives.
    public static func screenshotName(_ date: Date, zone: TimeZone = .current) -> String {
        let f = DateFormatter()
        f.locale = Locale(identifier: "en_US_POSIX")
        f.timeZone = zone
        f.dateFormat = "yyyy-MM-dd 'at' HH.mm.ss"
        return "Screenshot " + f.string(from: date) + ".png"
    }
}
