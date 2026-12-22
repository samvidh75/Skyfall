import Foundation
import Testing
@testable import SkyfallCore

@Test func recentMediaSurvivesLongPreferencesAndRestart() throws {
    let directory = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
    defer { try? FileManager.default.removeItem(at: directory) }
    let store = MemoryStore(directory: directory)
    for i in 0..<12 {
        store.record(task: "I prefer \(i) " + String(repeating: "a", count: 160))
    }
    store.record(task: "Play jazz on YouTube")
    let restored = MemoryStore(directory: directory)
    #expect(restored.context().contains("Recent tasks (newest first): Play jazz on YouTube"))
    try restored.clear()
    #expect(MemoryStore(directory: directory).context().isEmpty)
}
