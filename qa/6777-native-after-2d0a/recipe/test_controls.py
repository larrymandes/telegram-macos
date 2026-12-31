"""Static/synthetic route oracle checks. Never launches the app or modifies product files."""
import copy,sys,uuid
from pathlib import Path
p=Path(__file__).resolve().parents[1]/'payload';sys.path.insert(0,str(p)); import route_oracle as o
def markers(kind):
 perk,parent,control,sid,n,base=o.ROUTES[kind];res=[]
 for i,phase in enumerate(o.PHASES):
  m=dict(phase=phase,route=kind,pid=8,width=1200,theme='day',selectedId=sid,count=n,screen=('premium.boarding',parent,'chat.screen',parent)[i],target=(perk,control,'glass.back',control)[i],page=('hub','parent','editor','parent')[i],window='wm',nonce=str(uuid.uuid4()),path='root.1',windowPoint=[4,5],editorIds=[],editorTexts=[])
  if i==0:m.update(source='business_standalone',period=1)
  if i==2:m.update(editorIds=[sid*100+j for j in range(1,n+1)],editorTexts=[base+' #'+str(j) for j in range(1,n+1)])
  if i in (1,3):m.update(rowTexts=[('/qa_quote ' if kind=='quickreplies' else '')+base+' #1','+%s MORE'%(n-1) if kind=='quickreplies' else str(n)])
  if i==3:m.update(sameParentAndState=True,unchangedSettingsAndList=True)
  res.append(m)
 return res
def validate(rows,kind):
 earlier=[]
 for i,row in enumerate(rows):o.marker(earlier,row,o.PHASES[i],kind,8,1200,'day');earlier.append(row)
 assert len(earlier)==4
n=0
for k in o.ROUTES:
 rows=markers(k);validate(rows,k)
 mutations=[(0,'source','business'),(0,'period',2),(1,'target','enabled'),(2,'editorIds',[999]),(2,'editorTexts',['wrong']),(2,'target','send'),(3,'page','newparent'),(3,'unchangedSettingsAndList',False),(3,'window','new'),(1,'windowPoint',[2000,0]),(2,'route','wrong'),(1,'rowTexts',[]),(2,'nonce',rows[1]['nonce'])]
 for i,field,bad in mutations:
  d=copy.deepcopy(rows);d[i][field]=bad
  try: validate(d,k)
  except (ValueError,AssertionError):n+=1
  else:raise AssertionError((k,i,field))
assert n==39
print('synthetic oracle: three exact route traces accepted; 39 corrupted traces rejected; zero native runs')

