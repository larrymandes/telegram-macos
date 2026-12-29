"""Publish only reviewed bounded synthetic result/provenance or failure phase; never products/logs/profiles."""
import hashlib,json,os,re,stat,struct,sys
from pathlib import Path
src,out=map(lambda s:Path(s).resolve(strict=True),sys.argv[1:])
assert src.is_dir() and out.is_dir() and not any(out.iterdir()) and not(out.is_relative_to(src) or src.is_relative_to(out))
allowed={
 'run-identity.json':8192,'qa-child-changes.txt':12000,'phase.txt':128,'toolchain.json':4096,
 'build/build-phase.txt':128,'build/build-exit.txt':128,'build/scope.txt':4096,'build/stage-initial.sha256':128,'build/stage.sha256':128,
 'build/target-failure.txt':80,'build/products.sha256':4096,'build/product-manifest.sha256':128,
 'build/directory-edges.json':100000,'build/Telegram.loader.txt':100000,
 'build/TelegramTests-test-runner.loader.txt':100000,'build/TelegramTests.so.loader.txt':100000,
 'native/status.json':2048,'native/result.json':250000,'native/selected.png':2500000,
}
def read(rel,cap):
 p=src/rel
 if not p.exists() and not p.is_symlink():return None
 assert p.resolve(strict=True)==p and p.parent.resolve()==p.parent
 st=p.lstat();assert stat.S_ISREG(st.st_mode) and st.st_nlink==1 and 0<=st.st_size<=cap
 if not st.st_size:return None
 with p.open('rb') as f:
  b=f.read(cap+1)
 assert len(b)==st.st_size
 return b
files={}
for name,cap in allowed.items():
 b=read(name,cap)
 if b is not None:files[name]=b
assert 'run-identity.json' in files and 'phase.txt' in files
phase=files['phase.txt'].decode().strip()
assert re.fullmatch(r'[a-z0-9-]{1,60}',phase)
if 'build/target-failure.txt' in files:
 # Independent, canonical bytes check; never pass through an arbitrary message.
 stages=b'source-guard platform-guard environment-guard official-import stock-products native-dependencies build-variables swift-build-tests products-path helpers resources product-check unknown'.split()
 generic=b'nonzero-exit limit-or-signal-status'.split()
 specific=b'swift-name swift-type swift-conformance swift-import linker-unresolved storage-full other-swift-error mixed-observations'.split()
 pairs={s+b':'+c+b'\n' for s in stages for c in generic}
 pairs.update(b'swift-build-tests:'+c+b'\n' for c in specific)
 if not (phase=='native-compile' and files.get('build/build-phase.txt')==b'exact-test-link-and-resource-stage\n'
         and re.fullmatch(rb'(?:[1-9]|[1-9][0-9]|1[0-9]{2}|2[0-4][0-9]|25[0-5])\n',files.get('build/build-exit.txt',b''))
         and files['build/target-failure.txt'] in pairs
         and ((files['build/build-exit.txt'] in (b'124\n',b'137\n',b'143\n')) ==
              files['build/target-failure.txt'].endswith(b':limit-or-signal-status\n'))):
  raise ValueError('incompatible target failure metadata')
native_status=json.loads(files.get('native/status.json',b'{}'))
ok=(phase=='native-sentinel-complete' and native_status.get('status')=='candidate-sentinel-complete-human-pixel-review-pending')
if ok:
 assert native_status=={'status':'candidate-sentinel-complete-human-pixel-review-pending','phase':'project','rerun':False,'candidate':True}
 assert files['build/build-exit.txt']==b'0\n' and files['build/stage-initial.sha256']==files['build/stage.sha256']
 meta=json.loads(files['native/result.json']); png=files['native/selected.png']
 assert meta['manifest']==files['build/product-manifest.sha256'].decode().strip()
 assert meta['argv']==['TelegramTests.BusinessShortcutFixtureQA/testNativeMountedBusinessFixture','longSelected','away','day',1200]
 assert hashlib.sha256(png).hexdigest()==meta['sha256']
 assert png[:8]==b'\x89PNG\r\n\x1a\n' and png[12:16]==b'IHDR' and struct.unpack_from('>II',png,16)==(1200,800)
 assert meta['observed']['selectedId']==101 and meta['observed']['count']==3
else:
 # Interrupted/partial result cannot be uploaded as proof.
 files.pop('native/result.json',None); files.pop('native/selected.png',None)
 assert phase!='native-sentinel-complete','complete phase disagrees with projection'
assert sum(map(len,files.values()))<=3500000
inventory=[]
for rel,b in sorted(files.items()):
 p=out/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
 inventory.append([rel,len(b),hashlib.sha256(b).hexdigest()])
(out/'inventory.json').write_text(json.dumps({'scope':'one candidate mounted fixture; no broad suite or pair comparison; human pixel review pending on success','result':'native-candidate-sentinel-complete' if ok else 'HOLD-incomplete','files':inventory},indent=2)+'\n')
