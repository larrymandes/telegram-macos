#!/usr/bin/env python3
import hashlib,json,os,shutil,stat,sys,tempfile
from pathlib import Path
src=Path(sys.argv[1]); out=Path(sys.argv[2]); assert not out.exists(); stage=Path(tempfile.mkdtemp(prefix="qa-api-seal-",dir=out.parent))
allowed=set('run-identity.txt run-start.txt disk-before-native.txt disk-before-swift.txt qa-child-changes.txt payload-check.txt prepare.log prepare.exits swift-key-import.txt swift-key-fingerprints.txt swift-signature.txt swift-signature.stderr swift-distribution.sha256 swift-version.txt swift-binaries.sha256 dependencies.json dependencies.stderr dependencies-checked.json bridge.log bridge.exits bridge.before.sha256 bridge.after.sha256 filter.txt generated-pair.json result.json driver.exit outer.exit'.split())
allowed.update('rust/'+n for n in ('integrity.json','rustc-vV.txt','cargo-vV.txt','rustc-binary.sha256','cargo-binary.sha256'))
for side in ('before','after'):
    allowed.update(side+'-'+s for s in ('source.json','source-post.json','test.log','test.exits','xctest.json','products.json'))
try:
    if not src.is_dir() or src.is_symlink(): raise ValueError('missing or linked evidence root')
    inventory=[]; total=0
    for p in sorted(src.rglob('*')):
        rel=p.relative_to(src).as_posix(); m=p.lstat()
        if stat.S_ISDIR(m.st_mode) and rel=='rust':continue
        if p.is_symlink() or rel not in allowed or not stat.S_ISREG(m.st_mode) or m.st_nlink!=1:raise ValueError('unapproved evidence '+rel)
        total+=m.st_size
        if m.st_size>24*1024**2 or total>64*1024**2:raise ValueError('size cap')
        with p.open('rb') as f: digest=hashlib.file_digest(f,'sha256').hexdigest()
        inventory.append({'path':rel,'bytes':m.st_size,'sha256':digest})
    if not inventory: raise ValueError('no diagnostics')
    for row in inventory:
        original=src/row['path']; p=stage/'proof'/row['path']; p.parent.mkdir(parents=True,exist_ok=True)
        m=original.lstat(); assert stat.S_ISREG(m.st_mode) and m.st_nlink==1 and m.st_size==row['bytes']
        with os.fdopen(os.open(original,os.O_RDONLY | os.O_NOFOLLOW),'rb') as inp,p.open('xb') as dest: shutil.copyfileobj(inp,dest)
        assert p.stat().st_size==row['bytes']
        with p.open('rb') as f: assert hashlib.file_digest(f,'sha256').hexdigest()==row['sha256']
    (stage/'inventory.json').write_text(json.dumps(inventory,indent=2)+'\n')
    os.replace(stage,out)
except (AssertionError,OSError,ValueError) as e:
    out.mkdir(mode=0o700,exist_ok=False)
    (out/'INCOMPLETE.txt').write_text('Evidence refused: '+str(e)[:320]+'\n'); raise
finally:
    if stage.exists():shutil.rmtree(stage)
