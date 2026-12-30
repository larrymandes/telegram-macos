#!/usr/bin/env python3
"""Fresh-route steward for an ephemeral public hosted runner, already built, never used for CI in this draft."""
import argparse,hashlib,json,os,pwd,re,stat,subprocess,tempfile
from pathlib import Path
import independent as v
def main():
 a=argparse.ArgumentParser();a.add_argument('app',type=Path);a.add_argument('payload',type=Path);a.add_argument('buildEvidence',type=Path);a.add_argument('out',type=Path);arg=a.parse_args()
 app,q,ev,out=[p.resolve(strict=True) for p in (arg.app,arg.payload,arg.buildEvidence,arg.out)]
 recipe=Path(__file__).resolve().parent
 v.need(os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('RUNNER_OS')=='Linux' and os.environ.get('RUNNER_ARCH')=='X64' and os.environ.get('GITHUB_REPOSITORY')=='larrymandes/telegram-macos' and os.environ.get('GITHUB_RUN_ATTEMPT')=='1' and os.geteuid()!=0,'not approved hosted context')
 v.need(not any(out.iterdir()),'separate empty output')
 for f in ('product-manifest.json','stage.sha256','directory-edges.json'):v.need((ev/f).resolve(strict=True)==ev/f and (ev/f).is_file(),'missing compile gate')
 claim=ev/'product-manifest.json';sw=Path(pwd.getpwuid(os.getuid()).pw_dir)/'swift-6.4.4-RELEASE-ubuntu24.04'
 v.need(sw.resolve(strict=True)==sw and (sw/'usr/bin/swift').is_file(),'unexpected toolchain')
 v.need(all(p.is_absolute() and p.resolve()==p and not any(c.isspace() for c in str(p)) for p in (app,q,ev,sw,recipe,out)),'noncanonical path')
 v.need(not any(out.is_relative_to(x) or x.is_relative_to(out) for x in (app,q,ev,recipe,sw)),'evidence overlaps inputs')
 # Previous reviewed build job trusted only for build PROCEDURE (not arbitrary binary signing).
 # Refuse different/modified output manifest, unsigned future after side or alternate cohort.
 old=(ev/'stage.sha256').read_text().strip();v.need(re.fullmatch(r'[0-9a-f]{64}',old),'stage digest')
 # Run original source gate PRIOR to remount (git write-tree may need its usual lock).
 subprocess.run(['/usr/bin/python3','-B',recipe/'source_gate.py',app,'before','--stage',app/'packages/TelegramHost/.build/engine','--equal',old],check=True)
 checked=json.loads((ev/'directory-edges.json').read_bytes());v.need(checked==v.DIRS,'unexpected physical directory edge')
 # Guard accidental untracked auto-discovery in compiler target directories, not generated object stores.
 allowed=v.OV
 def command(*args):return subprocess.check_output(args).decode().splitlines()
 extra=command('git','-C',app,'ls-files','--others','--exclude-standard','--','packages','tools','rust')
 for f in extra:
  if '/Sources/' in f or '/Tests/' in f or f.endswith(('/Package.swift','.loom','.c','.cc','.swift','.rs')):v.need(f==allowed,'unexpected source-like input')
 v.need(allowed in extra,'sole fixture missing')
 # Netns/PIDns teardown kills remaining descendants, including timeout paths; private mounted view.
 # ROOT phase only trusted constant mounts and ip setup; no product/toolchain Python executed as root.
 script='''set -euo pipefail
mount --make-rprivate /
for p in "$6" "$7" "$8" "$9" "${10}"; do
  mount --bind "$p" "$p"; mount -o remount,bind,ro "$p"
  findmnt --mountpoint "$p" -no OPTIONS | grep -Eq '(^|,)ro(,|$)'
  test "$(findmnt -R --mountpoint "$p" -n -o TARGET | wc -l)" -eq 1
done
ip link set lo up
test "$(ip -o link show | wc -l)" -eq 1
test "$(ip -o link show | awk -F": " 'NR==1 {print $2}')" = lo
test "$(readlink /proc/self/ns/net)" != "$1"
exec runuser -u "$2" -- env -i PATH=/usr/bin:/bin HOME="$3/home" TMPDIR="$3/tmp" XDG_RUNTIME_DIR="$3/xdg" XDG_CONFIG_HOME="$3/home/config" XDG_DATA_HOME="$3/home/data" XDG_CACHE_HOME="$3/home/cache" LANG=C.UTF-8 LC_ALL=C.UTF-8 taskset -c "$4" dbus-run-session -- xvfb-run -a -s "-screen 0 1440x1000x24 -nolisten tcp" /usr/bin/timeout --kill-after=10s 600s /bin/bash "$9/with_wm.sh" "$9/inside.py" "$6" "$7/product-manifest.json" "${10}" "$8" "$3" "$5"'''
 cpu=','.join(str(n) for n in sorted(os.sched_getaffinity(0))[:2]);v.need(len(cpu.split(','))==2,'two CPUs')
 step='initial';status='HOLD';done=[]
 try:
  for kind in ('away','greetings','quickreplies'):
   step='isolate-'+kind
   with tempfile.TemporaryDirectory(prefix='business-private-',dir=os.environ['RUNNER_TEMP']) as raw:
    r=Path(raw).resolve(strict=True)
    for part in ('home','home/config','home/data','home/cache','tmp','xdg'):(r/part).mkdir(mode=0o700)
    with (r/'private.log').open('xb') as log:
     subprocess.run(['/usr/bin/sudo','-n','/usr/bin/timeout','--kill-after=12s','620s','/usr/bin/unshare','--mount','--net','--pid','--mount-proc','--fork','--kill-child=KILL','--','/bin/bash','-c',script,'isolate',os.readlink('/proc/self/ns/net'),pwd.getpwuid(os.getuid()).pw_name,r,cpu,kind,app,ev,q,recipe,sw],check=True,timeout=650,stdout=log,stderr=subprocess.STDOUT)
    step='project-'+kind
    result=json.loads((r/'result.json').read_bytes());v.need(result['manifest']==v.digest(claim.read_bytes()) and result['argv']==[v.SELECTOR,'saved',kind,'day',1200],'bad result')
    phases=('hub','parent','editor','returned')
    v.need(tuple(x['stage'] for x in result['phases'])==phases,'wrong phase sequence')
    route=out/kind;route.mkdir(mode=0o700)
    for n,mx in [(p+'.png',2500000) for p in phases]+[('result.json',250000)]:
     f=r/n;v.need(f.resolve(strict=True)==f and stat.S_ISREG(f.lstat().st_mode) and 1<=f.stat().st_size<=mx,'bounded result')
     data=f.read_bytes()
     if n.endswith('.png'):v.need(v.digest(data)==result['phases'][phases.index(n[:-4])]['sha256'],'image receipt')
     (route/n).write_bytes(data)
    done.append(kind)
  status='stock-three-routes-complete-human-pixel-review-pending'
 finally:
  (out/'status.json').write_text(json.dumps({'status':status,'phase':step,'completed':done,'rerun':False,'candidate':False})+'\n')
if __name__=='__main__':main()
