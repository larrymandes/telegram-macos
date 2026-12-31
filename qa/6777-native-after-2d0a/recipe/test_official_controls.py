"""Offline-only. Arg: exact R3 recipe directory containing the applied R4 patch.
No network, compilers, GitHub workflow, application, fixture or real account.
A synthetic fake taskset below intercepts the complete build command.
"""
import json, os, shutil, subprocess as sub, sys, tempfile
from pathlib import Path
recipe=Path(sys.argv[1]).resolve(strict=True)
pins=json.loads((recipe/'pins.json').read_text())
raw=b'FAKE_PRIVATE_TOKEN_DO_NOT_EXPORT'
counts={}
def count(k):counts[k]=counts.get(k,0)+1
with tempfile.TemporaryDirectory() as td:
 d=Path(td); root=d/'app'; prog=root/'packages/TelegramHost/build.py';src=root/'packages/BusinessUI/Sources/BusinessUI/BusinessPage.swift';proj=recipe/'project_official.py';log=d/'log'
 def trace(*,product='Telegram',config='debug',last='returned non-zero exit status 1.',frame=1323):
  args=['swift','build','--product',product,'--scratch-path',str(root/'packages/TelegramHost/.build'),'--manifest-cache','none','--configuration',config,'--jobs','2','-Xswiftc','-DDEBUG','-Xswiftc','-use-ld=lld','-Xlinker','-z','-Xlinker','nostart-stop-gc','-Xlinker','-lfreetype','-Xlinker','-lfontconfig']
  return (f'Traceback (most recent call last):\n  File "{prog}", line {frame}, in build_client\n  File "{prog}", line 108, in build_app\n  File "{prog}", line 65, in run\nsubprocess.CalledProcessError: Command \'{args}\' {last}\n').encode()
 banner=b'Building for debugging...\n'
 def full(lines,**kw): return banner+lines+trace(**kw)
 def error(msg, path=src, n=73, severity=b'error'):
  return os.fsencode(path)+b':'+str(n).encode()+b':22: '+severity+b': '+msg+b'\n'
 marker=b"cannot find '"+raw+b"' in scope"
 def project(data,expected,rc='1',mode='normal',valid=True):
  out=d/'receipt'
  if log.exists() or log.is_symlink():log.unlink()
  if out.exists():out.unlink()
  private=d/'private';private.write_bytes(data)
  if mode=='hardlink':log.hardlink_to(private)
  elif mode=='symlink':log.symlink_to(private)
  elif mode=='fifo':os.mkfifo(log)
  elif mode!='missing':log.write_bytes(data)
  if mode=='existing':out.write_bytes(b'UNCHANGED')
  proc=sub.run([sys.executable,'-I','-B',proj,log,root,rc,out],capture_output=True,timeout=3)
  assert not proc.stdout and raw not in proc.stderr
  if valid:
   assert proc.returncode==0 and out.read_bytes()==expected+b'\n',(expected,out.read_bytes())
  else:assert proc.returncode and (not out.exists() or out.read_bytes()==b'UNCHANGED')
  count('project')
 unk=b'driver:unknown:none';sunk=b'swift-telegram:unknown:none'
 for word,kind in [(marker,b'swift-name'),(b"type 'X' has no member 'Y'",b'swift-name'),(b"cannot convert value of type 'X' to expected argument type 'Y'",b'swift-type'),(b"type 'X' does not conform to protocol 'Y'",b'swift-conformance'),(b"no such module 'X'",b'swift-import'),(b'recognized location but novel diagnostic',b'other-swift-error')]:
  project(full(error(word)), b'swift-telegram:'+kind+b':bp-73')
 for n in (46,47,*range(69,79)):
  project(full(error(marker,n=n)),b'swift-telegram:swift-name:bp-'+str(n).encode())
 for path,n in [(src,68),(src,79),(root/'alt'/src.name,73),(d/'foreign/app/packages/BusinessUI/Sources/BusinessUI/BusinessPage.swift',73)]:
  project(full(error(marker,path=path,n=n)),b'swift-telegram:swift-name:none')
 for code in (1,2,125,126,127,128,193,255): project(b'other\n',unk,str(code))
 for code in (129,130,134,137,139,143,192): project(full(error(marker)),b'driver:signal-range-status:none',str(code))
 project(full(error(marker)),b'driver:timeout-status:none','124')
 project(full(error(marker),last='died with <Signals.SIGKILL: 9>.'),b'swift-telegram:child-signal-observed:none')
 otb=b'Traceback (most recent call last):\n  File "'+os.fsencode(prog)+b'", line 1361, in main\n'
 for errno,msg,kind in [(12,b'Cannot allocate memory',b'memory-resource'),(28,b'No space left on device',b'storage-full')]:
  project(otb+b'OSError: [Errno '+str(errno).encode()+b'] '+msg+b": '"+raw+b"'\n",b'driver:'+kind+b':none')
 project(otb+b'MemoryError\n',b'driver:memory-resource:none')
 for data in (b'Traceback (most recent call last):\nMemoryError\n',b'OSError: [Errno 28] No space left on device\n', b'warning: No space left on device\n',full(error(marker),product='Other'),full(error(marker),config='release'),full(error(marker),frame=1324),full(error(marker))+b'other final failure\n',full(error(marker))[:-1],trace().splitlines()[-1]+b'\n'):
  project(data,unk)
 for msg in (error(marker,severity=b'warning'),error(marker,severity=b'note'),error(error(marker).rstrip(),severity=b'warning'),b'   | '+error(marker),b'\x1b[31m'+error(marker),b'error: '+raw+b'\n', b'warning: ld.lld: error: undefined symbol: '+raw+b'\n',error(marker,path='relative.swift'),b'A'*5000+error(marker)):
  project(full(msg),sunk)
 project(error(marker)+trace(),sunk)
 project(full(error(marker)+b'Building for production...\n'),sunk)
 project(full(error(marker)+banner),sunk)
 project(full(error(marker)+b'X'*530000+b'\n'),sunk)
 project(full(error(marker)+error(b"no such module 'X'")),b'swift-telegram:mixed:none')
 project(full(error(marker)+error(marker,n=74)),b'swift-telegram:swift-name:none')
 project(full(b'ld.lld: error: undefined symbol: '+raw+b'\n'),b'swift-telegram:linker:none')
 project(full(b'LLVM ERROR: IO failure on output stream: No space left on device\n'),b'swift-telegram:storage-full:none')
 stamp=b"The app didn't build, and nothing says what "+os.fsencode(root)+b"/core-xprojects/calls/build/x64 was built from, so it may be older than its sources. Remove it and run build.py again\n"
 project(banner+error(marker)+stamp,b'swift-telegram:swift-name:bp-73')
 project(banner+error(marker)+stamp.replace(b'/x64',b'/other'),unk)
 for mode in ('symlink','hardlink','missing','fifo'):project(full(error(marker)),unk,mode=mode)
 for rc in ('0','01','256','-1','1\n','127.0'):project(full(error(marker)),None,rc=rc,valid=False)
 project(full(error(marker)),None,mode='existing',valid=False)

 identity=dict(base=pins['before'],baseTree=pins['beforeTree'],tree=pins['afterTree'],sourceCommit=pins['after'],stockReceipt=pins['stockReceipt'],loom=pins['loom'],publicIOS=pins['iosPublicMirror'],publicIOSTree=pins['iosPublicTree'],privateIOSAccess=False,side='after',GITHUB_RUN_ATTEMPT='1',GITHUB_REPOSITORY='larrymandes/telegram-macos')
 def seal(diag, *, bphase=b'official-driver-command\n',phase=b'native-compile\n',rc=b'1\n',extra=None,valid=True,mode=None):
  with tempfile.TemporaryDirectory(dir=d) as td2:
   tmp=Path(td2); s=tmp/'in'; o=tmp/'out';s.mkdir();o.mkdir();b=s/'build';b.mkdir()
   (s/'run-identity.json').write_text(json.dumps(identity));(s/'phase.txt').write_bytes(phase);(b/'build-phase.txt').write_bytes(bphase)
   if rc is not None:(b/'build-exit.txt').write_bytes(rc)
   f=b/'official-failure.txt';private=b/'private.log';private.write_bytes(diag or raw);(b/'full-build.log').write_bytes(raw)
   if mode=='symlink':f.symlink_to(private)
   elif mode=='hardlink':f.hardlink_to(private)
   elif diag is not None:f.write_bytes(diag)
   if extra:
    ef=s/extra[0];ef.parent.mkdir(exist_ok=True,parents=True);ef.write_bytes(extra[1])
   r=sub.run([sys.executable,'-I','-B',recipe/'seal.py',s,o],capture_output=True,timeout=3)
   if valid:
    assert r.returncode==0,(diag,bphase,rc,r.stderr)
    assert json.loads((o/'inventory.json').read_bytes())['result']=='HOLD-incomplete'
    for fl in o.rglob('*'):
     if fl.is_file():assert raw not in fl.read_bytes() and 'private' not in fl.name and '.log' not in fl.name
   else:assert r.returncode and not list(o.iterdir()),(diag,bphase,rc)
   count('seal')
 for st in (b'official-driver-command\n',b'official-product-path\n',b'official-product-elf\n'):
  seal(None,bphase=st);seal(None,bphase=st,rc=None)
  seal(None,bphase=st,rc=b'0\n',valid=False)
 for c in b'unknown storage-full memory-resource'.split():seal(b'driver:'+c+b':none\n')
 for c in b'unknown swift-name swift-type swift-conformance swift-import linker storage-full other-swift-error mixed child-signal-observed'.split():seal(b'swift-telegram:'+c+b':none\n')
 for c in b'swift-name swift-type swift-conformance swift-import other-swift-error'.split():
  for n in (46,47,*range(69,79)):seal(b'swift-telegram:'+c+b':bp-'+str(n).encode()+b'\n')
 receipt=b'swift-telegram:swift-name:bp-73\n'
 for rc in (b'124\n',b'129\n',b'137\n',b'143\n',b'192\n'):
  code=b'driver:timeout-status:none\n' if rc==b'124\n' else b'driver:signal-range-status:none\n'
  seal(code,rc=rc);seal(code,rc=b'1\n',valid=False);seal(receipt,rc=rc,valid=False)
 for rc in (None,b'0\n',b'01\n',b'-1\n',b'256\n',b'1\r\n',b'1'):seal(receipt,rc=rc,valid=False)
 for diag in (b'driver:unknown:bp-73\n',b'swift-telegram:linker:bp-73\n',b'swift-telegram:mixed:bp-73\n',b'swift-telegram:swift-name:bp-72\r\n',b'swift-telegram:swift-name:bp-68\n',b'swift-telegram:swift-name:bp-073\n',b'X'*81,receipt+raw,b'',raw):seal(diag,valid=False)
 for st in (b'official-product-path\n',b'official-product-elf\n',b'exact-test-link-and-resource-stage\n',b'official-full-app\n'):seal(receipt,bphase=st,valid=False)
 for extra in [('native/status.json',b'{}'),('build/target-failure.txt',b'unknown:nonzero-exit\n'),('build/product-manifest.sha256',b'0'*64+b'\n'),('native/away/hub.png',b'x')]:seal(receipt,extra=extra,valid=False)
 for mode in ('symlink','hardlink'):seal(receipt,mode=mode,valid=False)
 seal(receipt,phase=b'native-admission\n',valid=False)

 # Exercise the real wrapper subsection with only a local fake launcher and fake
 # file inspector. The output path check still uses realpath; no real target runs.
 text=(recipe/'build_only.sh').read_text()
 chunk=text[text.index('phase official-driver-command\n'):text.index('phase exact-test-link-and-resource-stage\n')]
 cmd='taskset -c "$cpu" timeout -k 20s 195m python3 -B packages/TelegramHost/build.py --engine "$engine" --configuration debug --jobs 2'
 assert chunk.count(cmd)==1
 sh=d/'wrapper.sh'
 sh.write_text("""set -euo pipefail
umask 077
phase(){ printf '%s\\n' "$1" >"$evidence/build-phase.txt"; }
trap 'rc=$?; printf "%s\\n" "$rc" >"$evidence/build-exit.txt"' EXIT
taskset(){ cat "$MOCKLOG"; return "$MOCKRC"; }
file(){ printf '%s\\n' "$MOCKFILE"; }
"""+chunk)
 def shell(rc,content,elf,expectrc,phase,projdir=recipe, expectdiag=None):
  with tempfile.TemporaryDirectory(dir=d) as tmp:
   td=Path(tmp);ev=td/'ev';ev.mkdir();mock=td/'mock';mock.write_bytes(content)
   env=dict(os.environ,RUNNER_TEMP=tmp,app=str(root),engine='stub-engine',cpu='0,1',here=str(projdir),evidence=str(ev),MOCKLOG=str(mock),MOCKRC=str(rc),MOCKFILE=elf)
   r=sub.run(['bash',sh],env=env,capture_output=True,timeout=3)
   assert r.returncode==expectrc and not r.stdout and not r.stderr,(r.returncode,r.stdout,r.stderr)
   assert (ev/'build-phase.txt').read_text()==phase+'\n' and (ev/'build-exit.txt').read_text()==str(expectrc)+'\n'
   of=ev/'official-failure.txt'
   if expectdiag is None:assert not of.exists()
   else:assert of.read_bytes()==expectdiag
   count('shell')
 product=root/'packages/TelegramHost/.build/out/Products/Debug-linux-x86_64/Telegram';product.parent.mkdir(parents=True);product.write_text('mock')
 shell(37,full(error(marker)),'irrelevant',37,'official-driver-command',expectdiag=receipt)
 shell(37,full(error(marker)),'irrelevant',37,'official-driver-command',projdir=d/'absent')
 shell(124,full(error(marker)),'irrelevant',124,'official-driver-command',expectdiag=b'driver:timeout-status:none\n')
 shell(0,raw+b'\n','irrelevant',1,'official-product-path')
 shell(0,os.fsencode(product)+b'\n','wrong',1,'official-product-elf')
 shell(0,os.fsencode(product)+b'\n','ELF 64-bit executable, x86-64',0,'official-product-elf')
print('Synthetic checks only; exact approved R3 + inert patch:',counts)
