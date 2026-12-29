#!/usr/bin/env python3
"""Replay both raw result sets; do not infer missing cases or pass from counts."""
import argparse
import json
from pathlib import Path
import sys
import run_tests as r

ADD_SHA=r.CASE['additionDigest']
def ids(d): return {(f,n) for f,cases in d.items() for n in cases}
def diffs(a,b):
    # Only observations on both sides are compared. Absence of a result is never a pass or removal.
    A=ids(a);B=ids(b)
    def row(f,n,**v): return dict(file=f,name=n,**v)
    same=0;changes=[];both_failed=[]
    for f,n in sorted(A&B):
        old=a[f][n];new=b[f][n]
        if old['passed'] and new['passed']: same+=1
        elif old['passed'] != new['passed']: changes.append(row(f,n,before=old,after=new))
        else: both_failed.append(row(f,n,before=old,after=new))
    return {'commonObserved':len(A&B),'commonPassing':same,'changedPassFail':changes,
            'failedOnBoth':both_failed}
def compare(ev):
    statuses={}; all_results={}; declared={}; infos={}; errors=[]
    for side in ('before','after'):
        path=ev/side
        try:
            fresh=r.replay(path,side)
            saved=r.load(path/'summary.json')
            r.need(r.dump(fresh)==r.dump(saved),'stored summary differs from raw replay')
            rc=r.small(path/'run-tests.exit')
            r.need(rc==(b'0\n' if fresh['green'] else b'1\n'),'runner exit differs from replay')
            statuses[side]={k:v for k,v in fresh.items() if k not in ('results','rawProof','scope')}
            all_results[side]=fresh['results'];declared[side]=r.load(path/'declarations.json')
            infos[side]=r.load(path/'invocation.json')
        except (ValueError,OSError,RecursionError) as e:
            statuses[side]={'valid':False,'green':False,'fatal':str(e)[:640]}
    result={'scope':r.SCOPE,'sides':statuses,'pairErrors':errors}
    if set(all_results)=={'before','after'}:
        i,j=(infos[s] for s in ('before','after'))
        if i['tool']!=j['tool'] or i['toolSha256']!=j['toolSha256']: errors.append('not the same executable')
        if i['root']==j['root'] or i['profile']==j['profile']: errors.append('sources or profiles not separate')
        A,B=(ids(declared[s]) for s in ('before','after'))
        common=A&B;removed=sorted(A-B); added=sorted(B-A)
        result['addedDeclared']=[{'file':f,'name':n,'observation':all_results['after'].get(f,{}).get(n)} for f,n in added]
        result['removedDeclared']=[{'file':f,'name':n} for f,n in removed]
        result['commonDeclared']=len(common)
        if removed or len(common)!=r.CASE['sharedCases'] or len(added)!=r.CASE['addedCases'] or r.sha(r.dump(added))!=ADD_SHA:
            errors.append('unexpected exact case-identity delta')
        if any(declared['before'][f][n]['scenario']!=declared['after'][f][n]['scenario'] for f,n in common):
            errors.append('changed scenario for a shared case')
        for s in ('before','after'):
            missing=sorted(ids(declared[s])-ids(all_results[s]))
            statuses[s]['missingObservations']=[{'file':f,'name':n} for f,n in missing]
        result.update(diffs(all_results['before'],all_results['after']))
    result['standaloneGreen']=not errors and all(statuses[s]['green'] for s in ('before','after'))
    return result
def main(argv=None):
    cli=argparse.ArgumentParser(description=__doc__);cli.add_argument('evidence',type=Path)
    p=cli.parse_args(argv).evidence
    res=compare(p);r.put(p/'comparison.json',res)
    print(json.dumps({k:v for k,v in res.items() if k not in ('sides','addedDeclared','removedDeclared')},ensure_ascii=False))
    return 0 if res['standaloneGreen'] else 1
if __name__=='__main__': sys.exit(main())
