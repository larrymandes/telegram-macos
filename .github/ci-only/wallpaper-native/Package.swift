// swift-tools-version:5.9
import PackageDescription
let package = Package(name: "WallpaperPixelProof", platforms: [.macOS(.v13)], dependencies: [
    .package(name: "PlatformServices", path: "../../../packages/PlatformServices"),
    .package(name: "Strings", path: "../../../packages/Strings"),
    .package(name: "BoundedInflate", path: "../../../packages/BoundedInflate")
], targets: [
    .target(name: "MacKeyboardLayout"),
    .target(name: "PlatformMacSystem"),
    .target(name: "ServiceSandbox", linkerSettings: [.linkedFramework("Security")]),
    .target(name: "IsolatedBulk", dependencies: [.product(name: "BoundedMemory", package: "BoundedInflate"), .product(name: "PlatformServices", package: "PlatformServices")]),
    .target(name: "IsolatedXPC", dependencies: ["IsolatedBulk", "ServiceSandbox", .product(name: "BoundedMemory", package: "BoundedInflate"), .product(name: "PlatformServices", package: "PlatformServices")]),
    .target(name: "PlatformFormulaMac", dependencies: [.product(name: "PlatformServices", package: "PlatformServices")]),
    .target(name: "PlatformMac", dependencies: ["IsolatedXPC", "PlatformMacSystem", "MacKeyboardLayout", "PlatformFormulaMac", .product(name: "PlatformServices", package: "PlatformServices")]),
    .target(name: "WallpaperCacheCore"),
    .testTarget(name: "WallpaperNativeTests", dependencies: ["PlatformMac", "WallpaperCacheCore", .product(name: "Colors", package: "Strings"), .product(name: "PlatformServices", package: "PlatformServices")])
])
