"""Synthetic scanner controls only; no native binary, namespace, full app or actual PNG."""
import argparse,os,tempfile,sys,json,shutil
from pathlib import Path
import independent as v
def controls(q):
 sys.path.insert(0,str(q));import integrity
 with tempfile.TemporaryDirectory() as raw:
  r=Path(raw)/'app';prod=r/v.PRODUCT; overlay=r/v.OV
  for x in [prod/n for n in v.CRITICAL]+[r/n for n in v.LIBS]+[overlay]:
   x.parent.mkdir(exist_ok=True,parents=True);x.write_bytes(b'fake-for-contract')
  shutil.copyfile(q/'BusinessShortcutFixtureQA.swift',overlay);(prod/'TelegramTests-test-runner').chmod(0o700)
  for n,s in v.DIRS.items():
   t=r/s;t.mkdir(parents=True);(t/'file').write_bytes(b'resource');(prod/n).symlink_to(t,True)
  claim=Path(raw)/'claim.json'
  def aim():claim.write_bytes(v.canonical_bytes(integrity.spec(r,'after',overlay_digest=v.OV_HASH)))
  aim();assert v.equal(r,claim)==v.digest(claim.read_bytes())
  passed=1
  def fails(call):
   nonlocal passed
   try:call()
   except (ValueError,OSError):passed+=1
   else:raise AssertionError('unsafe condition accepted')
  for f in [prod/'Info.plist',prod/'TelegramTests.so',r/v.LIBS[0]]:
   old=f.read_bytes();f.write_bytes(b'changed');fails(lambda:v.equal(r,claim));f.write_bytes(old)
  f=prod/'extra';f.write_bytes(b'new');fails(lambda:v.equal(r,claim));f.unlink()
  f=prod/'helper.bundle';f.symlink_to(prod/'BusinessUI_BusinessUI.bundle',True);fails(lambda:v.independent(r));f.unlink()
  f=prod/'fifo';os.mkfifo(f);fails(lambda:v.independent(r));f.unlink()
  f=prod/'link';f.symlink_to(claim);fails(lambda:v.independent(r));f.unlink()
  f=r/v.DIRS['OfficialSkins']/'forbidden';f.symlink_to(overlay);fails(lambda:v.independent(r));f.unlink()
  f=prod/'matrix';org=os.readlink(f);f.unlink();f.symlink_to(r/v.DIRS['OfficialSkins']);fails(lambda:v.independent(r));f.unlink();f.symlink_to(org)
  j=json.loads(claim.read_bytes());j['side']='before';claim.write_bytes(v.canonical_bytes(j));fails(lambda:v.equal(r,claim))
  j['side']='after';j['appTree']='0476cb25edf1f42f257e0a9719a93ef4e3966a1f';claim.write_bytes(v.canonical_bytes(j));fails(lambda:v.equal(r,claim))
  j['appTree']=v.TREE;j['monitoredRoots'].append(str(r.parent));claim.write_bytes(v.canonical_bytes(j));fails(lambda:v.equal(r,claim))
  j['monitoredRoots']=[str(r)];j['native']['/tmp/fake.so']={};claim.write_bytes(v.canonical_bytes(j));fails(lambda:v.equal(r,claim))
  aim();assert v.equal(r,claim)==v.digest(claim.read_bytes());return passed+1
if __name__=='__main__':
 a=argparse.ArgumentParser();a.add_argument('fixture',type=Path);print('synthetic scanner controls passed:',controls(a.parse_args().fixture.resolve()))
