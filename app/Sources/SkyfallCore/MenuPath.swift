import Foundation

/// `app.menu`: read an app's menu bar, or press one entry of it. The path is
/// "File > Export As…"; "" is the names of the menus. What counts as the same
/// name and how a menu is written down is here, so it is tested without a Mac.
public struct MenuPath: Equatable, Sendable {
    public static let capability = "app.menu"
    public static let maxEntries = 60

    public struct Entry: Equatable, Sendable {
        public let title: String
        public let enabled: Bool, marked: Bool, opensMenu: Bool
        public init(title: String, enabled: Bool = true, marked: Bool = false, opensMenu: Bool = false) {
            self.title = title; self.enabled = enabled; self.marked = marked; self.opensMenu = opensMenu
        }
    }

    public let names: [String]

    /// nil for a path that is too long or holds an empty name.
    public init?(_ path: String) {
        guard path.count <= 200, !path.contains(where: \.isNewline) else { return nil }
        let parts = path.split(separator: ">", omittingEmptySubsequences: false).map { $0.trimmingCharacters(in: .whitespaces) }
        if parts == [""] { names = []; return }
        guard parts.count <= 5, !parts.contains(where: { Self.key($0).isEmpty }) else { return nil }
        names = parts
    }

    /// Case, "…" and spaces do not matter. Nothing looser: the brain checked
    /// the name it wrote, so another entry must never be pressed for it.
    public static func key(_ name: String) -> String {
        name.replacingOccurrences(of: "…", with: "").replacingOccurrences(of: "...", with: "")
            .lowercased().split(whereSeparator: \.isWhitespace).joined(separator: " ")
    }

    /// The one entry called `name`; nil when there is none or more than one.
    public static func find(_ name: String, in entries: [Entry]) -> Int? {
        let hits = entries.indices.filter { key(entries[$0].title) == key(name) }
        return hits.count == 1 ? hits[0] : nil
    }

    public static func text(_ entries: [Entry]) -> String {
        let shown = entries.filter { !$0.title.isEmpty }
        let lines = shown.prefix(maxEntries).map { e -> String in
            let notes = [e.opensMenu ? "opens a menu" : nil, e.marked ? "on" : nil, e.enabled ? nil : "not available now"].compactMap { $0 }
            let title = e.title.split(whereSeparator: \.isNewline).joined(separator: " ").prefix(80)
            return title + (notes.isEmpty ? "" : " (" + notes.joined(separator: ", ") + ")")
        }
        return lines.joined(separator: " | ") + (shown.count > maxEntries ? " | …" : "")
    }
}
