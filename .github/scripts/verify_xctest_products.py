#!/usr/bin/env python3
"""Check already-built Swift 6.4.4 SwiftBuild products. Only for trusted local CI builds."""
import argparse, hashlib, json, os, re, stat, struct, subprocess, sys
from pathlib import Path

SUITES = {"backend": ("TelegramEngineBackendTests", "TelegramScreenBackendTests"),
          "appwiring": ("AppWiringTests",),
          "moderation": ("PeerModerationUITests", "ModerationRulesTests")}
LAYOUT = Path("out/Products/Debug-linux-x86_64")
USAGE = b"usage: loom-screens <Loom folder> <output folder> <cache folder> [TelegramLibraries.json]"
MAX_ENTRIES, MAX_BYTES = 4096, 4 * (1 << 30)
REFERENCE = "swift-6.4.4-RELEASE, swift-package-manager BuildParameters.swift L336-388"
TOOL_PATH = "/usr/bin:/bin"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def directory(path):
    require(path.is_absolute() and ".." not in path.parts, "expected absolute path without '..': " + str(path))
    for component in (*reversed(path.parents), path):
        require(stat.S_ISDIR(component.lstat().st_mode), "non-directory or symlink: " + str(component))


def stamp(s):
    return [s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns, s.st_mode]


def write_json(out, result):
    temp = out / "inventory.json.partial"
    temp.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    temp.replace(out / "inventory.json")


def run_capture(command, env, outfile):
    try:
        # binutils/ldd only, never a test launch. Entries are from a trusted, quiescent build.
        with outfile.open("xb") as dest:
            run = subprocess.run(command, env=env, stdin=subprocess.DEVNULL,
                                 stdout=dest, stderr=subprocess.STDOUT, timeout=90, check=False)
        require(outfile.stat().st_size <= 2 * (1 << 20), f"excessive command output: {outfile.name}")
        raw = outfile.read_text(errors="replace")
        require(run.returncode == 0, f"{outfile.name}: exit {run.returncode}")
        require(not re.search(r"^(?:readelf|ldd): (?:Warning|Error):", raw, re.M | re.I),
                f"{outfile.name}: tool diagnostics")
        return raw
    except subprocess.TimeoutExpired as e:
        raise ValueError(f"{outfile.name}: timeout") from e


