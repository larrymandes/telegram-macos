#!/usr/bin/env bash
set -euo pipefail
bin="$HOME/swift-6.4.4-RELEASE-ubuntu24.04/usr/bin"
test -x "$bin/swift"; test -x "$bin/swiftc"
export PATH="$bin:$PATH"; hash -r
swift --version | tee "$RUNNER_TEMP/native-swift-version.txt"
grep -Fx 'Swift version 6.4.4 (swift-6.4.4-RELEASE)' "$RUNNER_TEMP/native-swift-version.txt"
printf '%s\n' "$bin" >> "$GITHUB_PATH"
sudo apt-get update -qq
sudo apt-get install -y --no-install-recommends ca-certificates curl git python3 python3-pil python3-gi gir1.2-atspi-2.0 at-spi2-core clang-18 lld-18 lld llvm-18 cmake ninja-build meson nasm gperf make perl patch pkg-config gcc g++ libasound2-dev libpulse-dev libpipewire-0.3-dev libglib2.0-dev libgbm-dev libdrm-dev libegl-dev libgl-dev zlib1g-dev libx11-dev libxcomposite-dev libxdamage-dev libxext-dev libxfixes-dev libxrandr-dev libxtst-dev libfontconfig-dev libfreetype-dev libxkbcommon-dev libxkbcommon-x11-dev libxcb1-dev libwebkit2gtk-4.1-dev bubblewrap xdg-dbus-proxy binutils libwayland-dev libx11-xcb-dev libxcb-randr0-dev libxcb-xfixes0-dev xvfb xauth openbox imagemagick xdotool x11-utils x11-apps mesa-vulkan-drivers libvulkan1 fonts-dejavu-core fonts-noto-core fonts-noto-color-emoji tesseract-ocr tesseract-ocr-eng dbus-x11 iproute2
rustup toolchain install 1.100.0 --profile minimal
rustup toolchain install 1.96.1 --profile minimal
rustup default 1.100.0
pkg-config --exists 'webkit2gtk-4.1 >= 2.40' gtk+-3.0 javascriptcoregtk-4.1 libsoup-3.0
dpkg-query -W -f='${Package} ${Version}\n' | sort > "$RUNNER_TEMP/native-packages.txt"
rustup toolchain list; df -h; free -h
