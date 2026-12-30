#!/usr/bin/env python3
"""Independent proposed candidate V3 verifier. Does not import freeze, integrity or their manifest algorithm.
Performs full observed-set comparison, not a predeclared golden allowlist of every regular compiler output.
"""
import hashlib,json,os,re,stat,subprocess
from pathlib import Path
BASE='39e8c49558264bf9779d5534aa60ca5a8b435004'
SOURCE='2d0a73f069da95fbaf7d11f4215598abdd1cb98c'
TREE='b5f09376f8b38fb2fd911929fe3cf538743397be'
LOOM='d2ee9e8677ba2ddcd521f0f41e1d11f31cbc86e9'
PATCH='f500a19258090b5d5c27bd6143587975e6063bb894d374016113ee0f49f76b25'
OV='packages/TelegramHost/Tests/TelegramTests/BusinessShortcutFixtureQA.swift'
OV_HASH='a64bb7c77bc602441489c4163a37047c43bdf4601138404fa9843bf81ec2d2c5'
DIRS={'OfficialSkins':'skins/OfficialSkins','matrix':'Resources/premium/matrix'}
LIBS=('packages/Loom/Devkit/gpui/target/release/libloom_gpui.so','core-xprojects/calls/build/x64/lib/libcall_engine.so')
PRODUCT='packages/TelegramHost/.build/out/Products/Debug-linux-x86_64'
SELECTOR='TelegramTests.BusinessShortcutFixtureQA/testNativeBusinessRoutes'
CRITICAL=('Telegram','TelegramTests-test-runner','TelegramTests.so','Info.plist','BusinessUI_BusinessUI.bundle/Loom/business.message.loomb','BusinessUI_BusinessUI.bundle/Loom/business.quickreplies.loomb','PremiumUI_PremiumUI.bundle/Loom/premium.boarding.loomb','ChatUI_ChatUI.bundle/Loom/chat.screen.loomb')
def need(yes,label):
 if not yes:raise ValueError(label)
def canonical_bytes(m):return (json.dumps(m,indent=2,sort_keys=True)+'\n').encode()
def digest(b):return hashlib.sha256(b).hexdigest()
def measure(p,root,links=True):
 # Never open a target outside checkout, a directory link in any ancestry, or unapproved role link.
 l=p.lstat(); final=p.resolve(strict=True)
 need(p.parent.resolve(strict=True)==p.parent and final.is_relative_to(root),'escaped ancestry')
 islink=stat.S_ISLNK(l.st_mode);need(not islink or links,'unexpected role or nested symlink')
 before=final.lstat();need(stat.S_ISREG(before.st_mode),'not a regular input')
 with os.fdopen(os.open(final,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),'rb',buffering=0) as f:
  a=os.fstat(f.fileno()); need(stat.S_ISREG(a.st_mode) and (a.st_dev,a.st_ino)==(before.st_dev,before.st_ino),'not same regular file')
  h=hashlib.sha256()
  while block:=f.read(262144):h.update(block)
  b=os.fstat(f.fileno())
  need((a.st_dev,a.st_ino,a.st_size,a.st_mtime_ns)==(b.st_dev,b.st_ino,b.st_size,b.st_mtime_ns),'changing product')
 r={'bytes':a.st_size,'mode':stat.S_IMODE(a.st_mode),'sha256':h.hexdigest()}
 if islink:r.update(link=os.readlink(p),resolvesTo=str(final))
 return r
def independent(root):
 need(root.is_absolute() and root.resolve(strict=True)==root,'uncanonical checkout')
 prod=root/PRODUCT;need(prod.resolve(strict=True)==prod,'uncanonical Products')
 leaves={};pending=[('',prod,False)]
 while pending:
  prefix,d,nested=pending.pop()
  for name in sorted(os.listdir(d)):
   p=d/name; rel=prefix+name; st=p.lstat()
   need(not re.search(r'[\x00-\x1f\x7f]',name) and len(name)<=255,'unsafe path')
   if rel in DIRS:
    target=root/DIRS[rel]
    need(target.is_dir() and target.resolve(strict=True)==target and p.is_symlink() and p.resolve()==target and os.readlink(p) in (str(target),os.path.relpath(target,p.parent)),'official dir link mismatch')
    leaves[rel]={'directory':True,'link':os.readlink(p),'resolvesTo':str(target)};pending.append((rel+'/',target,True))
   elif stat.S_ISDIR(st.st_mode):
    leaves[rel]={'directory':True};pending.append((rel+'/',p,nested))
   else:
    # All unrecognized directory symlinks are rejected, including helper bundles.
    need(not p.is_dir(),'unreviewed directory edge '+rel)
    leaves[rel]=measure(p,root,not nested and rel not in CRITICAL)
   need(len(leaves)<=150000,'overlarge file set')
 need(set(DIRS)<=leaves.keys() and all(leaves.get(n,{}).get('bytes',0)>0 for n in CRITICAL),'missing required products')
 need(os.access(prod/'TelegramTests-test-runner',os.X_OK),'runner not executable')
 need(not (prod/'Telegram').samefile(prod/'TelegramTests-test-runner') and not (prod/'TelegramTests.so').samefile(prod/'TelegramTests-test-runner'),'confused runner identities')
 external={str(root/n):measure(root/n,root,False) for n in LIBS}
 overlay=measure(root/OV,root,False);need(overlay['sha256']==OV_HASH,'overlay mismatch')
 return dict(schema='business-native-routes-39e8-v1',root=str(root),side='after',base=BASE,sourceCommit=SOURCE,appTree=TREE,loom=LOOM,candidatePatch=PATCH,products=str(prod),staged=leaves,monitoredRoots=[str(root)],native=external,overlay=overlay,selector=SELECTOR,title='Business Fixture QA')
def equal(root,claim):
 want=canonical_bytes(independent(root))
 need(claim.is_file() and not claim.is_symlink() and claim.stat().st_size==len(want) and claim.read_bytes()==want,'independent complete manifest disagreement')
 return digest(want)
