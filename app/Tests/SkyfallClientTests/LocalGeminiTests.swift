import Foundation
import Testing
@testable import SkyfallClient

@Test func geminiFilePersistsWithoutUnlock() throws {
    let fm = FileManager.default
    let root = fm.temporaryDirectory.appendingPathComponent(UUID().uuidString)
    defer { try? fm.removeItem(at: root) }
    let folder = root.appendingPathComponent("Credentials")
    let key = LocalGemini(directory: folder)
    #expect(key.read() == nil)
    #expect(key.save("mock-first"))
    #expect(LocalGemini(directory: folder).read() == "mock-first")
    #expect(!key.save("bad\nvalue"))
    #expect(key.read() == "mock-first")
    #expect(key.save("mock-second"))
    let file = folder.appendingPathComponent("gemini")
    let mode = try fm.attributesOfItem(atPath: file.path)[.posixPermissions] as? NSNumber
    #expect(mode?.intValue == 0o600)
    #expect(key.read() == "mock-second")
    try fm.setAttributes([.posixPermissions: 0o644], ofItemAtPath: file.path)
    #expect(key.read() == nil)
    #expect(key.remove())
    #expect(key.read() == nil)
    try fm.createSymbolicLink(at: file, withDestinationURL: root)
    #expect(key.read() == nil)
    #expect(key.save("mock-third"))
    #expect(key.read() == "mock-third")
}

@Test func importDoesNotClobberLaterSave() throws {
    let dir = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
    defer { try? FileManager.default.removeItem(at: dir) }
    let local = LocalGemini(directory: dir)
    #expect(local.save("old-test", replacing: false))
    #expect(LocalGemini(directory: dir).read() == "old-test")
    #expect(local.save("new-test"))
    #expect(!local.save("old-test", replacing: false))
    #expect(LocalGemini(directory: dir).read() == "new-test")
    #expect(try FileManager.default.contentsOfDirectory(atPath: dir.path) == ["gemini"])
}
