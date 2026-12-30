#!/usr/bin/env bash
# Within individually created Xvfb/D-Bus/loopback-only namespace and empty HOME.
set -euo pipefail
openbox >"$TMPDIR/wm.log" 2>&1 & wm=$!
trap 'kill "$wm" 2>/dev/null || true' EXIT
for n in $(seq 1 50); do
  if xprop -root _NET_SUPPORTING_WM_CHECK | grep -Eq 'window id # 0x[1-9a-fA-F][0-9a-fA-F]*'; then break; fi
  sleep .1
done
xprop -root _NET_SUPPORTING_WM_CHECK | grep -Eq 'window id # 0x[1-9a-fA-F][0-9a-fA-F]*'
/usr/bin/python3 -B "$@"
