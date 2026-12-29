#!/usr/bin/env bash
# Frozen source-only #6777; QA inputs are not a native package or Swift host.
set -Eeuo pipefail
export LC_ALL=C TZ=UTC GIT_LFS_SKIP_SMUDGE=1 GIT_TERMINAL_PROMPT=0 PYTHONDONTWRITEBYTECODE=1
export GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null
unset PYTHONOPTIMIZE PYTHONPATH RUSTFLAGS CARGO_ENCODED_RUSTFLAGS RUSTC_WRAPPER RUSTC_WORKSPACE_WRAPPER
[[ $# == 2 ]]
payload="$(cd -- "$(dirname -- "$0")" && pwd -P)"
work="$(realpath -m -- "$1")"
ev="$(realpath -m -- "$2")"
base=1df00de7a2cfe342962b976e240c658ab19b4d46
base_tree=0476cb25edf1f42f257e0a9719a93ef4e3966a1f
after_tree=06ce0a191b9bbf34b0febdc643c67088d220de26
loom=81bf6cf9dd04e15a1b6cdd3bc814b3ff4fdeeea4
loom_tree=b47d66b81047fe2ef1feeec257266a3d402c16ad
ios=3424044f5e30f889be71d1c5f54e7dd8f7614a12
mkdir -p -- "$ev"
trap 'rc=$?; printf "%s\n" "$rc" > "$ev/overall.exit"; trap - EXIT; exit "$rc"' EXIT
trap 'exit 143' TERM
exec > >(tee "$ev/workflow.log") 2>&1
mkdir -- "$work"
umask 077
uname -a
cat /etc/os-release
date -u +%FT%TZ
python3 --version
git --version

# A sole QA-only child in the owner's public fork, never a production update.
[[ ${GITHUB_ACTIONS:-} == true && ${GITHUB_EVENT_NAME:-} == push ]]
[[ ${GITHUB_REPOSITORY:-} == larrymandes/telegram-macos && ${GITHUB_REPOSITORY_ID:-} == 1507483899 ]]
[[ ${GITHUB_REPOSITORY_OWNER_ID:-} == 156687843 && ${GITHUB_REF:-} == refs/heads/dot-6777-source-qa-1df00de7a2c ]]
repo="$(git -C "$payload" rev-parse --show-toplevel)"
[[ "$repo" == "$GITHUB_WORKSPACE" && "$payload" == "$repo/qa/6777" ]]
[[ "$(git -C "$repo" rev-parse HEAD)" == "$GITHUB_SHA" ]]
[[ "$(git -C "$repo" show -s --format=%P HEAD)" == "$base" ]]
[[ "$(git -C "$repo" rev-parse HEAD^1^{tree})" == "$base_tree" ]]
[[ -z "$(git -C "$repo" status --porcelain --untracked-files=all)" ]]
python3 - "$repo" "$base" <<'PY' | tee "$ev/qa-child-changes.txt"
import subprocess,sys
repo,base=sys.argv[1:]
def git(*a): return subprocess.check_output(["git","-C",repo,*a]).decode()
names = ["candidate.patch","case-pins.json","compare.py","expected-profile-after.sha256",
         "expected-profile-before.sha256","install_rust.py","pins.json",
         "profile.py","run.sh","run_tests.py"]
paths = {".github/workflows/qa-6777-source-only-1df.yml", *("qa/6777/"+n for n in names)}
fields=git("diff","--name-status","-z","--no-renames",base,"HEAD").split("\0")
assert fields.pop()=="" and len(fields)==2*len(paths)
changes=dict(zip(fields[1::2],fields[::2]))
assert set(changes)==paths and set(changes.values())=={"A"},changes
for p in sorted(paths):
    row=git("ls-tree","HEAD","--",p).strip()
    assert row.startswith(("100644 blob ","100755 blob ")),row
    print(row)
PY
(cd "$payload" && sha256sum run.sh *.py candidate.patch case-pins.json pins.json expected-profile-{before,after}.sha256) > "$ev/payload.sha256"
cp -- "$payload/pins.json" "$ev/pins.json"
(cd "$payload" && sha256sum -c - <<'SUM'
8bda3ad7048b07f2b1e9c7501885ebb68517128d6dc22855d501780d6cdd27fc  candidate.patch
9a8d4d121205fadda4086250d58e465ebe572f37259eeeb2b21447014f04b42a  case-pins.json
5cb5e10f2bce10e6f2e1c80da675f7fcd9fb92fd9369b49827f364967961b4d2  pins.json
aec783ec408de2b6199479a1a6cbe11dfe0da885c881e6e49a7921d0a6d1d6cc  expected-profile-before.sha256
9231c7a7171a341c50cc5e2f12fa419c2f090743472ed1ac3f649a6c9a35f2c8  expected-profile-after.sha256
SUM
)
fetch_exact() {
  local url="$1" sha="$2" tree="$3" dest="$4"
  git init --quiet "$dest"
  git -C "$dest" -c fetch.fsckObjects=true -c protocol.file.allow=never fetch \
    --depth=1 --no-recurse-submodules --no-tags "$url" "$sha"
  git -C "$dest" -c submodule.recurse=false checkout --detach "$sha"
  [[ "$(git -C "$dest" rev-parse HEAD)" == "$sha" ]]
  [[ "$(git -C "$dest" rev-parse HEAD^{tree})" == "$tree" ]]
  git -C "$dest" fsck --full --no-dangling
  [[ -z "$(git -C "$dest" status --porcelain --untracked-files=all)" ]]
  git -C "$dest" show -s --format=%H%n%T%n%ct HEAD
}
fetch_exact https://github.com/TelegramMessenger/telegram-macos.git "$base" "$base_tree" "$work/app-before"
fetch_exact https://github.com/TelegramMessenger/Loom.git "$loom" "$loom_tree" "$work/loom"
[[ "$(git -C "$work/app-before" ls-tree HEAD -- packages/Loom)" == "160000 commit $loom"$'\tpackages/Loom' ]]
[[ "$(git -C "$work/app-before" ls-tree HEAD -- submodules/telegram-ios)" == "160000 commit $ios"$'\tsubmodules/telegram-ios' ]]
git -C "$work/app-before" worktree add --detach "$work/app-after" "$base"
git -C "$work/app-after" apply --index --check -- "$payload/candidate.patch"
git -C "$work/app-after" apply --index -- "$payload/candidate.patch"
git -C "$work/app-after" diff --cached --check
[[ "$(git -C "$work/app-after" write-tree)" == "$after_tree" ]]
git -C "$work/app-after" diff --cached --name-status | tee "$ev/candidate-changed-paths.tsv"
python3 - "$payload/pins.json" "$work" <<'PY' | tee "$ev/blob-check.txt"
import json,sys,subprocess
from pathlib import Path
pins=json.loads(Path(sys.argv[1]).read_text()); work=Path(sys.argv[2])
def git(p,*a): return subprocess.check_output(["git","-C",str(p),*a]).decode().strip()
assert set(pins["beforeBlobs"])==set(pins["afterBlobs"]) and len(pins["afterBlobs"])==8
for side in ("before","after"):
    app=work/("app-"+side);mapping=pins[side+"Blobs"]
    for path,blob in sorted(mapping.items()):
        assert git(app,"hash-object",path)==git(app,"rev-parse",":"+path)==blob,path
        print(side,blob,path)
    if side=="after":
        assert set(git(app,"diff","--cached","--name-only").splitlines())==set(mapping)
PY
python3 "$payload/install_rust.py" "$work/rust" "$ev/rust" 2>&1 | tee "$ev/rust-install.log"
export PATH="$work/rust/toolchain/bin:$PATH" CARGO_HOME="$work/cargo-home" CARGO_TARGET_DIR="$work/cargo-target"
export RUSTC="$work/rust/toolchain/bin/rustc" CARGO_BUILD_JOBS=2 CARGO_NET_OFFLINE=true
cargo="$work/rust/toolchain/bin/cargo"
mkdir -- "$CARGO_HOME"
(
  cd -- "$work/loom/rust"
  [[ "$(git hash-object Cargo.lock)" == de863e347cc881627bf49e542833b55bcaac25a2 ]]
  "$cargo" fetch --manifest-path Cargo.toml --locked --offline
) 2>&1 | tee "$ev/cargo-fetch.log"
(
  cd -- "$work/loom/rust"
  "$cargo" build --manifest-path Cargo.toml --locked --offline --release -j 2 -p loom-tools --bin loom-tools
) 2>&1 | tee "$ev/cargo-build.log"
tool="$CARGO_TARGET_DIR/release/loom-tools"
[[ -x "$tool" ]]
sha256sum -- "$tool" | tee "$ev/runner.sha256"
problem=0
# A failed or incomplete side must not suppress the other side or comparison.
record() {
  local label="$1" rc; shift
  set +e
  (set -Eeuo pipefail; "$@") 2>&1 | tee "$ev/$label.log"
  rc=${PIPESTATUS[*]}
  set -e
  printf '%s\n' "$rc" > "$ev/$label.pipeline-exits"
  if [[ "$rc" != '0 0' ]]; then problem=1; fi
}
run_side() {
  local side="$1" app="$work/app-$1" profile="$work/profile-$1"
  sha256sum -c "$ev/runner.sha256"
  python3 "$payload/profile.py" "$app" "$profile" --side "$side" > "$ev/profile-$side.sha256"
  cmp "$ev/profile-$side.sha256" "$payload/expected-profile-$side.sha256"
  git -C "$app" ls-files --stage -- 'packages/BusinessUI/Sources/BusinessUI/Loom' \
    'packages/LoomTelegram/Sources/LoomTelegram/Resources' 'tools/loom/theme' \
    'Telegram-Mac/en.lproj/Localizable.strings' > "$ev/app-$side-input-git-blobs.txt"
  local tests_rc=0
  python3 "$payload/run_tests.py" "$tool" "$app" "$profile" "$ev/$side" "$side" || tests_rc=$?
  printf '%s\n' "$tests_rc" > "$ev/$side/run-tests.exit"
  return "$tests_rc"
}
postcheck() {
  sha256sum -c "$ev/runner.sha256"
  for dir in app-before app-after loom; do
    git -C "$work/$dir" diff --exit-code
    [[ -z "$(git -C "$work/$dir" ls-files --others)" ]]
  done
  [[ "$(git -C "$work/app-before" write-tree)" == "$base_tree" ]]
  [[ "$(git -C "$work/app-after" write-tree)" == "$after_tree" ]]
  [[ "$(git -C "$work/loom" write-tree)" == "$loom_tree" ]]
  python3 - "$work" "$ev" <<'PY'
from pathlib import Path
import hashlib,sys
work,ev=map(Path,sys.argv[1:])
def manifest(side):
    root=work/("profile-"+side)
    paths=sorted(p for p in root.rglob("*") if p.is_file())
    entries={p.relative_to(root).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    assert len(entries)==167
    original=(ev/f"profile-{side}.sha256").read_text().splitlines()
    assert dict(line.split(" ",1)[::-1] for line in original)==entries,side
    return entries
a,b=map(manifest,("before","after"))
assert a.keys()==b.keys()
assert sorted(k for k in a if a[k]!=b[k])==["libraries/business.json"]
print("Both source-derived manifests intact; only libraries/business.json differs.")
PY
}
record before-suite run_side before
record after-suite run_side after
record comparison python3 "$payload/compare.py" "$ev"
record post-check postcheck
printf '%s\n' 'Exact frozen source pair only; not Swift XCTest, native app, live account, or current HEAD.'
exit "$problem"
