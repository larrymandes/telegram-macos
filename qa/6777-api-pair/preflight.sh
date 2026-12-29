#!/usr/bin/env bash
set -Eeuo pipefail
[[ $# == 1 ]]; ev=$(realpath "$1"); root=$(realpath "$GITHUB_WORKSPACE"); here=$(cd -- "$(dirname -- "$0")" && pwd -P)
[[ $GITHUB_ACTIONS == true && $GITHUB_EVENT_NAME == push && $GITHUB_RUN_ATTEMPT == 1 && $GITHUB_REPOSITORY == larrymandes/telegram-macos && $GITHUB_REPOSITORY_ID == 1507483899 && $GITHUB_REPOSITORY_OWNER_ID == 156687843 && $GITHUB_REF == refs/heads/dot-6777-api-qa-1df00de7a2c && $here == "$root/qa/6777-api-pair" ]]
cd "$root"; test "$(git rev-parse HEAD)" = "$GITHUB_SHA"; test "$(git show -s --format=%P HEAD)" = 1df00de7a2cfe342962b976e240c658ab19b4d46
[[ $(git rev-parse HEAD^1^{tree}) == 0476cb25edf1f42f257e0a9719a93ef4e3966a1f ]]; test -z "$(git status --porcelain --untracked-files=all)"
python3 - <<'PY' > "$ev/qa-child-changes.txt"
import subprocess
qa='qa/6777-api-pair/'; names=('candidate.patch','pins.json','check_xctest.py','verify_generated.py','install_rust.py','install-swift.sh','preflight.sh','prepare.sh','run-pair.sh','check-pair.py','seal.py','SHA256SUMS')
expected={'.github/workflows/qa-6777-api-only-1df.yml',*(qa+n for n in names)}
f=subprocess.check_output(['git','diff','--name-status','-z','--no-renames','HEAD^1','HEAD']).decode().split('\0'); assert f.pop()=='' and len(f)==2*len(expected)
assert set(f[1::2])==expected and set(f[::2])=={'A'},f
for p in sorted(expected):
 row=subprocess.check_output(['git','ls-tree','HEAD','--',p]).decode().strip(); assert row.startswith(('100644 blob ','100755 blob ')); print(row)
PY
(cd "$here"; sha256sum -c SHA256SUMS) | tee "$ev/payload-check.txt"
