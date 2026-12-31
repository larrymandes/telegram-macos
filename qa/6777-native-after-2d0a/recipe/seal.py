"""Only bounded redacted candidate route receipts and screenshots; not raw logs/profiles."""
import hashlib,json,re,stat,struct,sys
from pathlib import Path
src,out=map(lambda s:Path(s).resolve(strict=True),sys.argv[1:])
assert src.is_dir() and out.is_dir() and not any(out.iterdir()) and not(out.is_relative_to(src) or src.is_relative_to(out))
routes=('away','greetings','quickreplies'); phases=('hub','parent','editor','returned')
allowed={'run-identity.json':8192,'qa-child-changes.txt':16000,'phase.txt':128,'toolchain.json':4096,'build/build-phase.txt':128,'build/build-exit.txt':128,'build/target-failure.txt':80,'build/official-failure.txt':80,'build/scope.txt':4096,'build/stage-initial.sha256':128,'build/stage.sha256':128,'build/products.sha256':4096,'build/product-manifest.sha256':128,'build/directory-edges.json':100000,'build/Telegram.loader.txt':100000,'build/TelegramTests-test-runner.loader.txt':100000,'build/TelegramTests.so.loader.txt':100000,'native/status.json':2048}
for r in routes:
 allowed['native/'+r+'/result.json']=250000
 for p in phases:allowed['native/'+r+'/'+p+'.png']=2500000
def read(rel,cap):
 p=src/rel
 if not p.exists() and not p.is_symlink():return None
 assert p.resolve(strict=True)==p and p.parent.resolve()==p.parent
 st=p.lstat();assert stat.S_ISREG(st.st_mode) and st.st_nlink==1 and 0<st.st_size<=cap
 with p.open('rb') as f:b=f.read(cap+1)
 assert len(b)==st.st_size
 return b
files={n:b for n,m in allowed.items() if (b:=read(n,m)) is not None}
assert 'run-identity.json' in files and 'phase.txt' in files
identity=json.loads(files['run-identity.json']);phase=files['phase.txt'].decode().strip()
assert re.fullmatch(r'[a-z0-9-]{1,60}',phase)
assert identity['base']=='39e8c49558264bf9779d5534aa60ca5a8b435004' and identity['baseTree']=='5cebbc39d6d4c7cc5a1a326001652b1e3f7f7947'
assert identity['sourceCommit']=='2d0a73f069da95fbaf7d11f4215598abdd1cb98c' and identity['tree']=='b5f09376f8b38fb2fd911929fe3cf538743397be'
assert identity['stockReceipt']=={'run': '52818120383', 'job': '163496678388', 'qaChild': 'ee8f9ccaaa9f9b297ff0837649d9e0e55a089104', 'qaTree': '6da2c405e5233f2029914952ce4a0e7277e606e4', 'artifact': '18274571248', 'zipBytes': 2440686, 'zipSHA256': 'e165bb44919c35937b178162fecb048f6fc6dee3b02504eaca0c57290ce62289', 'inventorySHA256': 'd03b8e4b36a0fe577496e84907e958e52843193a249f6534a8f1c05cebc1aad8'}
assert identity['loom']=='d2ee9e8677ba2ddcd521f0f41e1d11f31cbc86e9' and identity['publicIOS']=='f60d4c2546c93fd5fd5e303bdcbb4e7c66a5f61a'
assert identity['publicIOSTree']=='049313cd3d08c0bbc5a0bea8dde24778689df393' and identity['privateIOSAccess'] is False
assert identity['side']=='after' and identity['GITHUB_RUN_ATTEMPT']=='1' and identity['GITHUB_REPOSITORY']=='larrymandes/telegram-macos'
# Independently admit only fixed official R4 states. A missing diagnostic is
# still a HOLD (e.g. killed runner), never a reconstructed source diagnosis.
official=files.get('build/official-failure.txt')
bphase=files.get('build/build-phase.txt')
if official is not None or bphase in (b'official-driver-command\n',b'official-product-path\n',b'official-product-elf\n'):
 rc=files.get('build/build-exit.txt')
 if not (files['phase.txt']==b'native-compile\n' and 'build/target-failure.txt' not in files
         and 'native/status.json' not in files and not any(k.startswith('native/') for k in files)
         and all(k in {'build/official-failure.txt','build/build-phase.txt','build/build-exit.txt','build/stage-initial.sha256','build/scope.txt'} for k in files if k.startswith('build/'))
         and (rc is None or re.fullmatch(rb'(?:[1-9][0-9]?|1[0-9]{2}|2[0-4][0-9]|25[0-5])\n',rc))):
  raise ValueError('incompatible official failure metadata')
 if official is not None:
  pairs={b'driver:'+c+b':none\n' for c in b'unknown storage-full memory-resource timeout-status signal-range-status'.split()}
  pairs.update(b'swift-telegram:'+c+b':none\n' for c in b'unknown swift-name swift-type swift-conformance swift-import linker storage-full other-swift-error mixed child-signal-observed'.split())
  pairs.update(b'swift-telegram:'+c+b':bp-'+n+b'\n' for c in b'swift-name swift-type swift-conformance swift-import other-swift-error'.split() for n in b'46 47 69 70 71 72 73 74 75 76 77 78'.split())
  if not (bphase==b'official-driver-command\n' and rc is not None and official in pairs
          and ((int(rc)==124)==(official==b'driver:timeout-status:none\n'))
          and ((129<=int(rc)<=192)==(official==b'driver:signal-range-status:none\n'))):
   raise ValueError('invalid official diagnostic code')
