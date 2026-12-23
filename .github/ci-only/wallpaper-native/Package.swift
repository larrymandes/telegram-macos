// swift-tools-version:5.9
import PackageDescription
let package=Package(name:"WallpaperPixelProof",platforms:[.macOS(.v13)],dependencies:[
    .package(name:"PlatformMac",path:"../../../packages/PlatformMac"),
    .package(name:"PlatformServices",path:"../../../packages/PlatformServices"),
    .package(name:"Strings",path:"../../../packages/Strings")
],targets:[
    .target(name:"WallpaperCacheCore"),
    .testTarget(name:"WallpaperNativeTests",dependencies:["WallpaperCacheCore",.product(name:"Colors",package:"Strings"),.product(name:"PlatformServices",package:"PlatformServices"),.product(name:"PlatformMac",package:"PlatformMac")])
])
