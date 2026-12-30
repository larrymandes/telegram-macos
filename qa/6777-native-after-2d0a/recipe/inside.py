#!/usr/bin/env python3
"""One route, one fresh native process, no generic selector or executable."""
import argparse,json,os,re,subprocess,sys,stat
from pathlib import Path
import preflight,independent as v
ROUTES={'away','greetings','quickreplies'}
PHASES=('hub','parent','editor','returned')
def main():
 a=argparse.ArgumentParser()
 for k in ('app','claim','swiftroot','payload','scratch'):a.add_argument(k,type=Path)
 a.add_argument('kind',choices=sorted(ROUTES));args=a.parse_args()
 app,claim,sw,payload,raw=[p.resolve(strict=True) for p in (args.app,args.claim,args.swiftroot,args.payload,args.scratch)]
 v.need(raw==Path(os.environ['TMPDIR']).parent and os.geteuid()!=0 and os.statvfs(payload).f_flag&os.ST_RDONLY,'wrong isolated inputs')
 check=preflight.go(app,claim,sw)
 rows=(Path(__file__).with_name('payload.sha256')).read_text().splitlines();expected={}
 for line in rows:
  d,name=line.split('  ',1);v.need(re.fullmatch(r'[0-9a-f]{64}',d) and re.fullmatch(r'[A-Za-z0-9._-]+',name) and name not in expected,'bad payload receipt');expected[name]=d
 v.need(set(expected)=={'BusinessShortcutFixtureQA.swift','driver.py','integrity.py','freeze.py','route_oracle.py'},'wrong payload set')
 for name,dig in expected.items():
  p=payload/name;v.need(p.resolve(strict=True)==p and v.digest(p.read_bytes())==dig,'fixture digest mismatch')
 v.need(expected['BusinessShortcutFixtureQA.swift']==v.OV_HASH,'wrong overlay')
 sys.path.insert(0,str(payload)); import route_oracle as oracle; import integrity as q
 subprocess.run(['/usr/bin/python3','-B',payload/'driver.py','--manifest',claim,'--sha256',check['manifest'],'--mode','saved','--kind',args.kind,'--theme','day','--width','1200'],check=True)
 specimens=list((raw/'tmp').glob('tg-biz-native-*'));v.need(len(specimens)==1,'one fresh specimen')
 specimen=specimens[0];proof=specimen/'proof'
 receipt=json.loads((proof/'driver-observations.json').read_bytes());v.need(receipt['manifest_sha256']==check['manifest'] and receipt['selector']==v.SELECTOR and len(receipt['phases'])==4 and receipt['elapsed_only_not_benchmark'] is True,'wrong phase/manifest/selector')
 tracked=[];out=[]
 for ix,(phase,o) in enumerate(zip(PHASES,receipt['phases'])):
  v.need(o['phase']==phase and o['title']=='Business Fixture QA' and (not out or out[0]['wid']==o['x11']),'phase/window')
  for checkpoint in ('mapped_ready','mapped_capture'):
   reached=set(o[checkpoint]);v.need(set(check['core'])<=reached,'missing expected mappings')
   for path in reached:
    p=Path(path);v.need(p.is_relative_to(app),'out-of-scope mapped path')
    with p.open('rb') as f: magic=f.read(4)
    if magic==b'\x7fELF':v.need(path in check['core'],'unapproved checkout executable image')
  m=json.loads((proof/(phase+'.ready.json')).read_bytes());pid=m['pid'] if ix==0 else tracked[0]['pid']
  fields={'phase','nonce','route','screen','page','window','pid','target','path','windowPoint','selectedId','count','editorIds','editorTexts','width','theme','rowTexts'}
  if phase=='hub':fields|={'source','period'}
  if phase=='returned':fields|={'sameParentAndState','unchangedSettingsAndList'}
  v.need(set(m)==fields,'unexpected marker fields')
  v.need(all(type(m[k]) is str and 0<len(m[k])<=1000 for k in ('page','window','path')),'bound marker ids')
  v.need(all(type(t) is str and len(t)<=500 for t in m['rowTexts']) and len(m['rowTexts'])<=70,'bound synthetic row text')
  oracle.marker(tracked,m,phase,args.kind,pid,1200,'day');tracked.append(m)
  v.need(o['screen']==m['screen'] and o['target']==m['target'] and o['page']==m['page'] and o['window']==m['window'],'marker divergence')
  p=proof/(phase+'-native.png');v.need(p.resolve(strict=True)==p and stat.S_ISREG(p.lstat().st_mode) and 1000<=p.stat().st_size<=2500000,'bounded image');data=p.read_bytes()
  import struct,zlib
  v.need(data.startswith(b'\x89PNG\r\n\x1a\n'),'PNG')
  pos=8;end=False;idat=False
  while pos+12<=len(data):
   n=struct.unpack_from('>I',data,pos)[0];tag=data[pos+4:pos+8];body=data[pos+8:pos+8+n]
   v.need(pos+12+n<=len(data) and zlib.crc32(tag+body)==struct.unpack_from('>I',data,pos+8+n)[0],'PNG CRC')
   if pos==8:v.need(tag==b'IHDR' and struct.unpack_from('>II',body)==(1200,800),'PNG size')
   if tag==b'IDAT':idat=True
   pos+=12+n
   if tag==b'IEND':end=True;break
  v.need(end and idat and pos==len(data) and v.digest(data)==o['png_sha256'],'PNG identity')
  (raw/(phase+'.png')).write_bytes(data)
  def rel(ps):return sorted(str(Path(p).relative_to(app)) for p in ps)
  out.append({'stage':phase,'wid':o['x11'],'title':o['title'],'controller':m['page'],'marker':m,'mappedReady':rel(o['mapped_ready']),'mappedCapture':rel(o['mapped_capture']),'sha256':v.digest(data)})
 v.need(v.equal(app,claim)==check['manifest'],'stage changed')
 log=(specimen/'test-private.log').read_text(errors='replace');case='BusinessShortcutFixtureQA.testNativeBusinessRoutes';q.passed(log)
 testcase=[l for l in log.splitlines() if l.startswith('Test Case ')]
 v.need(len(testcase)==2 and testcase[0].startswith(f"Test Case '{case}' started") and testcase[1].startswith(f"Test Case '{case}' passed") and all(len(l)<250 for l in testcase),'raw case')
 totals=[l.strip() for l in log.splitlines() if re.match(r'^\s*Executed \d+ tests?, with ',l)]
 v.need(1<=len(totals)<=4 and all(re.fullmatch(r'Executed 1 test, with 0 failures(?: \(0 unexpected\))? in [0-9. ()a-zA-Z]+',l) for l in totals),'raw summary')
 result={'scope':'synthetic candidate full app host, real hub/card/editor/back; no packaged launch, live/RPC, cost or timing claim','argv':[v.SELECTOR,'saved',args.kind,'day',1200],'manifest':check['manifest'],'rawCases':testcase,'rawSummaries':totals,'loader':check['paths'],'phases':out}
 (raw/'result.json').write_text(json.dumps(result,sort_keys=True,indent=2)+'\n')
if __name__=='__main__':main()
