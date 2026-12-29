#!/usr/bin/env bash
# Candidate sentinel: public submodule fetch only; never use --recursive or access the private iOS gitlink.
set -euo pipefail
cd "$(realpath -e "$1")"
test "$(git rev-parse HEAD)" = 1df00de7a2cfe342962b976e240c658ab19b4d46
paths=(packages/Loom third-party/widget-sandbox submodules/tlottie submodules/tg_owt submodules/tgcalls submodules/libprisma submodules/tinyasr)
git -c url.https://github.com/.insteadOf=git@github.com: submodule update --init --jobs 2 -- "${paths[@]}"
git clone --filter=blob:none --single-branch --branch loom-macos-pin https://github.com/TelegramMessenger/Telegram-iOS.git submodules/telegram-ios
cd submodules/telegram-ios
git merge-base --is-ancestor 8db26a48fea62d9f5cff6fd73783f1e74fdf487c refs/remotes/origin/loom-macos-pin
git checkout --detach 8db26a48fea62d9f5cff6fd73783f1e74fdf487c
git -c url.https://github.com/.insteadOf=git@github.com: submodule update --init --jobs 2 -- third-party/mtproto-engine third-party/td/td

cd "$(realpath -e "$1")"
# Fresh public checkouts have no additional untracked/ignored-independent source files
# before the official build generates any output. Never probe the private iOS host.
for p in "${paths[@]}" submodules/telegram-ios submodules/telegram-ios/third-party/mtproto-engine submodules/telegram-ios/third-party/td/td; do
  test -z "$(git -C "$p" status --porcelain --untracked-files=all --ignore-submodules=all)"
done
