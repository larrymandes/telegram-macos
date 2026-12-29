#!/usr/bin/env python3
"""Generate the test-relevant Telegram host profile from #6777's exact source pair.

Usage: python3 profile.py APP NEW_OUTPUT [--side {before,after}]

Stdout is the complete, sorted SHA-256 manifest; it is emitted only after the
input Git resource subtree and all 167 output file digests pass. Source-only
projection based on Prelude.swift, SkinContracts.swift, PreludeBundle.swift
and tools/loom/compiler.py, not a Swift host export or runtime result.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile

RESOURCES = Path("packages/LoomTelegram/Sources/LoomTelegram/Resources")
SOURCE_TREE = {
    "before": "f0b4e88bf1a708c2079e56931fbcd0f43bc69907",
    "after": "796779dcdb4c6a8413ca40639851bb593d1257a8",
}
MANIFEST = { # SHA-256 of exact lines: 64 lowercase hex, space, relative path, LF.
    "before": "aec783ec408de2b6199479a1a6cbe11dfe0da885c881e6e49a7921d0a6d1d6cc",
    "after": "9231c7a7171a341c50cc5e2f12fa419c2f090743472ed1ac3f649a6c9a35f2c8",
}
BUSINESS = {
    "before": "0710375829e2a36a80faa3cc2358ba8751e44ce1494e23cb923d3c8da0b5a746",
    "after": "96888f41c5b0dd770fa6ea159b45581abeecdf91a9bd4640705453f3ae1f19c8",
}
STANDARD = {"theme", "format", "text", "time", "motion", "p2d", "g3d", "audio",
            "events", "journal", "scroll", "haptic", "effects"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def object_id(kind, data):
    return hashlib.sha1(kind + b" " + str(len(data)).encode("ascii") + b"\0" + data).digest()


def source_tree(path):
    """Compute real Git tree IDs from file bytes and executable mode, not the index."""
    require(path.is_dir() and not path.is_symlink(), f"not a source directory: {path}")
    rows = []
    for child in path.iterdir():
        mode = child.lstat().st_mode
        name = os.fsencode(child.name)
        if stat.S_ISDIR(mode):
            sort_key, tag, digest = name + b"/", b"40000", source_tree(child)
        else:
            require(stat.S_ISREG(mode), f"unexpected source file type: {child}")
            sort_key = name
            tag = b"100755" if mode & 0o111 else b"100644"
            digest = object_id(b"blob", child.read_bytes())
        rows.append((sort_key, tag + b" " + name + b"\0" + digest))
    return object_id(b"tree", b"".join(row for _, row in sorted(rows)))


def normalized(path):
    return path.read_bytes().decode("utf-8").replace("\r\n", "\n")


def expand(text):
    text = text.removesuffix("\n")
    x = [i / 32 for i in range(33)]
    alpha = [0.6] + [0.6 * (1 - t*t*t * (t*(t*6 - 15) + 10)) for t in x]
    colors = "[" + ", ".join(f"color(.background, opacity: {a!r})" for a in alpha) + "]"
    stops = "[0.0, " + ", ".join(repr(0.4 + (1 - 0.4) * i / 32) for i in range(33)) + "]"
    return text.replace("{{barFadeColors}}", colors).replace("{{barFadeStops}}", stops)


def prelude(resources):
    core = expand(normalized(resources / "prelude.loom"))
    require(not re.search(r"^//@family ", core, re.MULTILINE), "unexpected stock family marker")
    contracts = json.loads(normalized(resources / "contracts.json"))["contracts"]

    def component(name):
        return contracts[name].get("component") or name

    forwarding = []
    for name in sorted(contracts):
        c = contracts[name]
        if not c.get("base"):
            continue
        args = []
        for parameter in c["parameters"]:
            key = re.split(r"[ =:]", parameter, 1)[0]
            args.append((c.get("map") or {}).get(key, key) + ": " + key)
        if c.get("variant"):
            args.append("variant: ." + c["variant"])
        call = component(c["base"]) + "(" + ", ".join(args) + ")"
        if c.get("content") is True:
            call += " { content }"
        forwarding.append("component " + component(name) + "(" + ", ".join(c["parameters"]) + ") { " + call + " }\n")
    core += "\n" + "".join(forwarding)
    families = sorted((resources / "families").glob("*.loom"))
    require(bool(families), "no family inputs")
    for path in families:
        core += "\n//@family " + path.stem + "\n" + normalized(path)
    text = expand(core)
    require("{{barFadeColors}}" not in text and "{{barFadeStops}}" not in text, "unexpanded bar fade placeholder")
    return text


def host_libraries(catalog):
    seen = set()
    for lib in sorted(catalog, key=lambda lib: lib["name"]):
        n = lib["name"]
        require(n not in seen and re.fullmatch(r"[A-Za-z0-9_]+", n), f"duplicate or invalid library: {n}")
        seen.add(n)
        scope = lib.get("scope")
        require(scope in (None, "registry", "host"), f"unexpected library scope: {scope}")
        if n in STANDARD or scope == "host":
            continue
        names, functions = set(), []
        for raw in lib["functions"]:
            name = raw["name"]
            if not name.startswith(n + "."):
                name = n + "." + name
            kind = raw["kind"]
            require(kind in ("source", "async", "pure", "action"), f"unexpected function kind: {kind}")
            key = (name, kind == "async")
            require(key not in names, f"duplicate function: {key}")
            names.add(key)
            parameters, optional = raw.get("parameters", []), raw.get("optional", 0)
            require(type(optional) is int and 0 <= optional <= len(parameters), f"invalid optional count: {name}")
            f = dict(name=name, parameters=parameters, optional=optional, kind=kind,
                     access=raw["access"], summary=raw["summary"])
            for k in ("permission", "returnType"):
                if raw.get(k) is not None:
                    f[k] = raw[k]
            if raw.get("example") is not None:
                f["examples"] = [raw["example"]]
            sensitive = raw.get("sensitive", lib.get("sensitive"))
            if sensitive is not None:
                f["sensitive"] = sensitive
            types = raw.get("parameterTypes", [])
            if parameters and len(types) == len(parameters):
                f["parameterDetails"] = [
                    dict(name=p, type=t.removesuffix("?"), nullable=t.endswith("?"))
                    for p, t in zip(parameters, types)
                ]
            functions.append(f)
        library = dict(name=n, summary=lib["summary"], functions=functions)
        if lib.get("binding") is not None:
            library["binding"] = lib["binding"]
        yield "libraries/" + n + ".json", library


def materialize(resources, root):
    def write(name, text):
        p = root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(text.encode("utf-8"))

    def emit(name, value):
        write(name, json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n")

    write("prelude.loom", prelude(resources))
    libraries, modules = [], {}
    for rel, lib in host_libraries(json.loads(normalized(resources / "TelegramLibraries.json"))):
        emit(rel, lib)
        libraries.append(rel)
    for p in sorted((resources / "modules").glob("*.loom")):
        if not p.name.endswith(".test.loom"):
            rel = "modules/" + p.name
            write(rel, normalized(p))
            modules["telegram:" + p.stem] = rel
    require({"telegram:dates", "telegram:preview"} <= modules.keys(), "required module missing")
    emit("profile.json", dict(name="Telegram", prelude="prelude.loom", libraries=libraries,
                              modules=modules, tooling={"themeDirectory": "tools/loom/theme"}))


def checked_manifest(root, side):
    hashes = {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
              for p in sorted(root.rglob("*")) if p.is_file()}
    require(len(hashes) == 167, f"expected 167 files, found {len(hashes)}")
    expected = {"prelude.loom": "f3b47cb9042c465593409828a1c4428913daadb756a98ffd4ef046c6c255f131",
                "profile.json": "ae72140f0792636a88eab1f79817e917b8311307d7006bc400dc4a3987221f01",
                "libraries/business.json": BUSINESS[side]}
    for p, h in expected.items():
        require(hashes.get(p) == h, f"{p} hash mismatch")
    manifest = "".join(f"{h} {p}\n" for p, h in sorted(hashes.items())).encode("utf-8")
    require(hashlib.sha256(manifest).hexdigest() == MANIFEST[side], "complete manifest differs")
    return manifest


def run(app, destination, side):
    app = app.resolve(strict=True)
    require(not destination.is_symlink(), "destination cannot be a symlink")
    dest = destination.resolve()
    require(not dest.is_relative_to(app), "output must be outside app source")
    require(not os.path.lexists(dest), "destination already exists")
    src = app / RESOURCES
    digest = source_tree(src).hex()
    if side is None:
        side = next((k for k, v in SOURCE_TREE.items() if v == digest), None)
    require(side in SOURCE_TREE and SOURCE_TREE[side] == digest, f"resource tree mismatch: {digest}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".profile-", dir=dest.parent) as tmp:
        stage = Path(tmp) / "stage"
        stage.mkdir()
        materialize(src, stage)
        manifest = checked_manifest(stage, side)
        require(not os.path.lexists(dest), "destination appeared during generation")
        stage.rename(dest)
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--side", choices=["before", "after"])
    args = parser.parse_args()
    try:
        sys.stdout.buffer.write(run(args.app, args.destination, args.side))
    except (OSError, ValueError, KeyError) as e:
        sys.exit(f"profile: {e}")
