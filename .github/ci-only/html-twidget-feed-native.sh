#!/bin/bash
set -euo pipefail
export GIT_TERMINAL_PROMPT=0
test "$(uname -s)" = Darwin
job=.github/ci-only/html-twidget-feed-native
git -c url.https://github.com/.insteadOf=git@github.com: submodule update --init --depth=1 -- packages/Loom
want=$(git ls-tree HEAD -- packages/Loom | awk '{print $3}')
actual=$(git -C packages/Loom rev-parse HEAD)
test "$actual" = "$want"
echo "Verified production Loom dependency: $actual"
mkdir -p "$job/Sources"
cp -R packages/HTMLBubbles/Sources/HTMLBubblePolicy "$job/Sources/HTMLBubblePolicy"
for suite in MacContentWindowTests MacImageEncodingTests; do
  path="packages/PlatformMac/Tests/PlatformMacTests/$suite.swift"
  cp "$path" "$job/Tests/NativeFeedTests/"
  cmp "$path" "$job/Tests/NativeFeedTests/$suite.swift"
done
# Compile the exact app-side CGRect conversion with the oracle in the same file.
# This exercises the shipped conversion, not the rest of the full app target.
adapter="$RUNNER_TEMP/html-feed-rect-adapter.swift"
awk '
  /^private extension HTMLTwidgetFeedWindow\.Rect \{$/ { count++; copying = 1 }
  copying { print }
  copying && /^}$/ { closed++; copying = 0 }
  END { if (count != 1 || closed != 1 || copying) exit 1 }
' packages/HTMLBubbles/Sources/HTMLBubbles/HTMLTwidgetFeed.swift > "$adapter"
test -s "$adapter"
printf '\n' >> "$job/Tests/NativeFeedTests/FeedOwnershipTests.swift"
cat "$adapter" >> "$job/Tests/NativeFeedTests/FeedOwnershipTests.swift"
swift test --package-path "$job" --scratch-path "$RUNNER_TEMP/html-feed-native-build" -c release -j 3 -Xswiftc -enable-testing --filter 'testOwnBoundsObserverIgnoresTheEnclosingClipAndCanBeCancelled|testFrozenBitmapRetainsItsStrideScaleAndNativeImageWhenInstalled|testRealScrollAndPreviewViewOwnership|testFeedRectanglesMatchNativeCoreGraphics' 2>&1 | tee "$RUNNER_TEMP/html-feed-native.log"
grep -Fq 'Executed 4 tests, with 0 failures' "$RUNNER_TEMP/html-feed-native.log"
