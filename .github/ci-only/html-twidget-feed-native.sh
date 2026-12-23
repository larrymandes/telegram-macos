#!/bin/bash
set -euo pipefail
export GIT_TERMINAL_PROMPT=0
test "$(uname -s)" = Darwin
# The shipping project's 10.13 floor remains untouched. Validate on a modern Mac
# using the documented 12.0 local floor in a separate disposable worktree only.
stage="$RUNNER_TEMP/html-feed-native-worktree"
git worktree add --quiet --detach "$stage" HEAD
cd "$stage"
manifest=packages/PlatformMac/Package.swift
test "$(git hash-object "$manifest")" = 9f903311a4376ce625707cc5c5aa2ba85fb6c716
python3 - "$manifest" <<'PY'
from pathlib import Path
import sys
p = Path(sys.argv[1])
before = p.read_bytes()
original = b"    platforms: [.macOS(.v10_13)],"
assert before.count(original) == 1
p.write_bytes(before.replace(original, b"    platforms: [.macOS(.v12)],"))
PY
test "$(git diff --name-only)" = "$manifest"
git diff --quiet HEAD -- packages/PlatformMac/Sources packages/PlatformMac/Tests
echo "Byte-unchanged production PlatformMac source tree: $(git rev-parse HEAD:packages/PlatformMac/Sources)"
echo "Native test only; not a macOS 10.13 build or full application compatibility check."
git diff -- "$manifest"
xcrun --sdk macosx --show-sdk-version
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
swift test -v --package-path "$job" --scratch-path "$RUNNER_TEMP/html-feed-native-build" -c release -j 3 -Xswiftc -enable-testing --filter 'testOwnBoundsObserverIgnoresTheEnclosingClipAndCanBeCancelled|testFrozenBitmapRetainsItsStrideScaleAndNativeImageWhenInstalled|testRealScrollAndPreviewViewOwnership|testFeedRectanglesMatchNativeCoreGraphics' 2>&1 | tee "$RUNNER_TEMP/html-feed-native.log" | awk '
  / -module-name PlatformMac( |$)/ && match($0, /-target x86_64-apple-macosx[.0-9]+/) {
    if (!shown++) print "Effective PlatformMac compiler " substr($0, RSTART, RLENGTH)
  }
  / -frontend / || / -target / || / -cc1 / { next }
  { print }
'
python3 - "$RUNNER_TEMP/html-feed-native.log" <<'PY'
import re, sys
with open(sys.argv[1], errors="replace") as log:
    assert any(re.search(r" -module-name PlatformMac(?: |$)", s) and
               re.search(r" -target x86_64-apple-macosx12(?:\.0)*(?: |$)", s)
               for s in log), "No exact production PlatformMac compile found at the local 12.0 floor"
PY
grep -Fq 'Executed 4 tests, with 0 failures' "$RUNNER_TEMP/html-feed-native.log"