# Independently admit only the V2 diagnostic code, never arbitrary stdout or messages.
if 'build/target-failure.txt' in files:
 stages=b'source-guard platform-guard environment-guard official-import stock-products native-dependencies build-variables swift-build-tests products-path helpers resources product-check unknown'.split()
 generic=b'nonzero-exit limit-or-signal-status'.split()
 specific=b'swift-name swift-type swift-conformance swift-import linker-unresolved storage-full other-swift-error mixed-observations'.split()
 pairs={s+b':'+c+b'\n' for s in stages for c in generic}
 pairs.update(b'swift-build-tests:'+c+b'\n' for c in specific)
 failure=files['build/target-failure.txt'];rc=files.get('build/build-exit.txt',b'')
 # Code/class biconditional: signal/limit category iff actual exit is 124, 137 or 143.
 # Enforce exact failed target-link phase and canonical numeric exit, and reject contradictory native status.
 if not (files['phase.txt']==b'native-compile\n'
         and files.get('build/build-phase.txt')==b'exact-test-link-and-resource-stage\n'
         and 'native/status.json' not in files
         and re.fullmatch(rb'(?:[1-9]|[1-9][0-9]|1[0-9]{2}|2[0-4][0-9]|25[0-5])\n',rc)
         and failure in pairs
         and ((rc in (b'124\n',b'137\n',b'143\n')) == failure.endswith(b':limit-or-signal-status\n'))):
  raise ValueError('incompatible target failure metadata')
status=json.loads(files.get('native/status.json',b'{}'))
ok=phase=='native-three-routes-complete' and status.get('status')=='after-three-routes-complete-human-pixel-review-pending'
assert phase!='native-three-routes-complete' or ok
if ok:
 assert status=={'status':'after-three-routes-complete-human-pixel-review-pending','phase':'project-quickreplies','completed':list(routes),'rerun':False,'candidate':True}
 assert files['build/build-exit.txt']==b'0\n' and files['build/stage-initial.sha256']==files['build/stage.sha256']
 for r in routes:
  meta=json.loads(files['native/'+r+'/result.json'])
  assert meta['manifest']==files['build/product-manifest.sha256'].decode().strip() and meta['argv']==['TelegramTests.BusinessShortcutFixtureQA/testNativeBusinessRoutes','saved',r,'day',1200]
  assert tuple(p['stage'] for p in meta['phases'])==phases
  for p,o in zip(phases,meta['phases']):
   b=files['native/'+r+'/'+p+'.png'];assert hashlib.sha256(b).hexdigest()==o['sha256']
   assert b[:8]==b'\x89PNG\r\n\x1a\n' and b[12:16]==b'IHDR' and struct.unpack_from('>II',b,16)==(1200,800)
else:files={k:v for k,v in files.items() if not any(k.startswith('native/'+r+'/') for r in routes)}
assert sum(map(len,files.values()))<=32_000_000
inventory=[]
for rel,b in sorted(files.items()):
 p=out/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b);inventory.append([rel,len(b),hashlib.sha256(b).hexdigest()])
(out/'inventory.json').write_text(json.dumps({'scope':'three candidate routes, paired human pixel review pending on success; no broad-suite/RPC/cost proof','result':'native-after-three-complete' if ok else 'HOLD-incomplete','files':inventory},indent=2)+'\n')
