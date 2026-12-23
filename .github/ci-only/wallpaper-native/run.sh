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
    test "$(git rev-parse HEAD:packages/PlatformMac/Sources)" = c7b63d78c5a76fcac1631c5f3be68bd73602abb4
    test "$(git rev-parse HEAD:packages/PlatformServices/Sources)" = 5c26d5fe8f7bb21a7e4358f3cebfbd3ba9526443
    git merge-base --is-ancestor b34a3cc07d4d7b07c85de824d161a98b12b446af HEAD
    git merge-base --is-ancestor 8f3edb4fcceb233335366c34af9931227cf059f0 HEAD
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
