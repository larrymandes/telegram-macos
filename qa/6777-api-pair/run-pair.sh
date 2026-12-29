#!/usr/bin/env bash
# Caller: fresh hosted Ubuntu, verified toolchains, no external network, no account.
set -Eeuo pipefail
export LC_ALL=C TZ=UTC GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null GIT_TERMINAL_PROMPT=0 PYTHONDONTWRITEBYTECODE=1 CARGO_NET_OFFLINE=true CARGO_BUILD_JOBS=2 PYTHON=/usr/bin/python3
unset TELEGRAM_ENGINE TELEGRAM_RUST_STANDALONE LOOM_NO_SWIFT_ENGINE LOOM_DEVELOPER_CLI LOOM_RUNTIME_PROOF LOOM_PIXEL_PROOF LOOM_OPTIMIZED_DEBUG RUSTFLAGS CARGO_ENCODED_RUSTFLAGS RUSTC_WRAPPER RUSTC_WORKSPACE_WRAPPER PYTHONPATH PYTHONOPTIMIZE
[[ $# == 2 && $(uname -sm) == 'Linux x86_64' ]]; work=$(realpath "$1"); ev=$(realpath "$2"); here=$(cd -- "$(dirname -- "$0")" && pwd -P)
trap 'rc=$?; echo "$rc" > "$ev/driver.exit"' EXIT
# Only loopback in this namespace; no network access to third parties in builds or tests.
[[ $(ip -o link show | wc -l) == 1 ]]; ip -o link show | grep -Eq '^1: lo:'
[[ "$HOME" == "$work/home" ]]; app="$work/app"; cd "$app"
export PATH="$work/swift/swift-6.4.4-RELEASE-ubuntu24.04/usr/bin:$work/rust/toolchain/bin:/usr/bin:/bin"
export LD_LIBRARY_PATH="$work/swift/swift-6.4.4-RELEASE-ubuntu24.04/usr/lib/swift/linux"
export RUSTC="$work/rust/toolchain/bin/rustc" CARGO_HOME="$work/cargo-home" CARGO_TARGET_DIR="$work/cargo-target" LOOM_RUST_LIBRARY="$app/rust/app/build"
mkdir -m700 "$CARGO_HOME"; [[ ! -e "$CARGO_TARGET_DIR" && ! -e "$LOOM_RUST_LIBRARY" && ! -e "$work/swift-build" ]]
[[ $(command -v swift) == "$work/swift/swift-6.4.4-RELEASE-ubuntu24.04/usr/bin/swift" && $(command -v cargo) == "$work/rust/toolchain/bin/cargo" ]]
swift --version | grep -Fx 'Swift version 6.4.4 (swift-6.4.4-RELEASE)'; rustc -vV | grep -Fx 'release: 1.96.0'; cargo -vV | grep -Fx 'release: 1.96.0'
[[ $(git hash-object rust/app/build.sh) == 5dcb6f081d8eac29217f62aa742107e9acef5135 && $(git hash-object core-xprojects/keep-c-functions.sh) == 9d4be428d58cc336ba8406defab7b579239f0fd3 && $(git hash-object rust/Cargo.lock) == 0802bf660e8e46e6ce16fb93c4a8f76006298974 ]]
python3 "$here/check-pair.py" source "$app" before "$here/pins.json" > "$ev/before-source.json"
cat=packages/LoomTelegram/Sources/LoomTelegram/Resources/TelegramLibraries.json
for side in before after; do mkdir -p "$work/catalog-$side/$(dirname "$cat")"; done
cp "$cat" "$work/catalog-before/$cat"
filter=$(python3 "$here/check_xctest.py" --filter); printf '%s\n' "$filter" > "$ev/filter.txt"
run(){ local k=$1; shift; set +e; "$@" 2>&1 | tee "$ev/$k.log"; local rs=("${PIPESTATUS[@]}"); set -e; printf '%s\n' "${rs[@]}" > "$ev/$k.exits"; [[ ${rs[0]} == 0 && ${rs[1]} == 0 ]]; }
# Prove local standalone package graph before the one expensive Rust build.
swiftpkg=packages/LoomTelegramAPI
timeout --kill-after=10s 2m swift package --package-path "$swiftpkg" --scratch-path "$work/swift-build" --manifest-cache none show-dependencies --format json > "$ev/dependencies.json" 2> "$ev/dependencies.stderr"
python3 "$here/check-pair.py" graph "$app" "$ev/dependencies.json" > "$ev/dependencies-checked.json"
run bridge timeout --kill-after=15s 20m bash rust/app/build.sh
[[ -s "$LOOM_RUST_LIBRARY/libloom_bridge.a" ]]
python3 - "$work" <<'FREE'
import shutil,sys
assert shutil.disk_usage(sys.argv[1]).free >= 4*1024**3, 'insufficient scratch headroom for Swift build'
FREE
df -h "$work" > "$ev/disk-before-swift.txt"
sha256sum "$LOOM_RUST_LIBRARY/libloom_bridge.a" > "$ev/bridge.before.sha256"
run_side(){
 local side=$1 digest=$2 limit=$3
 python3 -X utf8 -B tools/loom-bindings --app-data "$cat" "$work/$side.expected.swift"
 printf '%s  %s\n' "$digest" "$work/$side.expected.swift" | sha256sum -c -
 run "$side-test" timeout --kill-after=20s "$limit" swift test --package-path "$swiftpkg" --scratch-path "$work/swift-build" --manifest-cache none --jobs 2 -Xswiftc -use-ld=lld -Xlinker -z -Xlinker nostart-stop-gc -Xlinker -lfreetype -Xlinker -lfontconfig --filter "$filter"
 python3 "$here/check_xctest.py" "$ev/$side-test.log" > "$ev/$side-xctest.json"
 python3 "$here/check-pair.py" products "$work/swift-build" "$digest" > "$ev/$side-products.json"
 python3 "$here/check-pair.py" source "$app" "$side" "$here/pins.json" > "$ev/$side-source-post.json"
}
run_side before a40a983e0fa901a3c8b26e92c9100ce0c82b1ba1a1157c395159a79a28a07148 30m
# Same immutable native bridge and same fresh-in-this-job Swift scratch; no cache restores.
# All 8 reviewed app changes are applied once; the test target/catalog input really changes.
printf '8bda3ad7048b07f2b1e9c7501885ebb68517128d6dc22855d501780d6cdd27fc  %s\n' "$here/candidate.patch" | sha256sum -c -
git apply --index --check -- "$here/candidate.patch"; git apply --index -- "$here/candidate.patch"
python3 "$here/check-pair.py" source "$app" after "$here/pins.json" > "$ev/after-source.json"
cp "$cat" "$work/catalog-after/$cat"
python3 "$here/verify_generated.py" "$app/tools" "$work/catalog-before" "$work/catalog-after" > "$ev/generated-pair.json"
# Incremental official Swift test, not --skip-build; digest must demonstrate real test translation update.
run_side after c5689b22c78b7e4fd5fe5702e68aca8218c89b5cfbb5f8c63a5dad29333c017b 12m
sha256sum "$LOOM_RUST_LIBRARY/libloom_bridge.a" > "$ev/bridge.after.sha256"
python3 "$here/check-pair.py" pair "$ev" > "$ev/result.json"
