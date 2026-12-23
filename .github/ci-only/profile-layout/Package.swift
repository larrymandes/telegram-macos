// swift-tools-version:5.9
import PackageDescription

let package = Package(name: "ProfileNativeProof", platforms: [.macOS(.v14)],
    dependencies: [.package(path: "WidgetSandbox")], targets: [
        .target(name: "HTMLBubblePolicy"),
        .testTarget(name: "ProfileProofTests", dependencies: [
            "HTMLBubblePolicy", .product(name: "WidgetSandbox", package: "WidgetSandbox"),
            .product(name: "WidgetSandboxQuickJS", package: "WidgetSandbox"),
        ])
    ])
