#!/usr/bin/env python3
"""One case only. Not a generic command or externally provided executable/selector."""
import argparse,hashlib,json,os,re,subprocess,sys
from pathlib import Path
import preflight,independent as v
def main():
 a=argparse.ArgumentParser();a.add_argument('app',type=Path);a.add_argument('claim',type=Path);a.add_argument('swiftroot',type=Path);a.add_argument('payload',type=Path);a.add_argument('scratch',type=Path);args=a.parse_args()
 app,claim,sw,payload,raw=[p.resolve(strict=True) for p in (args.app,args.claim,args.swiftroot,args.payload,args.scratch)]
 v.need(raw==Path(os.environ['TMPDIR']).parent and os.geteuid()!=0 and os.statvfs(payload).f_flag&os.ST_RDONLY,'wrong isolated inputs')
 check=preflight.go(app,claim,sw)
 for key,dig in {'BusinessShortcutFixtureQA.swift':v.OV_HASH,'driver.py':'33b773a648ca92a80a8cf04dc0159a69d22134fdee30886fac4669243a383e9b','integrity.py':'f3f1110c557c12690375c7671fe0ffdc6b3632332fe5a931c73977f87e313527','freeze.py':'ca968d526d711c83d59a14979d2a5bd4050ecb1b019889d383aaf46080afbbd2'}.items():
  p=payload/key;v.need(p.resolve(strict=True)==p and v.digest(p.read_bytes())==dig,'fixture digest mismatch')
 # No SIGINT/retries/or separate selector. Outer wrapper imposes PID namespace + two deadlines.
 subprocess.run(['/usr/bin/python3','-B',payload/'driver.py','--manifest',claim,'--sha256',check['manifest'],'--mode','longSelected','--kind','away','--theme','day','--width','1200'],check=True)
 specimens=list((raw/'tmp').glob('tg-biz-native-*'));v.need(len(specimens)==1,'one fresh specimen')
 proof=specimens[0]/'proof'; rows=json.loads((proof/'driver-observations.json').read_bytes());v.need(rows['manifest_sha256']==check['manifest'] and len(rows['phases'])==1,'one phase/manifest')
 o=rows['phases'][0];v.need(o['phase']=='selected' and o['title']=='Business Fixture QA','phase/window')
 for checkpoint in ('mapped_ready','mapped_capture'):
  reached=set(o[checkpoint]);v.need(set(check['core'])<=reached,'missing expected mappings')
  for path in reached:
   p=Path(path);v.need(p.is_relative_to(app),'out-of-scope mapped path')
   with p.open('rb') as f: magic=f.read(4)
   if magic==b'\x7fELF':v.need(path in check['core'],'unapproved checkout executable image')
 v.need(v.equal(app,claim)==check['manifest'],'stage changed')
 # Redacted projection only, no raw profile/log/DB; actual screenshot validated by sealed V3.
 m=json.loads((proof/'selected.ready.json').read_bytes()); fields=('pid','currentPageConfirmed','previewGeometryConfirmed','selectedId','count','previewOffscreen','previewLineLimit','previewTextCharacters','inspectorEstimatedTruncation')
 exact={k:m[k] for k in fields};v.need(all(type(x) in (bool,int,type(None)) for x in exact.values()),'unsupported marker')
 v.need(exact['selectedId']==101 and exact['count']==3 and exact['previewLineLimit']==2,'wrong selected row')
 data=(proof/'selected-native.png').read_bytes();v.need(len(data)<2500000 and v.digest(data)==o['png_sha256'],'window bytes')
 log=(specimens[0]/'test-private.log').read_text(errors='replace');case='BusinessShortcutFixtureQA.testNativeMountedBusinessFixture'
 testcase=[l for l in log.splitlines() if l.startswith('Test Case ')]
 v.need(len(testcase)==2 and testcase[0].startswith(f"Test Case '{case}' started") and testcase[1].startswith(f"Test Case '{case}' passed") and all(len(l)<250 for l in testcase),'raw case')
 totals=[l.strip() for l in log.splitlines() if re.match(r'^\s*Executed \d+ tests?, with ',l)]
 v.need(1<=len(totals)<=4 and all(re.fullmatch(r'Executed 1 test, with 0 failures(?: \(0 unexpected\))? in [0-9. ()a-zA-Z]+',l) for l in totals),'raw summary')
 def rel(ps):return sorted(str(Path(p).relative_to(app)) for p in ps)
 result={'scope':'native in-process populated candidate-only sentinel; not suite, packaged route, performance or RPC proof','argv':[v.SELECTOR,'longSelected','away','day',1200],'manifest':check['manifest'],'rawCases':testcase,'rawSummaries':totals,'loader':check['paths'],'mappedReady':rel(o['mapped_ready']),'mappedCapture':rel(o['mapped_capture']),'wid':o['x11'],'title':o['title'],'phase':'selected','observed':exact,'sha256':v.digest(data),'selectedTextSHA256':o['selected_text_sha256']}
 (raw/'selected.png').write_bytes(data);(raw/'result.json').write_text(json.dumps(result,sort_keys=True,indent=2)+'\n')
if __name__=='__main__':main()
