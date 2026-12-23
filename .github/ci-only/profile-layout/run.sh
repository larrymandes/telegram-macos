#!/bin/bash
set -euo pipefail
export GIT_TERMINAL_PROMPT=0
test "$(uname -s)" = Darwin
job=.github/ci-only/profile-layout
baseline=0b11a9aec9e083a902b6ad30ff29d9c1676907eb
git cat-file -e "$baseline^{commit}" 2>/dev/null || git fetch --no-tags --depth=1 origin "$baseline"
git merge-base --is-ancestor "$baseline" HEAD
test "$(git ls-tree HEAD -- third-party/widget-sandbox | awk '{print $3}')" = 87e0db1424697388e48b1f2fc0818b891b54bc8b
git -c url.https://github.com/.insteadOf=git@github.com: submodule update --init --depth=1 -- third-party/widget-sandbox
widget=third-party/widget-sandbox
test "$(git -C "$widget" rev-parse HEAD)" = 87e0db1424697388e48b1f2fc0818b891b54bc8b
git -C "$widget" -c url.https://github.com/.insteadOf=git@github.com: submodule update --init --depth=1 -- packages/ios/Sources/CQuickJS/quickjs
test "$(git -C "$widget/packages/ios/Sources/CQuickJS/quickjs" rev-parse HEAD)" = b526a817f188ef861eea7666d68361c7851673a0
mkdir -p "$job/WidgetSandbox/packages/ios"
cp "$widget/Package.swift" "$job/WidgetSandbox/Package.swift"
cp -R "$widget/packages/ios/Sources" "$job/WidgetSandbox/packages/ios/Sources"
cp -R "$widget/packages/quickjs-box" "$job/WidgetSandbox/packages/"
# Only prune unused Nova binary and its own tests in the test-only manifest. All
# QuickJS, WidgetHost and renderer source/resources come unmodified from the pin.
cat >> "$job/WidgetSandbox/Package.swift" <<'SWIFT'
package.products.removeAll { $0.name == "WidgetSandboxNova" }
package.targets.removeAll { $0.name == "NovaEngineFFI" || $0.name == "WidgetSandboxNova" || $0.name == "WidgetSandboxTests" }
SWIFT
mkdir -p "$job/Sources"
cp -R packages/HTMLBubbles/Sources/HTMLBubblePolicy "$job/Sources/HTMLBubblePolicy"
python3 "$job/extract.py" "$baseline" "$job"
swift test --package-path "$job" --scratch-path "$RUNNER_TEMP/profile-widget-build" -c release -j 3 --filter ProfileProofTests 2>&1 | tee "$RUNNER_TEMP/profile-widget.log"
grep -Fq 'Executed 2 tests, with 0 failures' "$RUNNER_TEMP/profile-widget.log"
