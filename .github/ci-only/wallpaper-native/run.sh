#!/bin/bash
set -euo pipefail
export GIT_TERMINAL_PROMPT=0
test "$(uname -s)" = Darwin
job=.github/ci-only/wallpaper-native
python3 "$job/extract.py" "$job"
nativeTests=packages/PlatformMac/Tests/PlatformMacTests/MacImageEncodingTests.swift
cp "$nativeTests" "$job/Tests/WallpaperNativeTests/"
cmp "$nativeTests" "$job/Tests/WallpaperNativeTests/MacImageEncodingTests.swift"
mkdir -p "$job/Sources"
cp -R packages/TelegramMedia/WallpaperCacheCore "$job/Sources/"
diff -r packages/TelegramMedia/WallpaperCacheCore "$job/Sources/WallpaperCacheCore"
# Test-only modern deployment floor. Do not change any tracked product source or claim 10.13 compatibility.
python3 - <<'PY'
from pathlib import Path
p=Path("packages/PlatformMac/Package.swift");b=p.read_bytes()
a=b"platforms: [.macOS(.v10_13)],";assert b.count(a)==1;p.write_bytes(b.replace(a,b"platforms: [.macOS(.v12)],"))
PY
test "$(git diff --name-only)" = packages/PlatformMac/Package.swift
git diff --quiet HEAD -- packages/PlatformMac/Sources packages/PlatformServices/Sources
git -c url.https://github.com/.insteadOf=git@github.com: submodule update --init --depth=1 -- packages/Loom
test "$(git -C packages/Loom rev-parse HEAD)" = "$(git ls-tree HEAD -- packages/Loom | awk '{print $3}')"
git diff -- packages/PlatformMac/Package.swift
echo "PlatformMac source tree $(git rev-parse HEAD:packages/PlatformMac/Sources); PlatformServices source $(git rev-parse HEAD:packages/PlatformServices/Sources)"
echo "Modern macOS native pixel/codec check. Postbox, XPC transport, and full Telegram app not tested."
swift test --package-path "$job" --scratch-path "$RUNNER_TEMP/wallpaper-native-build" -c release -j 3 -Xswiftc -enable-testing --filter 'testP3PNG16To8AndEightBitNoOp|testJPEGQualityAndP3Profile|testP3PatternMaskOpacity|testFloatingPointDarkRemainsTIFF|testTheInstalledCompressorIsAskedFirstAndImageIOEncodesTheRest|testWallpaperJPEGKeepsItsDisplayP3ProfileWithoutUsingTheFastCompressor' 2>&1 | tee "$RUNNER_TEMP/wallpaper-native.log"
grep -Fq 'Executed 6 tests, with 0 failures' "$RUNNER_TEMP/wallpaper-native.log"
