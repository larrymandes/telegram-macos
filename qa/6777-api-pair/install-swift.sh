#!/usr/bin/env bash
# Swift.org signed, exact Ubuntu 24.04 x86_64 release. Never use unsigned fallback.
set -Eeuo pipefail
[[ $# == 2 && $(uname -sm) == 'Linux x86_64' ]]; . /etc/os-release; [[ $ID == ubuntu && $VERSION_ID == 24.04 ]]
work=$(realpath -m "$1"); ev=$(realpath "$2"); [[ ! -e "$work" && -d "$ev" ]]; mkdir -m700 "$work" "$work/gpg"
archive=swift-6.4.4-RELEASE-ubuntu24.04.tar.gz
url=https://download.swift.org/swift-6.4.4-release/ubuntu2404/swift-6.4.4-RELEASE/$archive
fingerprint=52BB7E3DE28A71BE22EC05FFEF80A866B47A981F
fetch(){ curl --proto '=https' --proto-redir '=https' --tlsv1.2 --fail --silent --show-error --location --connect-timeout 20 --max-time 300 --retry 1 --output "$2" "$1"; }
fetch https://swift.org/keys/release-key-swift-6.x.asc "$work/release-key.asc"
fetch "$url.sig" "$work/$archive.sig"
fetch "$url" "$work/$archive"
gpg --batch --homedir "$work/gpg" --import "$work/release-key.asc" >"$ev/swift-key-import.txt" 2>&1
gpg --batch --homedir "$work/gpg" --with-colons --list-keys > "$ev/swift-key-fingerprints.txt"
awk -F: '$1=="pub"{p++;seen=1;next} $1=="fpr"&&seen{f++;print $10;seen=0} END{if(p!=1||f!=1)exit 1}' "$ev/swift-key-fingerprints.txt" | grep -Fx "$fingerprint"
gpg --batch --homedir "$work/gpg" --no-auto-key-retrieve --status-fd 1 --verify "$work/$archive.sig" "$work/$archive" > "$ev/swift-signature.txt" 2> "$ev/swift-signature.stderr"
python3 - "$ev/swift-signature.txt" "$fingerprint" <<'PY'
import sys
lines=open(sys.argv[1]).read().splitlines(); prefix='[GNUPG:] '
status=[x[len(prefix):].split() for x in lines if x.startswith(prefix)]
assert not any(x[0] in ('BADSIG','ERRSIG','EXPKEYSIG','EXPSIG','KEYEXPIRED','SIGEXPIRED','REVKEYSIG','NO_PUBKEY','NODATA') for x in status)
valid=[x for x in status if x[0]=='VALIDSIG']; assert len(valid)==1 and (valid[0][1]==sys.argv[2] or valid[0][-1]==sys.argv[2]),valid
assert any(x[0]=='GOODSIG' for x in status)
PY
(cd "$work" && sha256sum "$archive" "$archive.sig" release-key.asc) > "$ev/swift-distribution.sha256"
# Signed archive only; no install scripts, no sudo, no mutable release alias.
tar --extract --gzip --file "$work/$archive" --directory "$work" --no-same-owner
bin="$work/${archive%.tar.gz}/usr/bin"; test -x "$bin/swift"; test -x "$bin/swiftc"
"$bin/swift" --version | tee "$ev/swift-version.txt"
grep -Fxq 'Swift version 6.4.4 (swift-6.4.4-RELEASE)' "$ev/swift-version.txt"
(cd "$bin"; sha256sum swift swiftc) > "$ev/swift-binaries.sha256"