# Static shell ABI: never invoke the steward/unshare. Confirm the exact ordered positional
# bindings from reviewed wrapper to inside.py and its parser.
import ast,tempfile,os,shlex,json,hashlib
recipe=Path(__file__).resolve().parent
tree=ast.parse((recipe/'steward.py').read_text())
scripts=[n.value.value for n in ast.walk(tree) if isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Name) and n.targets[0].id=='script' and isinstance(n.value,ast.Constant)]
assert len(scripts)==1
raw=next(l for l in scripts[0].splitlines() if 'inside.py' in l)
args=shlex.split(raw);idx=args.index('$9/inside.py')
assert args[idx+1:]==['$6','$7/product-manifest.json','${10}','$8','$3','$5']
calls=[n for n in ast.walk(tree) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='run' and n.args and isinstance(n.args[0],ast.List)]
isolated=[c.args[0].elts for c in calls if any(isinstance(i,ast.Constant) and i.value=='isolate' for i in c.args[0].elts)]
assert len(isolated)==1
i=next(i for i,e in enumerate(isolated[0]) if isinstance(e,ast.Constant) and e.value=='isolate')
assert [e.id if isinstance(e,ast.Name) else None for e in isolated[0][i+4:]]==['cpu','kind','app','ev','q','recipe','sw']
inside=(recipe/'inside.py').read_text();assert "a.add_argument('kind',choices=sorted(ROUTES))" in inside
assert "for kind in ('away','greetings','quickreplies')" in (recipe/'steward.py').read_text()
assert "unsafeNativeSandbox" in (p/'BusinessShortcutFixtureQA.swift').read_text()
print('static wrapper ABI: all 6 positional inside args and fixed 3 route kinds verified')
# Independent manifest algorithms should agree on a synthetic regular-file tree and both
# reject exactly scoped invalid products. Dummy contents are never executed; not an app proof.
sys.path.insert(0,str(recipe));import integrity as q;import independent as v
with tempfile.TemporaryDirectory(prefix='STATIC-6777-manifest-') as name:
 r=Path(name).resolve(strict=True);prod=r/q.PRODUCTS;prod.mkdir(parents=True)
 for n in q.REQUIRED:
  f=prod/n;f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(('static dummy: '+n).encode())
 (prod/q.RUNNER).chmod(0o700)
 for n,d in q.OFFICIAL_DIRS.items():
  target=r/d;target.mkdir(parents=True,exist_ok=True);(target/'dummy').write_bytes(b'static dummy resource');(prod/n).symlink_to(target,target_is_directory=True)
 for n in q.LIBS:
  f=r/n;f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(b'static dummy native module')
 ov=r/q.OVERLAY;ov.parent.mkdir(parents=True);ov.write_bytes((p/'BusinessShortcutFixtureQA.swift').read_bytes())
 dg=q.blob(ov);m=q.spec(r,'after',overlay_digest=dg);assert m==v.independent(r)
 def rejected(f):
  try:f()
  except (ValueError,KeyError):return
  raise AssertionError('unsafe synthetic manifest accepted')
 rejected(lambda:q.spec(r,'before',overlay_digest=dg))
 (prod/'unexpected').symlink_to(r/q.OFFICIAL_DIRS['OfficialSkins'],target_is_directory=True)
 rejected(lambda:q.spec(r,'after',overlay_digest=dg));rejected(lambda:v.independent(r));(prod/'unexpected').unlink()
 ov.write_bytes(b'wrong overlay')
 rejected(lambda:q.spec(r,'after',overlay_digest=dg));rejected(lambda:v.independent(r))
print('static dummy manifest: primary and independent exact equality; five scope/mutation rejects, no executable test')

# V2 category projection admission: validate actual seal in isolated Python, never invoke
# compile_target or steward and never synthesize any native completion. Raw sentinel bytes
# are deliberately placed next to the bounded receipt and must never be copied.
import subprocess
pins=json.loads((recipe/'pins.json').read_text())
identity=dict(base=pins['before'],baseTree=pins['beforeTree'],tree=pins['afterTree'],sourceCommit=pins['after'],stockReceipt=pins['stockReceipt'],loom=pins['loom'],publicIOS=pins['iosPublicMirror'],
              publicIOSTree=pins['iosPublicTree'],privateIOSAccess=False,side='after',
              GITHUB_RUN_ATTEMPT='1',GITHUB_REPOSITORY='larrymandes/telegram-macos')