def verify_product(p, role, target, env, out, item):
    status = p.lstat()
    item["stat"] = stamp(status)
    require(stat.S_ISREG(status.st_mode), "expected regular file, not link/fifo/directory")
    require(0 < status.st_size <= MAX_BYTES, "empty or exceeds the file-size bound")
    if role != "test-library":
        require(status.st_mode & 0o111 and os.access(p, os.X_OK), "not an executable")
    marker = USAGE if role == "plugin-tool" else (target.encode() if role == "test-library" else b"")
    digest = hashlib.sha256()
    fd = os.open(p, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    with os.fdopen(fd, "rb") as f:
        require(stamp(os.fstat(fd)) == stamp(status), "file changed before inspection")
        hdr = f.read(64)
        require(len(hdr) == 64 and hdr[:7] == b"\x7fELF\x02\x01\x01", "not ELF64 little-endian v1")
        kind, machine, version, entry = struct.unpack_from("<HHIQ", hdr, 16)
        item.update(elf_type=kind, machine_id=machine, entry=entry)
        require(machine == 62 and version == 1, "incorrect ELF machine or version")
        require(kind == 3 if role == "test-library" else kind in (2, 3) and entry != 0,
                "incorrect ELF type or entry for " + role)
        found, tail = not marker, b""
        f.seek(0)
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
            if marker and not found:
                found = marker in tail + block
                tail = block[-(len(marker)-1):]
        item["sha256"] = digest.hexdigest()
        if marker:
            item["marker_present"] = found
        require(stamp(os.fstat(fd)) == stamp(status), "file changed while hashing")
    # Keep evidence for both executable and .so even when the policy flags a resolved dependency.
    head = run_capture(["/usr/bin/readelf", "-W", "-h", "-l", "-d", str(p)], env, out / (p.name + ".readelf"))
    require(re.search(r"^\s*DYNAMIC\s", head, re.M), "missing PT_DYNAMIC")
    interp = re.findall(r"\[Requesting program interpreter:\s*([^\]]+)\]", head)
    if role == "test-library":
        require(not interp and not re.search(r"\(FLAGS_1\).*\bPIE\b", head), "executable masquerades as shared library")
    else:
        require(interp in (["/lib64/ld-linux-x86-64.so.2"], ["/lib/x86_64-linux-gnu/ld-linux-x86-64.so.2"]),
                "missing or unexpected Linux x86_64 interpreter")
    libs = run_capture(["/usr/bin/ldd", str(p)], env, out / (p.name + ".ldd"))
    require(found, "missing known tool usage literal or test module name")
    require(not re.search(r"not found|libloom_gpui|wrong ELF|not a dynamic executable|statically linked",
                          head + "\n" + libs, re.I), "forbidden or unresolved dependency")
    require(any(re.search(r"(?:=>\s+|^\s*)/[^\n]+\s+\(0x[\da-fA-F]+\)", l) for l in libs.splitlines()),
            "no resolved dependency paths")
    require(stamp(p.lstat()) == stamp(status), "file changed during inspection")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scratch", type=Path, required=True, help="absolute fresh per-suite SwiftPM scratch")
    parser.add_argument("--suite", choices=SUITES, required=True)
    parser.add_argument("--evidence", type=Path, required=True, help="new directory, outside scratch")
    parser.add_argument("--library-dir", action="append", default=[], type=Path,
                        help="absolute explicit trusted Swift/engine/calls library directory; repeatable")
    a = parser.parse_args()
    evidence = a.evidence
    products = a.scratch / LAYOUT
    targets = SUITES[a.suite]
    expected = [("loom-screens", "plugin-tool", None)]
    for target in targets:
        expected += [(target + "-test-runner", "test-runner", target), (target + ".so", "test-library", target)]
    result = {"format": 1, "status": "HOLD", "suite": a.suite, "targets": targets,
              "layout": str(LAYOUT), "source": REFERENCE, "scratch": str(a.scratch),
              "expected": [x[0] for x in expected], "directory_entries": [], "products": [], "errors": []}
    try:
        directory(evidence.parent)
        require(evidence.is_absolute() and ".." not in evidence.parts and evidence != a.scratch and
                a.scratch not in evidence.parents, "--evidence must be absolute, new and outside scratch")
        evidence.mkdir(mode=0o700, exist_ok=False)
    except (OSError, ValueError) as e:
        print(f"HOLD: cannot establish new evidence directory: {e}", file=sys.stderr)
        return 2
    write_json(evidence, result)
    try:
        directory(products)
        resolved = []
        for d in a.library_dir:
            require(d.is_absolute() and ".." not in d.parts and ":" not in str(d) and d.is_dir(),
                    "bad explicit trusted library directory: " + str(d))
            resolved.append(str(d.resolve(strict=True)))
        require(":" not in str(products), "unsafe product path for library-path list")
        env = {"PATH": TOOL_PATH, "LANG": "C", "LC_ALL": "C",
               "LD_LIBRARY_PATH": ":".join([str(products)] + resolved)}
        result["ld_library_path"] = env["LD_LIBRARY_PATH"].split(":")
        # No recursive search or acceptance of a same-named decoy from another package/configuration.
        with os.scandir(products) as entries:
            for i, ent in enumerate(entries):
                require(i < MAX_ENTRIES, "directory inventory exceeds cap")
                result["directory_entries"].append(ent.name)
        result["directory_entries"].sort()
        unexpected = [name for name in result["directory_entries"] if
                      (name.endswith(("-test-runner", "Tests.so", ".xctest")) and name not in result["expected"])]
        if unexpected:
            result["errors"].append("unexpected test products: " + repr(unexpected))
        write_json(evidence, result)
        ids = {}
        for name, role, target in expected:
            item = {"name": name, "role": role, "target": target, "status": "HOLD"}
            result["products"].append(item)
            try:
                verify_product(products/name, role, target, env, evidence, item)
                key = tuple(item["stat"][:2])
                require(key not in ids, f"same file as {ids.get(key)}")
                ids[key] = name
                item["status"] = "verified"
            except (OSError, ValueError, subprocess.SubprocessError) as e:
                item["error"] = str(e)
                result["errors"].append(f"{name}: {e}")
            write_json(evidence, result)
        # Recheck all file identities after collection, without following symbolic links.
        directory(products)
        for item in result["products"]:
            if item["status"] == "verified":
                require(stamp((products/item["name"]).lstat()) == item["stat"], "product changed: " + item["name"])
        if not result["errors"]:
            result["status"] = "verified-products-only"
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        result["errors"].append(str(e))
    finally:
        write_json(evidence, result)
    print(f"{result['status']}: {a.suite}, {len(result['products'])}/{len(expected)} inspected; {evidence/'inventory.json'}")
    return 0 if result["status"] == "verified-products-only" else 1


if __name__ == "__main__":
    sys.exit(main())

