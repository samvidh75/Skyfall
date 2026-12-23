import CoreGraphics
import Foundation

/// Behind the lock screen no window is drawn or lists its controls, while
/// clicks would still reach apps nobody can see: nothing is done then.
enum ScreenLock {
    static var isOn: Bool { isOn(CGSessionCopyCurrentDictionary() as? [String: Any]) }
    static func isOn(_ session: [String: Any]?) -> Bool { session?["CGSSessionScreenIsLocked"] as? Bool ?? false }
}
