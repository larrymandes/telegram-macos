#!/usr/bin/env bash
set -Eeuo pipefail
[[ $# == 2 ]]; work=$(realpath -m "$1"); ev=$(realpath "$2"); here=$(cd -- "$(dirname -- "$0")" && pwd -P)
export GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null GIT_LFS_SKIP_SMUDGE=1 GIT_TERMINAL_PROMPT=0
export LC_ALL=C TZ=UTC
mkdir -m700 "$work"; mkdir -m700 "$work/home"
base=1df00de7a2cfe342962b976e240c658ab19b4d46
loom=81bf6cf9dd04e15a1b6cdd3bc814b3ff4fdeeea4
app="$work/app"
# Only official sources at frozen SHA. No gitlink recursion or credential persistence.
git init --quiet "$app"
git -C "$app" -c fetch.fsckObjects=true -c protocol.file.allow=never fetch --depth=1 --no-recurse-submodules --no-tags https://github.com/TelegramMessenger/telegram-macos.git "$base"
git -C "$app" -c submodule.recurse=false checkout --detach "$base"
[[ $(git -C "$app" rev-parse HEAD) == "$base" && $(git -C "$app" rev-parse HEAD^{tree}) == 0476cb25edf1f42f257e0a9719a93ef4e3966a1f && $(git -C "$app" rev-parse HEAD:packages/Loom) == "$loom" ]]
git -C "$app" fsck --full --no-dangling
git init --quiet "$app/packages/Loom"
git -C "$app/packages/Loom" -c fetch.fsckObjects=true -c protocol.file.allow=never fetch --depth=1 --no-recurse-submodules --no-tags https://github.com/TelegramMessenger/Loom.git "$loom"
git -C "$app/packages/Loom" -c submodule.recurse=false checkout --detach "$loom"
[[ $(git -C "$app/packages/Loom" rev-parse HEAD^{tree}) == b47d66b81047fe2ef1feeec257266a3d402c16ad ]]
git -C "$app/packages/Loom" fsck --full --no-dangling
[[ -z $(git -C "$app" status --porcelain --ignored --untracked-files=all) && -z $(git -C "$app/packages/Loom" status --porcelain --ignored --untracked-files=all) ]]
# Compiler installation is recorded and fails closed before any source execution on bad signature/SHA.
bash "$here/install-swift.sh" "$work/swift" "$ev"
python3 "$here/install_rust.py" "$work/rust" "$ev/rust"
# Only the just-authenticated temporary installation inputs are discarded now;
# installed toolchains and their checksum/signature evidence stay intact.
python3 - "$work" <<'PY_CLEAN'
from pathlib import Path
import shutil,sys
p=Path(sys.argv[1]); archive=p/'swift/swift-6.4.4-RELEASE-ubuntu24.04.tar.gz'; dist=p/'rust/dist'
assert archive.is_file() and not archive.is_symlink() and dist.is_dir() and not dist.is_symlink()
archive.unlink(); shutil.rmtree(dist)
assert shutil.disk_usage(p).free >= 7*1024**3, 'insufficient local scratch budget for bridge and package'
PY_CLEAN
df -h "$work" > "$ev/disk-before-native.txt"
