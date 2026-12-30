"""Private capture contract. No network, UI actions, CI or external publication."""
import hashlib
import json
import os
import pathlib
import re
import stat
from pathlib import Path

PRODUCTS = Path("packages/TelegramHost/.build/out/Products/Debug-linux-x86_64")
OVERLAY = Path("packages/TelegramHost/Tests/TelegramTests/BusinessShortcutFixtureQA.swift")
RUNNER = "TelegramTests-test-runner"
DSO = "TelegramTests.so"
SELECTOR = "TelegramTests.BusinessShortcutFixtureQA/testNativeBusinessRoutes"
TITLE = "Business Fixture QA"
REQUIRED = ["Telegram", RUNNER, DSO, "Info.plist", *["BusinessUI_BusinessUI.bundle/Loom/"+x+".loomb" for x in ("business.message","business.quickreplies")], "PremiumUI_PremiumUI.bundle/Loom/premium.boarding.loomb", "ChatUI_ChatUI.bundle/Loom/chat.screen.loomb"]
LIBS = [Path("packages/Loom/Devkit/gpui/target/release/libloom_gpui.so"),
        Path("core-xprojects/calls/build/x64/lib/libcall_engine.so")]
BASE = "39e8c49558264bf9779d5534aa60ca5a8b435004"
SOURCE = "2d0a73f069da95fbaf7d11f4215598abdd1cb98c"
TREES = {"after":"b5f09376f8b38fb2fd911929fe3cf538743397be"}
LOOM = "d2ee9e8677ba2ddcd521f0f41e1d11f31cbc86e9"
PATCH = "f500a19258090b5d5c27bd6143587975e6063bb894d374016113ee0f49f76b25"

def insist(condition, reason):
    if not condition: raise ValueError(reason)

def canonical_dir(p):
    p=Path(p)
    insist(p.is_absolute() and p.resolve(strict=True)==p and p.is_dir(), "noncanonical directory")
    return p

def blob(p):
    with p.open("rb") as f: return hashlib.file_digest(f, "sha256").hexdigest()

def one(p,allowed_roots):
    """No directory links anywhere at the staged path. Record final file link and bytes."""
    canonical_dir(p.parent)
    m=p.lstat()
    resolved=p.resolve(strict=True)
    insist(any(resolved.is_relative_to(Path(r)) for r in allowed_roots),"staged file resolves outside reviewed checkout roots: "+str(p))
    s=resolved.stat()
    insist(stat.S_ISREG(s.st_mode), "non-file in inventory: "+str(p))
    result={"bytes":s.st_size,"sha256":blob(resolved),"mode":stat.S_IMODE(s.st_mode)}
    if p.is_symlink(): result.update(link=os.readlink(p), resolvesTo=str(resolved))
    return result

# 39e8 build.py resources()/place(): these two fixed returned paths are directories,
# not file resources. Both are top-level stage links; no other directory link is allowed.
OFFICIAL_DIRS={"OfficialSkins":Path("skins/OfficialSkins"),"matrix":Path("Resources/premium/matrix")}

def inventory(root,checkout,allowed_roots):
    root=canonical_dir(root); checkout=canonical_dir(checkout)
    records={}
    def scan(directory,prefix="",in_official=False):
        for p in sorted(directory.iterdir()):
            rel=prefix+p.name
            if p.is_symlink() and in_official:
                raise ValueError("nested link in official directory: "+rel)
            if rel in OFFICIAL_DIRS:
                target=canonical_dir(checkout/OFFICIAL_DIRS[rel])
                insist(p.is_symlink() and os.readlink(p) in (str(target),os.path.relpath(target,p.parent)) and p.resolve(strict=True)==target,
                       "noncanonical official resource link: "+rel)
                records[rel]={"directory":True,"link":os.readlink(p),"resolvesTo":str(target)}
                scan(target,rel+"/",True)
            elif stat.S_ISDIR(p.lstat().st_mode):
                records[rel]={"directory":True}
                scan(p,rel+"/",in_official)
            else:
                records[rel]=one(p,allowed_roots)
    scan(root)
    insist(all(name in records for name in OFFICIAL_DIRS),"missing official resource directory link")
    for target in REQUIRED:
        insist(target in records and records[target].get("bytes",0)>0, "missing required product: "+target)
    for name in REQUIRED:
        insist(not (root/name).is_symlink(), "linked runner/test module")
    insist(os.access(root/RUNNER,os.X_OK),"runner is not executable")
    return records

