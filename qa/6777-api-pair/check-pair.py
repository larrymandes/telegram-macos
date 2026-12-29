#!/usr/bin/env python3
import hashlib,json,re,subprocess,sys
from pathlib import Path
from check_xctest import FRESH,check

def require(v,m):
    if not v: raise ValueError(m)
def sha(p):
    with p.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
def git(p,*a):return subprocess.check_output(['git','-C',str(p),*a]).decode().strip()
def source(root, side, pins):
    p=json.loads(pins.read_text()); loom=root/'packages/Loom'; require(git(root,'rev-parse','HEAD')==p['before'],'base'); require(git(root,'write-tree')==p[side+'Tree'],'tree'); require(git(root,'rev-parse','HEAD:packages/Loom')==git(loom,'rev-parse','HEAD')==p['loom'],'Loom pin'); require(git(loom,'rev-parse','HEAD^{tree}')==p['loomTree'],'Loom tree'); require(not git(loom,'status','--porcelain','--ignored','--untracked-files=all'),'Loom dirty'); require(not git(root,'diff','--name-only','--ignore-submodules=none'),'app unstaged'); require(not(root/'submodules/telegram-ios/.git').exists(),'iOS initialized')
    actual=set(git(root,'diff','--cached','--name-only').splitlines()); expected=set(p['afterBlobs']) if side=='after' else set(); require(actual==expected,(actual,expected)); require(not git(root,'diff','--cached','--check'),'whitespace')
    found={}
    for path,b in p[side+'Blobs'].items():require(git(root,'hash-object',path)==git(root,'rev-parse',':'+path)==b,path); found[path]=b
    extras=set(git(root,'ls-files','--others','--exclude-standard').splitlines())|set(git(root,'ls-files','--others','--ignored','--exclude-standard').splitlines()); require(all(x.startswith('rust/app/build/') for x in extras),extras)
    t=root/'packages/LoomTelegramAPI/Tests/LoomTelegramAPITests/LoomAppDataTests.swift'; s=t.read_text()
    require(all(len(re.findall(r'(?m)^\s*func '+re.escape(n)+r'\s*\(',s))==1 for n in FRESH),'selected names')
    section=s.split('func testReadNormalizationAndScopes()',1)[1].split('func testActionNormalizationAndScopes()',1)[0]
    vectors=[line.strip() for line in section.splitlines() if '(.quickReplies,' in line]; expected_vectors=['(.quickReplies, [], [false]), (.quickReplies, [false], [false]), (.quickReplies, [true], [true]),','(.quickReplies, [.null]), (.quickReplies, ["true"]), (.quickReplies, [1]), (.quickReplies, [true, false]),']
    require(vectors==(expected_vectors if side=='after' else []),'quickReplies vectors'); section2=s.split('func testGroupStatsTakeAPeer()',1)[1].split('func testAvatarDefaultsValidation()',1)[0]
    share=[x.strip() for x in section2.splitlines() if 'shareItems.normalized(' in x]; require(share==['XCTAssertEqual(LoomAppDataRead.shareItems.normalized(["q", true, 0, "forum", "-100", false, true]), ["q", true, 0, "forum", "-100", false, true])','XCTAssertNil(LoomAppDataRead.shareItems.normalized(["q", "bad", 0, "", "", false, true]))'],'frozen share')
    return {'side':side,'rootTree':p[side+'Tree'],'app':p['before'],'loom':p['loom'],'blobs':found,'tests':list(FRESH),'cacheOnlyVectorLines':vectors,'shareVectors':share,'untrackedAllowedBuildFiles':sorted(extras),'rustSourceTree':git(root,'rev-parse','HEAD:rust')}

