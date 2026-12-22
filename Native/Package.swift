// swift-tools-version: 5.10
import PackageDescription
let package = Package(name: "SkyfallNative", platforms: [.macOS(.v14)], targets: [
    .target(name: "LiveCore"),
    .testTarget(name: "LiveCoreTests", dependencies: ["LiveCore"])
])
