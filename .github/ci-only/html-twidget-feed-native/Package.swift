// swift-tools-version:5.9
import PackageDescription

let package = Package(
    name: "NativeFeedProof",
    platforms: [.macOS(.v13)],
    dependencies: [
        .package(name: "PlatformMac", path: "../../../packages/PlatformMac"),
        .package(name: "PlatformServices", path: "../../../packages/PlatformServices"),
    ],
    targets: [
        .target(name: "HTMLBubblePolicy"),
        .testTarget(name: "NativeFeedTests", dependencies: [
            "HTMLBubblePolicy",
            .product(name: "PlatformMac", package: "PlatformMac"),
            .product(name: "PlatformServices", package: "PlatformServices"),
        ]),
    ]
)