def spec(checkout, side, extras=(), other_roots=(), overlay_digest=None):
    """Only for reviewed/pinned immutable builds. Caller independently attests source/build."""
    root=canonical_dir(checkout)
    insist(side=="after" and not extras and not set(map(str,other_roots))-{str(root)}, "exact candidate scope only")
    prod=canonical_dir(root/PRODUCTS)
    native={}
    required=[root/n for n in LIBS]+[Path(n) for n in extras]
    roots=sorted({str(root),*(str(canonical_dir(p)) for p in other_roots)})
    stage=inventory(prod,root,roots)
    insist(not (prod/"Telegram").samefile(prod/RUNNER) and not (prod/DSO).samefile(prod/RUNNER), "confused runner roles")
    for p in required:
        insist(p.is_absolute() and p.resolve(strict=True)==p, "noncanonical mapped dependency")
        insist(any(p.is_relative_to(Path(r)) for r in roots),"unscoped mapped dependency")
        insist(str(p) not in native,"duplicate native dependency")
        native[str(p)]=one(p,roots)
    overlay=root/OVERLAY
    ov=one(overlay,[root])
    insist(not overlay.is_symlink() and ov["sha256"]==overlay_digest, "fixture overlay mismatch")
    return dict(schema="business-native-routes-39e8-v1",root=str(root),side=side,base=BASE,sourceCommit=SOURCE,
                appTree=TREES[side],loom=LOOM,candidatePatch=PATCH,products=str(prod),staged=stage,
                monitoredRoots=roots,native=native,overlay=ov,selector=SELECTOR,title=TITLE)
    
def verified(path,expected,overlay_digest):
    insist(path.is_absolute() and path.resolve(strict=True)==path, "noncanonical manifest")
    raw=path.read_bytes()
    insist(re.fullmatch(r"[a-f0-9]{64}",expected) and hashlib.sha256(raw).hexdigest()==expected,"reviewed manifest digest mismatch")
    m=json.loads(raw); root=Path(m["root"])
    insist(m["side"]=="after" and m["monitoredRoots"]==[str(root)], "not exact candidate manifest")
    core={str(root/n) for n in LIBS}
    fresh=spec(root,m["side"],sorted(set(m["native"])-core),m["monitoredRoots"],overlay_digest)
    insist(fresh==m,"manifest differs from current artifacts")
    return fresh

def map_paths(data):
    parsed=[]
    for line in data.splitlines():
        bits=line.split(None,5)
        if len(bits)<6 or not bits[5].startswith("/"): continue
        path=bits[5]
        insist(not re.search(r'\\[0-7]{3}',path),"ambiguous escaped map pathname")
        maj,minr=(int(v,16) for v in bits[3].split(":"))
        parsed.append((path,os.makedev(maj,minr),int(bits[4])))
    return parsed

def mapped(m,exe_link,rows):
    prod=Path(m["products"])
    runner=prod/RUNNER
    insist(exe_link==str(runner),"wrong /proc/pid/exe")
    expected={str(runner),str(prod/DSO),*m["native"]}
    byname={Path(p).name for p in expected}
    allowed={str((prod/r).resolve()):v for r,v in m["staged"].items() if "sha256" in v}
    allowed.update(m["native"])
    checked=set()
    for raw,dev,ino in rows:
        path=Path(raw.removesuffix(" (deleted)"))
        if not (path.name in byname or str(path) in allowed or any(path.is_relative_to(Path(r)) for r in m["monitoredRoots"])): continue
        key=str(path)
        insist(raw==key and key in allowed and (key in expected or path.name not in byname),"unbound or replaced mapped path: "+raw)
        # Multiple segments are normal. Compare the mapping to the same current inode, not just its name.
        s=path.stat()
        insist((s.st_dev,s.st_ino)==(dev,ino),"mapped file/device/inode replaced")
        if key not in checked:
            v=allowed[key]
            insist(s.st_size==v["bytes"] and blob(path)==v["sha256"],"mapped bytes changed")
            checked.add(key)
    insist(expected<=checked,"missing exact runner/module/native mappings")
    return sorted(checked)

def proc_check(m,pid):
    d=Path("/proc")/str(pid)
    return mapped(m,os.readlink(d/"exe"),map_paths((d/"maps").read_text()))

def window_match(records,pid,width,previous=None):
    matched=[wid for wid,title,owner,w,h in records if (title,owner,w,h)==(TITLE,str(pid),str(width),"800")]
    insist(len(matched)==1 and (previous is None or matched[0]==previous),"missing/ambiguous/replaced visible native window")
    return matched[0]

def marker_geo(data):
    insist(data.get("previewGeometryConfirmed") is True and data.get("previewClippedBy")==[] and data.get("previewOffscreen") is False,"preview geometry absent/invalid")
    for key in ("preview","title","countRow"):
        row=data[key]
        insist(isinstance(row,dict) and row.get("clippedBy",[])==[] and row.get("offscreen",False) is False,"invalid child geometry flags")

def passed(log):
    case="BusinessShortcutFixtureQA.testNativeBusinessRoutes"
    entries=re.findall(r"^Test Case '([^']+)' (started|passed|failed|skipped)\b",log,re.M)
    insist(entries==[(case,"started"),(case,"passed")],"did not execute exactly the native case")
    summaries=re.findall(r"^\s*Executed (\d+) tests?, with (.*?) in ",log,re.M)
    insist(summaries and all(n=="1" and re.fullmatch(r"0 failures(?: \(0 unexpected\))?",result) for n,result in summaries),"not a one-test zero-failure/zero-skip summary")
