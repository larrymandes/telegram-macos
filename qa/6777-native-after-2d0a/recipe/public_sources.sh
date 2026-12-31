#!/usr/bin/env bash
# Candidate sentinel: public submodule fetch only; never use --recursive or access the private iOS gitlink.
set -euo pipefail
cd "$(realpath -e "$1")"
test "$(git rev-parse HEAD)" = 2d0a73f069da95fbaf7d11f4215598abdd1cb98c
paths=(packages/Loom third-party/widget-sandbox submodules/tlottie submodules/tg_owt submodules/tgcalls submodules/libprisma submodules/tinyasr)
git -c url.https://github.com/.insteadOf=git@github.com: submodule update --init --jobs 2 -- "${paths[@]}"
git clone --filter=blob:none --single-branch --branch loom-macos-pin https://github.com/TelegramMessenger/Telegram-iOS.git submodules/telegram-ios
cd submodules/telegram-ios
git merge-base --is-ancestor f60d4c2546c93fd5fd5e303bdcbb4e7c66a5f61a refs/remotes/origin/loom-macos-pin
git checkout --detach f60d4c2546c93fd5fd5e303bdcbb4e7c66a5f61a
test "$(git rev-parse HEAD^{tree})" = 049313cd3d08c0bbc5a0bea8dde24778689df393
git -c url.https://github.com/.insteadOf=git@github.com: submodule update --init --jobs 2 -- third-party/mtproto-engine third-party/td/td

cd "$(realpath -e "$1")"
# Fresh public checkouts have no additional untracked/ignored-independent source files
# before the official build generates any output. Never probe the private iOS host.
for p in "${paths[@]}" submodules/telegram-ios submodules/telegram-ios/third-party/mtproto-engine submodules/telegram-ios/third-party/td/td; do
  test -z "$(git -C "$p" status --porcelain --untracked-files=all --ignore-submodules=all)"
done
