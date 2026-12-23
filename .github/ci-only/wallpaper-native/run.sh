#!/bin/bash
set -euo pipefail
export GIT_TERMINAL_PROMPT=0
test "$(uname -s)" = Darwin
job=.github/ci-only/wallpaper-native
evidence="$RUNNER_TEMP/wallpaper-evidence"
mkdir -p "$evidence"
options=(--package-path "$job" --scratch-path "$RUNNER_TEMP/wallpaper-native-build" -c release -j 3 -Xswiftc -enable-testing)
tests='testP3PNG16To8AndEightBitNoOp|testJPEGQualityAndP3Profile|testP3PatternMaskOpacity|testFloatingPointDarkRemainsTIFF|testTheInstalledCompressorIsAskedFirstAndImageIOEncodesTheRest|testWallpaperJPEGKeepsItsDisplayP3ProfileWithoutUsingTheFastCompressor'
case "$1" in
prepare)
    exec > >(tee "$evidence/pins.log") 2>&1
    test "$(git rev-parse HEAD:packages/PlatformMac/Sources)" = 8904d49997a0ab0833a80f24904c6415b90a9fbf
    test "$(git rev-parse HEAD:packages/PlatformServices/Sources)" = 676caeb70e59fb76d7da8c8dc40923bc63f9a014
    test "$(git rev-parse HEAD^2^{tree})" = 9f68cf0103739cc930c7e2fa4410e6c89939a067
    git merge-base --is-ancestor 48993615895b9400fbc76374ed1079e27ef2fffb HEAD
    sw_vers; uname -m; xcrun xcodebuild -version; xcrun swift --version
    python3 "$job/extract.py" "$job"
    mkdir -p "$job/Sources"
    for target in MacKeyboardLayout PlatformMacSystem ServiceSandbox IsolatedBulk IsolatedXPC PlatformFormulaMac PlatformMac; do
        cp -R "packages/PlatformMac/Sources/$target" "$job/Sources/"
        diff -r "packages/PlatformMac/Sources/$target" "$job/Sources/$target"
        echo "$target $(git rev-parse HEAD:packages/PlatformMac/Sources/$target)"
    done
    nativeTests=packages/PlatformMac/Tests/PlatformMacTests/MacImageEncodingTests.swift
    cp "$nativeTests" "$job/Tests/WallpaperNativeTests/"
    cmp "$nativeTests" "$job/Tests/WallpaperNativeTests/MacImageEncodingTests.swift"
    cp -R packages/TelegramMedia/WallpaperCacheCore "$job/Sources/"
    diff -r packages/TelegramMedia/WallpaperCacheCore "$job/Sources/WallpaperCacheCore"
    git diff --exit-code HEAD -- packages/
    echo "Real merged PlatformMac target and transitive target sources. Modern host macOS 13 deployment minimum; aggregate PlatformLoom, Postbox, XPC transport and full Telegram app not tested."
    ;;
build)
    python3 "$job/watched.py" 950 "$evidence/build.log" swift build "${options[@]}" --build-tests
    ;;
test)
    python3 "$job/watched.py" 120 "$evidence/tests.log" swift test "${options[@]}" --skip-build --filter "$tests"
    grep -Fq 'Executed 6 tests, with 0 failures' "$evidence/tests.log"
    ;;
*) exit 2 ;;
esac
