#!/usr/bin/env bash
# Frozen candidate-only companion. Run after separately verified QA child, app checkout, bootstrap and public dependency checks.
# Inputs: root checkout, QA payload directory outside root, fresh build evidence directory.
set -euo pipefail
umask 077
test "$#" = 3
app=$(realpath -e "$1"); side=after; q=$(realpath -e "$2"); evidence=$(realpath -e "$3"); here=$(cd "$(dirname "$0")" && pwd -P)
test "$RUNNER_OS" = Linux && test "$RUNNER_ARCH" = X64
test "$GITHUB_REPOSITORY" = larrymandes/telegram-macos
( [[ "$q/" != "$app/"* ]] && [[ "$evidence/" != "$app/"* ]] && test -z "$(ls -A "$evidence")" )
test ! -e "$app/packages/TelegramHost/.build"
cd "$app"
phase(){ printf "%s\n" "$1" >"$evidence/build-phase.txt"; }
phase candidate-source
trap 'rc=$?; printf "%s\n" "$rc" >"$evidence/build-exit.txt"' EXIT
printf "%s\n" "Candidate after only; exact eight-path patch over frozen base; full app and separate --build-tests/link/resource stage. Broad official --test unrun at 1df; historical B3/B4 broad suite red. No cache/profile/package." >"$evidence/scope.txt"
test "$(git rev-parse HEAD)" = 1df00de7a2cfe342962b976e240c658ab19b4d46
test "$(git write-tree)" = 0476cb25edf1f42f257e0a9719a93ef4e3966a1f
[[ -z "$(git status --porcelain --untracked-files=all --ignore-submodules=all)" ]]
( cd "$q" && sha256sum --strict -c "$here/payload.sha256" )
# No fallback, regeneration, upstream substitution or extra tracked product edits.
test "$(wc -c <"$q/candidate.patch")" -eq 57215
test "$(sha256sum "$q/candidate.patch" | cut -d' ' -f1)" = 8bda3ad7048b07f2b1e9c7501885ebb68517128d6dc22855d501780d6cdd27fc
git apply --index --check --whitespace=error-all "$q/candidate.patch"
git apply --index --whitespace=error-all "$q/candidate.patch"
test "$(git write-tree)" = 06ce0a191b9bbf34b0febdc643c67088d220de26
ov=packages/TelegramHost/Tests/TelegramTests/BusinessShortcutFixtureQA.swift
test ! -e "$ov"; install -m 644 "$q/BusinessShortcutFixtureQA.swift" "$ov"
python3 -B "$here/source_gate.py" "$app" "$side"
test "$(git ls-files --others --exclude-standard -- "$ov")" = "$ov"
test -z "$(git ls-files --others --exclude-standard -- packages/TelegramHost/Tests | grep -Fxv "$ov" || true)"
export CARGO_BUILD_JOBS=2 CMAKE_POLICY_VERSION_MINIMUM=3.5
cpu=$(python3 -c 'import os;s=sorted(os.sched_getaffinity(0));assert len(s)>=2;print(",".join(map(str,s[:2])))')
engine=$app/packages/TelegramHost/.build/engine
phase public-engine-stage
taskset -c "$cpu" timeout -k 15s 32m python3 -B tools/engine/stage.py --jobs 2 "$engine" >"$RUNNER_TEMP/stage-only.log" 2>&1
ledger=$(python3 -B "$here/source_gate.py" "$app" "$side" --stage "$engine")
test "${#ledger}" = 64
printf "%s\n" "$ledger" >"$evidence/stage-initial.sha256"
test "$(df -PB1 "$app" | awk 'NR==2 {print $4}')" -ge 15000000000
phase official-full-app
taskset -c "$cpu" timeout -k 20s 195m python3 -B packages/TelegramHost/build.py --engine "$engine" --configuration debug --jobs 2 >"$RUNNER_TEMP/full-build.log" 2>&1
prod=$app/packages/TelegramHost/.build/out/Products/Debug-linux-x86_64
test "$(realpath -e "$(tail -n1 "$RUNNER_TEMP/full-build.log")")" = "$prod/Telegram"
file "$prod/Telegram" | grep -Eq 'ELF 64-bit .*x86-64'
phase exact-test-link-and-resource-stage
private_progress=$(mktemp -d "$RUNNER_TEMP/qa6777-target-state.XXXXXXXX")
if taskset -c "$cpu" timeout -k 20s 58m python3 -B "$here/compile_target.py" "$app" "$engine" "$private_progress/marker" >"$RUNNER_TEMP/target-build.log" 2>&1; then :
else
  target_rc=$?
  # Keep the original nonzero status even if diagnostic projection fails.
  python3 -I "$here/project_target.py" "$private_progress/marker" "$RUNNER_TEMP/target-build.log" "$target_rc" "$evidence/target-failure.txt" >/dev/null 2>&1 || :
  exit "$target_rc"
fi
phase post-build-source-and-stage
python3 -B "$here/source_gate.py" "$app" "$side" --stage "$engine" --equal "$ledger" >"$evidence/stage.sha256"
printf '%s\n' "$side: official app and separately linked target only. No test/app session executed; original broad suite historical red, current broad suite unrun." >"$evidence/scope.txt"
phase exact-directory-edges
# Record bounded sanitized path names *before* strict freeze; no implied approval of extra directory links.
python3 -I - "$app" "$prod" "$evidence" <<'PY'
import os,json,re,stat,sys
from pathlib import Path
r,p,out=map(Path,sys.argv[1:]);items={}
def scan(d):
 for n in sorted(d.iterdir()):
  f=n.relative_to(p).as_posix()
  if n.is_symlink() and n.is_dir():
   dst=n.resolve(strict=True)
   if not dst.is_relative_to(r) or not re.fullmatch(r'[A-Za-z0-9._+ /-]{1,300}',f):raise ValueError('unreviewed or external directory edge')
   rel=dst.relative_to(r).as_posix()
   if not re.fullmatch(r'[A-Za-z0-9._+ /-]{1,500}',rel):raise ValueError('unreviewed edge')
   items[f]=rel
  elif stat.S_ISDIR(n.lstat().st_mode): scan(n)
scan(p)
if len(items)>500: raise ValueError('excessive edges')
(out/'directory-edges.json').write_text(json.dumps(items,indent=2,sort_keys=True)+'\n')
PY
# Strict V3 manifest. Unknown helper-only bundle edges are NOT added automatically.
phase complete-v3-product-inventory
python3 -B "$q/freeze.py" --checkout "$app" --side "$side" --out "$evidence/product-manifest.json"
sha256sum "$evidence/product-manifest.json" | awk '{print $1}' >"$evidence/product-manifest.sha256"
for n in Telegram TelegramTests-test-runner TelegramTests.so; do
  file "$prod/$n" | grep -Eq 'ELF 64-bit .*x86-64'; (cd "$prod"; sha256sum "$n") >>"$evidence/products.sha256"
  # Do not execute arbitrary binaries with ldd; ELF metadata only, not loaded-library proof.
  readelf -d "$prod/$n" | grep -E '\((NEEDED|RUNPATH|RPATH)\)' | cut -d'(' -f2- >"$evidence/$n.loader.txt"
done
test -s "$evidence/TelegramTests.so.loader.txt"
for t in "packages/Loom/Devkit/gpui/target/release/libloom_gpui.so" "core-xprojects/calls/build/x64/lib/libcall_engine.so"; do sha256sum "$t" >>"$evidence/products.sha256";done
git diff --exit-code --ignore-submodules=all
phase compile-gates-complete