def seal_case(diag,exit_code=b'1\n',phase=b'native-compile\n',build_phase=b'exact-test-link-and-resource-stage\n',
              native=None,valid=True,mode='file'):
 with tempfile.TemporaryDirectory(prefix='STATIC-6777-hold-') as name:
  base=Path(name);src=base/'evidence';out=base/'artifact';src.mkdir();out.mkdir();(src/'build').mkdir()
  (src/'phase.txt').write_bytes(phase);(src/'run-identity.json').write_text(json.dumps(identity)+'\n')
  if build_phase is not None:(src/'build/build-phase.txt').write_bytes(build_phase)
  if exit_code is not None:(src/'build/build-exit.txt').write_bytes(exit_code)
  raw=b'DUMMY PRIVATE STDOUT /nonexistent/private.swift:1:2: error: secret-symbol\n'
  (src/'build/raw-target.log').write_bytes(raw)
  if mode=='symlink':(src/'build/target-failure.txt').symlink_to(src/'build/raw-target.log')
  elif mode=='hardlink':(src/'build/target-failure.txt').hardlink_to(src/'build/raw-target.log')
  elif diag is not None:(src/'build/target-failure.txt').write_bytes(diag)
  if native is not None:(src/'native').mkdir();(src/'native/status.json').write_text(json.dumps(native))
  process=subprocess.run([sys.executable,'-I','-B',str(recipe/'seal.py'),str(src),str(out)],capture_output=True,check=False)
  if valid:
   assert process.returncode==0,(diag,exit_code,phase,process.stderr)
   inventory=json.loads((out/'inventory.json').read_text()); assert inventory['result']=='HOLD-incomplete'
   exported=list(p for p in out.rglob('*') if p.is_file()); assert not any(b'DUMMY PRIVATE' in p.read_bytes() for p in exported)
   if diag is not None:
    assert (out/'build/target-failure.txt').read_bytes()==diag
    assert ['build/target-failure.txt',len(diag),hashlib.sha256(diag).hexdigest()] in inventory['files']
   else:assert not (out/'build/target-failure.txt').exists()
  else:
   assert process.returncode!=0 and not list(out.iterdir()),(diag,exit_code,phase,process.stdout,process.stderr)
stages=b'source-guard platform-guard environment-guard official-import stock-products native-dependencies build-variables swift-build-tests products-path helpers resources product-check unknown'.split()
specific=b'swift-name swift-type swift-conformance swift-import linker-unresolved storage-full other-swift-error mixed-observations'.split()
good=bad=0
for stage in stages:
 for rc in (b'1\n',b'255\n'):
  seal_case(stage+b':nonzero-exit\n',rc);good+=1
 for rc in (b'124\n',b'137\n',b'143\n'):
  seal_case(stage+b':limit-or-signal-status\n',rc);good+=1
for cls in specific:
 seal_case(b'swift-build-tests:'+cls+b'\n');good+=1
 seal_case(b'swift-build-tests:'+cls+b'\n',b'124\n',valid=False);bad+=1
 seal_case(b'helpers:'+cls+b'\n',valid=False);bad+=1
for d,rc in [(b'swift-build-tests:limit-or-signal-status\n',b'2\n'),
             (b'unknown:nonzero-exit\n',b'124\n'),(b'unknown:nonzero-exit\n',b'137\n'),
             (b'unknown:nonzero-exit\n',b'143\n'),(b'unknown:nonzero-exit\n',None),
             (b'unknown:nonzero-exit\n',b'0\n'),(b'unknown:nonzero-exit\n',b'00\n'),
             (b'unknown:nonzero-exit\n',b'256\n'),(b'unknown:nonzero-exit\n',b'1'),
             (b'unknown:nonzero-exit\r\n',b'1\n'),(b'unknown:arbitrary stdout\n',b'1\n'),
             (b'unknown:nonzero-exit\n/path/secret.swift\n',b'1\n'),
             (b'unknown:nonzero-exit',b'1\n'),(b'x'*81,b'1\n'),(b'',b'1\n')]:
 seal_case(d,rc,valid=False);bad+=1
for extra in ({'phase':b'native-admission\n'},{'phase':b' native-compile\n'},{'build_phase':b'official-full-app\n'},
              {'build_phase':None},{'native':{'status':'after-three-routes-complete-human-pixel-review-pending'}},
              {'mode':'symlink'},{'mode':'hardlink'}):
 seal_case(b'unknown:nonzero-exit\n',valid=False,**extra);bad+=1
seal_case(None,b'1\n');good+=1
assert (good,bad)==(74,38),(good,bad)
print('static HOLD seal: 74 genuine-format projections/absent-diagnostic accepted, 38 invalid/mismatched receipts rejected; no raw stdout or runtime')