def products(scratch, digest):
    generated={p.resolve() for p in scratch.rglob('AppData.swift') if 'plugin' in str(p.relative_to(scratch)).lower()}; require(generated and all(p.is_relative_to(scratch) and sha(p)==digest for p in generated),'plugin mismatch')
    records={}
    for n in ('LoomTelegramAPITests-test-runner','LoomTelegramAPITests.so','TextDetectionTests-test-runner','TextDetectionTests.so'):
        bins={p.resolve() for p in scratch.rglob(n)}; require(len(bins)==1 and next(iter(bins)).is_relative_to(scratch),(n,bins)); p=bins.pop()
        with p.open('rb') as f: require(f.read(4)==b'\x7fELF',p)
        records[n]={'bytes':p.stat().st_size,'sha256':sha(p),'path':str(p.relative_to(scratch))}
    objects=sorted({p.resolve() for n in ('LoomAppDataTests.swift.o','LoomAppDataTests.o') for p in scratch.rglob(n) if p.is_file() and 'LoomTelegramAPITests' in str(p.relative_to(scratch))})
    require(objects and all(p.is_relative_to(scratch) for p in objects),'test translation object missing; HOLD')
    for p in objects:
        with p.open('rb') as f: require(f.read(4)==b'\x7fELF',p)
    return {'generatedBindingSHA256':digest,'generatedPaths':sorted(str(p.relative_to(scratch)) for p in generated),'products':records,'testTranslationObjects':{str(p.relative_to(scratch)):sha(p) for p in objects}}

def graph(root, file):
    # SwiftPM JSON dependency graph, local filesystem only. Reject any additional graph/source.
    raw=json.loads(file.read_text()); actual=set(); want={'loomtelegramapi','loomtelegram','loom','telegramrust','strings','numberpluralization','platformservices','boundedinflate'}
    def walk(d):
        n=d['name'].lower(); p=Path(d['path']).resolve(); require(n in want and p.is_relative_to(root/'packages'),(n,p)); actual.add(n)
        for c in d.get('dependencies',[]):walk(c)
    walk(raw); require(actual==want,actual); return sorted(actual)

def pair(ev):
    def get(n): return json.loads((ev/n).read_text())
    def exits(n):require((ev/n).read_text().split()==['0','0'],n)
    exits('prepare.exits'); exits('bridge.exits'); exits('before-test.exits'); exits('after-test.exits');
    a,b=(get(side+'-products.json') for side in ('before','after')); sa,sb=(get(side+'-source.json') for side in ('before','after')); require(sa['rootTree']=='0476cb25edf1f42f257e0a9719a93ef4e3966a1f' and sb['rootTree']=='06ce0a191b9bbf34b0febdc643c67088d220de26','pair trees')
    for side in ('before','after'):
        require(get(side+'-xctest.json')==check((ev/(side+'-test.log')).read_text()),side)
        pre,post=get(side+'-source.json'),get(side+'-source-post.json')
        pre.pop('untrackedAllowedBuildFiles'); post.pop('untrackedAllowedBuildFiles'); require(pre==post,'source drift across build '+side)
    require(a['products']['LoomTelegramAPITests.so']['sha256']!=b['products']['LoomTelegramAPITests.so']['sha256'],'unchanged test DSO')
    x,y=a['testTranslationObjects'],b['testTranslationObjects']; require(set(x)==set(y) and all(x[n]!=y[n] for n in x),'stale test object')
    require(a['generatedBindingSHA256']=='a40a983e0fa901a3c8b26e92c9100ce0c82b1ba1a1157c395159a79a28a07148' and b['generatedBindingSHA256']=='c5689b22c78b7e4fd5fe5702e68aca8218c89b5cfbb5f8c63a5dad29333c017b','expected catalog digest')
    require((ev/'bridge.before.sha256').read_text()==(ev/'bridge.after.sha256').read_text(),'bridge changed'); require(sa['rustSourceTree']==sb['rustSourceTree']=='30530da00cb58ac137abedcadbf410b388f86543','Rust source changed')
    require(get('generated-pair.json')['completeLineArrayEqualAfterExpectedEdits']==True,'generator pair')
    return {'scope':'selected package native XCTest, one bridge and cold→incremental Swift; no app/engine/iOS/UI/CPI claim','exactPassedBefore':7,'exactPassedAfter':7,'candidateDistinctTestDSO':True,'candidateDistinctTestTranslationObjects':True,'identicalBridge':True,'zeroMatchingCompanionCounted':False}

if __name__=='__main__':
    mode,*args=sys.argv[1:]; p=lambda x:Path(x).resolve()
    if mode=='source': result=source(p(args[0]),args[1],p(args[2]))
    elif mode=='products': result=products(p(args[0]),args[1])
    elif mode=='graph': result=graph(p(args[0]),p(args[1]))
    elif mode=='pair': result=pair(p(args[0]))
    else: raise ValueError(mode)
    print(json.dumps(result,indent=2))
