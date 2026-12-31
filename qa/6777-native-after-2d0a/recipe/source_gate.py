"""Ledger for frozen source pair, public dependencies and generated engine; never edits source."""
import argparse,hashlib,json,os,stat,subprocess
from pathlib import Path
def ok(v,msg):
    if not v: raise ValueError(msg)
def git(r,*a): return subprocess.check_output(['git','-C',r,*a],text=True).strip()
def sha(p):
    with p.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
def stage_ledger(root):
    ok(root==root.resolve(strict=True),'stage path not canonical')
    out={}
    def add(p,rel):
        if rel=='native/target': return
        st=p.lstat()
        if stat.S_ISLNK(st.st_mode): raise ValueError('review staged-engine input symlink '+rel)
        if stat.S_ISDIR(st.st_mode):
            out[rel]=['directory']
            for child in sorted(p.iterdir()): add(child,rel+'/'+child.name)
        else:
            ok(stat.S_ISREG(st.st_mode),'special staged-engine file')
            out[rel]=[st.st_mode&0o111,st.st_size,sha(p)]
    for rel in ['Package.swift','.cargo','Sources','Tests','engine','native']: add(root/rel,rel)
    return hashlib.sha256(json.dumps(out,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def clean(r,ref):
    ok(git(r,'rev-parse','HEAD')==ref,'submodule '+str(r))
    ok(not git(r,'diff','--name-only','--ignore-submodules=all','HEAD'),'submodule working copy '+str(r))
    ok(not git(r,'diff','--cached','--name-only','--ignore-submodules=all','HEAD'),'submodule index '+str(r))
def attest(root,p,side):
    ok(side=='after','exact committed candidate only')
    tree=p[side+'Tree']; blobs=p[side+'Blobs']
    ok(root==root.resolve(strict=True) and git(root,'rev-parse','HEAD')==p['after'],'wrong candidate commit')
    ok(git(root,'show','-s','--format=%P','HEAD')==p['before'] and git(root,'rev-parse','HEAD^1^{tree}')==p['beforeTree'],'wrong candidate parent')
    ok(git(root,'rev-parse','HEAD^{tree}')==tree and git(root,'write-tree')==tree,'wrong candidate HEAD/index')
    rows=git(root,'diff','--no-renames','--name-status','HEAD^1','HEAD').splitlines()
    ok(set(rows)=={'M\t'+path for path in blobs} and len(rows)==len(blobs),'wrong committed candidate diff')
    ok(set(p['beforeBlobs'])==set(blobs) and all(git(root,'rev-parse','HEAD^1:'+path)==v for path,v in p['beforeBlobs'].items()),'wrong preimage')
    ok(not git(root,'diff','--cached','--name-only','--ignore-submodules=all','HEAD'),'staged source mutations')
    ok(not git(root,'diff','--name-only','--ignore-submodules=all'),'unindexed source mutations')
    for key,v in (p['appInputs']|blobs).items(): ok(git(root,'hash-object',key)==v,key)
    for path,ref in p['fullGitlinks'].items(): ok(git(root,'ls-files','--stage','--',path).startswith('160000 '+ref+' 0\t'),path)
    for path in p['requiredPublicSubs']: clean(root/path,p['fullGitlinks'][path])
    ok(git(root/'packages/Loom','rev-parse','HEAD^{tree}')==p['loomTree'],'Loom tree')
    ok(git(root/'packages/Loom','hash-object','Sources/LoomUI/Portable/ViewAutomation.swift')=='c2dedd70af750438aa582cbb2ff03332755c6a62','automation source')
    ios=root/'submodules/telegram-ios'
    clean(ios,p['iosPublicMirror'])
    ok(git(ios,'rev-parse','HEAD^{tree}')==p['iosPublicTree'],'public mirror tree')
    ok(git(ios,'rev-parse','52a7bbfe55^')==p['generatorParent'],'generator parent')
    ok(git(ios,'rev-parse',p['generatorParent']+':submodules/TelegramApi/Sources/DeserializeFunctionResponse.swift')==p['generatorCompanion'],'generator source')
    ok(git(ios,'hash-object','submodules/TelegramCore/Sources/Authorization.swift')==p['publicAuth'],'public Authorization.swift')
    for path,ref in p['iosNestedLinks'].items():
        ok(git(ios,'ls-files','--stage','--',path).startswith('160000 '+ref+' 0\t'),path)
        clean(ios/path,ref)
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('checkout',type=Path);a.add_argument('side',choices=['after']);a.add_argument('--stage',type=Path);a.add_argument('--equal')
    o=a.parse_args();p=json.loads(Path(__file__).with_name('pins.json').read_text())
    attest(o.checkout,p,o.side)
    if o.stage:
        digest=stage_ledger(o.stage)
        if o.equal: ok(digest==o.equal,'staged engine changed')
        print(digest)
