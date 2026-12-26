import argparse, hashlib, json, math, pathlib as P, platform, random, shutil, statistics as S, subprocess as sp, sys, tempfile
BASE='8cff99a511807a3063f0e47c2554ab99f12d85ad'
CAND='bb228575e72dd9a6b3fed6e40a25340661efa071'
DIR='packages/DocumentXPC/Sources/DocumentTextCore/'
FILES=['DocumentMarkdown'+s+'.swift' for s in ('Preparation','Scanner','Blocks','Budget','Bytes','Line','Links','Table','Tags')]+['DocumentHTMLReference.swift']
NAMES=['plain','fenced','mixed','lengths','count200','budget20k','unmatched','badLine','badDepth']
def cmd(*args, **kw): return sp.check_output([str(x) for x in args], timeout=kw.pop('timeout',300), **kw)
def digest(b): return hashlib.sha256(b).hexdigest()
def percentile(xs,q): return sorted(xs)[min(len(xs)-1,max(0,math.ceil(q*len(xs))-1))]
def median(xs): return S.median(xs)
def upper_med(xs):
    rng=random.Random(7419)
    return percentile([median(rng.choices(xs,k=len(xs))) for _ in range(2000)],.95)
def main():
    p=argparse.ArgumentParser()
    p.add_argument('--repo',default='.')
    p.add_argument('--driver',default=str(P.Path(__file__).with_name('main.swift')))
    p.add_argument('--out',default='markdown-proof')
    p.add_argument('--aa',type=int,default=12)
    p.add_argument('--ab',type=int,default=20)
    p.add_argument('--canary',action='store_true')
    opt=p.parse_args(); repo=P.Path(opt.repo).resolve(); out=P.Path(opt.out).resolve(); driver=P.Path(opt.driver).resolve()
    assert opt.aa>=12 and opt.ab>=20, 'undersampled full run'
    out.mkdir(parents=True,exist_ok=True)
    (out/'summary.json').unlink(missing_ok=True)
    raw=out/'raw.jsonl'; raw.write_text('',encoding='utf8')
    meta={'base':BASE,'candidate':CAND,'platform':platform.platform(),'machine':platform.machine(),'toolchain':cmd('swiftc','--version').decode(),'sourceHashes':{},'driverHash':digest(driver.read_bytes())}
    assert '6.4.4' in meta['toolchain'], 'wrong toolchain'
    for sha in (BASE,CAND): assert cmd('git','-C',repo,'rev-parse',sha+'^{commit}').decode().strip()==sha
    (out/'meta.json').write_text(json.dumps(meta,indent=2),encoding='utf8')
    with tempfile.TemporaryDirectory(prefix='md-release-') as t:
        t=P.Path(t); exes={}
        for tag,sha in [('A',BASE),('B',CAND)]:
            folder=t/tag;folder.mkdir(); shutil.copyfile(driver,folder/'main.swift'); hashes={}
            for name in FILES:
                b=cmd('git','-C',repo,'show',sha+':'+DIR+name); (folder/name).write_bytes(b); hashes[name]=digest(b)
            meta['sourceHashes'][tag]=hashes
            exe=folder/('bench.exe' if sys.platform=='win32' else 'bench')
            sp.run(['swiftc','-O','-whole-module-optimization',*[str(folder/f) for f in FILES],str(folder/'main.swift'),'-o',str(exe)],check=True,timeout=300)
            exes[tag]=exe
        changed=[f for f in FILES if meta['sourceHashes']['A'][f]!=meta['sourceHashes']['B'][f]]
        assert changed==['DocumentMarkdownPreparation.swift'],changed
        (out/'meta.json').write_text(json.dumps(meta,indent=2),encoding='utf8')
        exes['A2']=exes['A'].with_name('baseline2'+exes['A'].suffix);shutil.copy2(exes['A'],exes['A2'])
        verified={tag:cmd(exe,'verify') for tag,exe in exes.items()}
        for tag,data in verified.items(): (out/(tag+'-outputs.json')).write_bytes(data)
        assert verified['A']==verified['A2']==verified['B'],'canonical output mismatch'
        snaps=json.loads(verified['A']);assert [x['name'] for x in snaps]==NAMES+['fuzz'+str(i) for i in range(128)]
        print('VERIFIED',len(snaps),'outputs',digest(verified['A']),flush=True)
        counts=json.loads(cmd(exes['A'],'calibrate'));assert len(counts)==len(NAMES) and all(isinstance(x,int) and x>0 for x in counts)
        meta['counts']=dict(zip(NAMES,counts));(out/'meta.json').write_text(json.dumps(meta,indent=2),encoding='utf8')
        rows=[]; sinks={}
        def invoke(phase,round_no,pos,tag):
            payload=json.loads(cmd(exes[tag],'run',str(round_no%len(NAMES)),*counts,timeout=120))
            assert sorted(x['name'] for x in payload)==sorted(NAMES)
            for x in payload:
                n=x['name']; assert x['reps']==counts[NAMES.index(n)] and x['wallNS']>0 and x['cpuNS']>0
                assert x['sink']==sinks.setdefault(n,x['sink']),'timed result mismatch'
                row=dict(phase=phase,round=round_no,position=pos,tag=tag,**x);rows.append(row)
                with raw.open('a',encoding='utf8') as f:f.write(json.dumps(row)+'\n')
        if opt.canary:
            invoke('canary',0,0,'A');invoke('canary',0,1,'B');print('CANARY ONLY (not a timing pass)',flush=True);return
        for phase,other,rounds in [('AA','A2',opt.aa),('AB','B',opt.ab)]:
            for r in range(rounds):
                order=['A',other,other,'A'] if r%2==0 else [other,'A','A',other]
                for pos,tag in enumerate(order):invoke(phase,r,pos,tag)
                print(phase,r+1,'/',rounds,flush=True)
        def summarize(name,phase,other,rounds):
            rs=[r for r in rows if r['name']==name and r['phase']==phase]
            assert len(rs)==rounds*4
            def norms(r,kind):return r[kind+'NS']/r['reps']
            def arm(tag,kind):return [norms(r,kind) for r in rs if r['tag']==tag]
            a,b=arm('A','wall'),arm(other,'wall');ac,bc=arm('A','cpu'),arm(other,'cpu')
            pairs=[]
            for i in range(rounds):
                x=[norms(r,'wall') for r in rs if r['round']==i and r['tag']=='A'];y=[norms(r,'wall') for r in rs if r['round']==i and r['tag']==other]
                assert len(x)==len(y)==2;pairs.append(S.mean(y)/S.mean(x))
            return dict(aMedian=median(a),otherMedian=median(b),aP95=percentile(a,.95),otherP95=percentile(b,.95),medianRatio=median(b)/median(a),p95Ratio=percentile(b,.95)/percentile(a,.95),pairedMedian=median(pairs),pairedUpper95=upper_med(pairs),pairedDeviationP95=percentile([abs(x-1) for x in pairs],.95),aCpuMedian=median(ac),otherCpuMedian=median(bc),aCpuP95=percentile(ac,.95),otherCpuP95=percentile(bc,.95),samplesPerArm=len(a),pairRatios=pairs)
        reports={};ok=True
        for n in NAMES:
            aa=summarize(n,'AA','A2',opt.aa);ab=summarize(n,'AB','B',opt.ab)
            aa_ok=1/1.02<=aa['medianRatio']<=1.02 and 1/1.03<=aa['p95Ratio']<=1.03 and aa['pairedDeviationP95']<=.05
            ab_ok=ab['medianRatio']<=1.02 and ab['p95Ratio']<=1.03 and ab['pairedUpper95']<=1.03
            cpu_ok=aa['aCpuMedian']>0 and aa['aCpuP95']>0 and ab['aCpuMedian']>0 and ab['aCpuP95']>0 and ab['otherCpuMedian']>0 and ab['otherCpuP95']>0 and 1/1.03<=aa['otherCpuMedian']/aa['aCpuMedian']<=1.03 and 1/1.05<=aa['otherCpuP95']/aa['aCpuP95']<=1.05 and ab['otherCpuMedian']/ab['aCpuMedian']<=1.03 and ab['otherCpuP95']/ab['aCpuP95']<=1.05
            reports[n]=dict(AA=aa,AB=ab,aaStable=aa_ok,abWithinGate=ab_ok,cpuWithinGate=cpu_ok);ok &= aa_ok and ab_ok and cpu_ok
            print(n,'AA',aa['medianRatio'],aa['p95Ratio'],'AB',ab['medianRatio'],ab['p95Ratio'],'upper',ab['pairedUpper95'],aa_ok and ab_ok and cpu_ok,'cpu',cpu_ok,flush=True)
        result={'status':'NO_MEASURABLE_REGRESSION' if ok else 'HOLD_NOISY_OR_SLOW','outputsSHA256':digest(verified['A']),'reports':reports}
        (out/'summary.json').write_text(json.dumps(result,indent=2),encoding='utf8')
        print(result['status'],flush=True)
        if not ok:sys.exit(1)
if __name__=='__main__':main()
