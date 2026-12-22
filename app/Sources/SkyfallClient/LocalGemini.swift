import Foundation
import Darwin

/// Optional per-user storage. Written only by an explicit local Save.
/// Nothing here is bundled with the app, included in reports or logged.
struct LocalGemini {
    let directory: URL
    private let name = "gemini"
    private func folder(create: Bool) -> Int32 {
        if create {
            guard (try? FileManager.default.createDirectory(at: directory.deletingLastPathComponent(),
                withIntermediateDirectories: true)) != nil else { return -1 }
            if mkdir(directory.path, 0o700) != 0 && errno != EEXIST { return -1 }
        }
        let fd = open(directory.path, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC)
        guard fd >= 0 else { return -1 }
        var info = stat()
        guard fstat(fd, &info) == 0, info.st_uid == geteuid(), info.st_mode & 0o077 == 0 else {
            close(fd)
            return -1
        }
        return fd
    }

    func read() -> String? {
        let dir = folder(create: false)
        guard dir >= 0 else { return nil }
        defer { close(dir) }
        let fd = openat(dir, name, O_RDONLY | O_NOFOLLOW | O_CLOEXEC | O_NONBLOCK)
        guard fd >= 0 else { return nil }
        defer { close(fd) }
        var info = stat()
        guard fstat(fd, &info) == 0, info.st_uid == geteuid(), info.st_mode & 0o077 == 0,
              info.st_mode & S_IFMT == S_IFREG, info.st_nlink == 1,
              (1...4096).contains(info.st_size) else { return nil }
        var bytes = [UInt8](repeating: 0, count: Int(info.st_size))
        guard Darwin.read(fd, &bytes, Int(info.st_size)) == Int(info.st_size),
              bytes.allSatisfy({ (33...126).contains($0) }) else { return nil }
        return String(decoding: bytes, as: UTF8.self)
    }

    func save(_ value: String, replacing: Bool = true) -> Bool {
        let bytes = Array(value.utf8)
        guard (1...4096).contains(bytes.count), bytes.allSatisfy({ (33...126).contains($0) }) else { return false }
        let dir = folder(create: true)
        guard dir >= 0 else { return false }
        defer { close(dir) }
        let temp = UUID().uuidString
        let fd = openat(dir, temp, O_CREAT | O_EXCL | O_WRONLY | O_NOFOLLOW | O_CLOEXEC, 0o600)
        guard fd >= 0 else { return false }
        defer { close(fd); unlinkat(dir, temp, 0) }
        guard bytes.withUnsafeBytes({ Darwin.write(fd, $0.baseAddress, bytes.count) }) == bytes.count,
              fsync(fd) == 0 else { return false }
        // Import never races a manual replacement or overwrites an unreadable file.
        let result = replacing ? renameat(dir, temp, dir, name)
            : renameatx_np(dir, temp, dir, name, UInt32(RENAME_EXCL))
        return result == 0 && read() == value
    }

    func remove() -> Bool {
        let dir = folder(create: false)
        guard dir >= 0 else { return false }
        defer { close(dir) }
        return unlinkat(dir, name, 0) == 0
    }
}
