"""Install the exact three official Rust components into a new local prefix.

Checks both frozen digests and the corresponding official SHA256 sidecars. No
rustup, sudo, arbitrary mirror, or external installation root. Not a GPG claim.
"""
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tomllib

TARGET = "x86_64-unknown-linux-gnu"
DATE, VERSION = "2026-05-28", "1.96.0"
BASE = "https://static.rust-lang.org/dist/"
MANIFEST = "9af50610e1d82699f78a40b985c9277ae1a2c5a0bec86ae430cfe58832038285"
PINS = {
    "rustc": "7d7fa1d0cfb0fab71a956bb78f41107202c17f30ab56c45288e869a37fd9633d",
    "rust-std": "c09c7c646248f14f473f5f7a029af15ee57c3a9f9bc93dfa72d9621938586b82",
    "cargo": "dee75c3c8f9f600ad75bc0c93249e767d3047845a4dd668327ce43ab039ba266",
}
COMMITS = {
    "rustc": "ac68faa20c58cbccd01ee7208bf3b6e93a7d7f96",
    "cargo": "30a34c6821b57de0aaec83a901aca39f88f6778c",
}


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def fetch(url, path):
    subprocess.run(
        ["curl", "--proto", "=https", "--proto-redir", "=https", "--tlsv1.2",
         "--fail", "--silent", "--show-error", "--location", "--retry", "2",
         "--connect-timeout", "20", "--max-time", "180", "--output", str(path), url],
        check=True,
    )


def main(work, evidence):
    require(platform.system() == "Linux" and platform.machine() == "x86_64",
            "expected Linux x86_64")
    work.mkdir(parents=True, exist_ok=False)
    evidence.mkdir(parents=True, exist_ok=False)
    dist, prefix = work / "dist", work / "toolchain"
    dist.mkdir()
    prefix.mkdir()
    receipts = []

    def verify(path, url, expected):
        fetch(url, path)
        sidecar = dist / (path.name + ".sha256")
        fetch(url + ".sha256", sidecar)
        fields = sidecar.read_text(encoding="ascii").split()
        actual = digest(path)
        # Keep independent calculated + published evidence even on disagreement.
        receipts.append({"url": url, "bytes": path.stat().st_size,
                         "sha256": actual, "pinnedSha256": expected,
                         "officialSidecar": fields})
        (evidence / "integrity.json").write_text(json.dumps(receipts, indent=2) + "\n")
        require(bool(fields) and fields[0] == expected == actual, "checksum mismatch: " + path.name)

    manifest = dist / ("channel-rust-" + VERSION + ".toml")
    verify(manifest, BASE + manifest.name, MANIFEST)
    with manifest.open("rb") as f:
        data = tomllib.load(f)
    require(data["date"] == DATE, "unexpected Rust manifest date")
    archives = []
    for package, expected in PINS.items():
        name = f"{package}-{VERSION}-{TARGET}.tar.xz"
        url = BASE + DATE + "/" + name
        item = data["pkg"][package]["target"][TARGET]
        require(item["available"] is True and item["xz_hash"] == expected
                and item["xz_url"] == url, "manifest component drift: " + package)
        path = dist / name
        verify(path, url, expected)
        archives.append(path)

    # Authenticate ALL artifacts before executing any package installer.
    for archive in archives:
        subprocess.run(["tar", "--extract", "--xz", "--no-same-owner",
                        "--file", str(archive), "--directory", str(dist)], check=True)
        component = dist / archive.name.removesuffix(".tar.xz")
        subprocess.run(["/bin/sh", str(component / "install.sh"),
                        "--prefix=" + str(prefix), "--disable-ldconfig"],
                       cwd=component, check=True)

    for name, commit in COMMITS.items():
        binary = prefix / "bin" / name
        output = subprocess.check_output([str(binary), "-vV"], text=True,
                                        env={**os.environ, "LC_ALL": "C"})
        print(output, end="")
        (evidence / (name + "-vV.txt")).write_text(output)
        fields = dict(line.split(": ", 1) for line in output.splitlines() if ": " in line)
        require(fields.get("release") == VERSION and fields.get("commit-hash") == commit
                and fields.get("host") == TARGET, "unexpected " + name + " version identity")
        if name == "rustc":
            require(fields.get("LLVM version") == "22.1.2", "unexpected rustc LLVM")
        (evidence / (name + "-binary.sha256")).write_text(digest(binary) + "  " + name + "\n")


if __name__ == "__main__":
    main(*(Path(x).resolve() for x in sys.argv[1:]))
