#!/usr/bin/env python3
"""Frozen #6777 standalone source check. Usage: run_tests.py TOOL APP PROFILE EVIDENCE SIDE.
Each child gets fresh stdout/stderr files, a hard 180s deadline, and 2 MiB per log.
Only accepts the pinned Rust JSON contract. This is not a native app test.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import resource
import subprocess
import sys

SUITES = dict(chatbot=14, hours=25, intro=7, linkname=5, links=4, location=13,
              message=20, quickreplies=12, quickreplyname=5, timezones=8, **{'hours.day': 10})
FOLDER = 'packages/BusinessUI/Sources/BusinessUI/Loom'
CASE_MANIFEST_SHA = '9a8d4d121205fadda4086250d58e465ebe572f37259eeeb2b21447014f04b42a'
LIMIT = 2 * 1024 * 1024
CHECK_FILES = 33  # 12 Loom documents/modules, 11 .test.loom, 10 .mock.json
SCOPE = 'Frozen standalone Rust headless fixtures and source-derived profile; not a Swift, native app, server, or performance test.'
HEADER = re.compile(r'^\s*test\s+("(?:[^"\\]|\\.)*")\s*\{\s*$')
SELECT = re.compile(r'^\s*(?:scenario|fixture)\s*\(\s*("(?:[^"\\]|\\.)*")\s*\)\s*$')
class Invalid(ValueError): pass

def need(ok, message):
    if not ok: raise Invalid(message)

def read_json(raw):
    def pairs(xs):
        val = {}
        for k,v in xs:
            need(k not in val, f'duplicate JSON key: {k!r}')
            val[k]=v
        return val
    def invalid(x): raise Invalid('non-JSON constant: '+x)
    return json.loads(raw.decode('utf-8'),object_pairs_hook=pairs,parse_constant=invalid)
def dump(v):
    return json.dumps(v,ensure_ascii=False,sort_keys=True,allow_nan=False,separators=(',',':')).encode('utf-8')+b'\n'
def put(p,v): p.write_bytes(dump(v))
def sha(b): return hashlib.sha256(b).hexdigest()
def load(p): return read_json(small(p))
def small(p):
    need(p.is_file() and not p.is_symlink() and p.stat().st_size < LIMIT, 'missing, linked or oversized: '+p.name)
    return p.read_bytes()
def integer(x): return type(x) is int and x >= 0
def textval(x): return isinstance(x,str) and bool(x.strip())
_manifest_bytes=small(Path(__file__).resolve().with_name('case-pins.json'))
need(sha(_manifest_bytes)==CASE_MANIFEST_SHA,'case-pins.json byte digest mismatch')
CASE=read_json(_manifest_bytes)
DECL_SHA={k:v['declarations'] for k,v in CASE['sides'].items()}
def side_counts(side):
    need(side in DECL_SHA,'bad side')
    return CASE['sides'][side]['suiteCounts']
def source_check(root,side):
    folder=root/FOLDER
    files=[p for p in folder.rglob('*') if p.is_file()]
    need(not any(p.is_symlink() for p in files),'linked package input')
    actual={p.relative_to(root).as_posix():sha(small(p)) for p in files}
    need(actual==CASE['sides'][side]['sourceSHA256'],'frozen package source SHA-256 manifest mismatch')
def declare(p):
    # This extractor targets only these frozen test sources; refuse unsupported headers.
    lines=p.read_text(encoding='utf-8-sig').splitlines()
    cases={}; prev=None
    for i,line in enumerate(lines,1):
        m=HEADER.fullmatch(line)
        if not m:
            need(not re.match(r'^\s*test\b',line),'unrecognized declaration at '+str(i))
            continue
        name=read_json(m[1].encode())
        need(textval(name) and name not in cases,'empty or duplicate declaration')
        if prev is not None: cases[prev]['end']=i-1
        first=next((x for x in lines[i:] if x.strip() and not x.lstrip().startswith('//')), '')
        sel=SELECT.fullmatch(first)
        need(sel or not re.match(r'^\s*(scenario|fixture)\b',first),'unrecognized scenario')
        cases[name]={'start':i,'end':len(lines),'scenario':read_json(sel[1].encode()) if sel else None}
        prev=name
    return cases
def check_decl(decl,side):
    expected=side_counts(side)
    need(isinstance(decl,dict) and set(decl)==set(expected),'unexpected or missing suite')
    for rel,n in expected.items():
        need(isinstance(decl[rel],dict) and len(decl[rel])==n,'wrong case count: '+rel)
    need(sha(dump(decl))==DECL_SHA[side],'declaration, scenario or source line-range digest differs from frozen sources')
def collect(root,side):
    source_check(root,side)
    folder=root/FOLDER
    actual={p.relative_to(root).as_posix() for p in folder.rglob('*.test.loom')}
    need(actual==set(side_counts(side)),'missing or unexpected .test.loom suites')
    decl={}
    for rel in sorted(actual):
        p=root/rel
        need(not p.is_symlink() and p.is_file() and p.with_name(p.name[:-10]+'.loom').is_file(),
             'missing or linked fixture/screen: '+rel)
        decl[rel]=declare(p)
    check_decl(decl,side)
    return decl
def obj(x,required,allowed):
    need(type(x) is dict and required<=set(x)<=allowed,'missing or unexpected JSON keys')
def validate_test(report,rc,suite,source):
    top={'ok','passed','failed','tests'}
    obj(report,top,top)
    need(type(report['ok']) is bool and integer(report['passed']) and integer(report['failed']),'invalid test counts/status')
    need(type(report['tests']) is list and type(rc) is int and rc in (0,1),'invalid tests/exit')
    rows={}
    req={'file','line','name'}
    for t in report['tests']:
        obj(t,req,req|{'scenario','error'})
        name=t['name']
        need(textval(name) and name in suite and name not in rows,'unknown or duplicated case')
        need(t['file']==source,'wrong file for '+name)
        line=t['line']; decl=suite[name]
        need(integer(line) and decl['start']<=line<=decl['end'],'invalid case line for '+name)
        need(('scenario' not in t if decl['scenario'] is None else t.get('scenario')==decl['scenario']),
             'missing or incorrect scenario for '+name)
        need('error' not in t or textval(t['error']),'explicit null/empty or invalid error for '+name)
        rows[name]={'passed':'error' not in t,'error':t.get('error'),'scenario':t.get('scenario'),'line':line}
    need(set(rows)==set(suite),'missing test case(s)')
    failed=sum(not r['passed'] for r in rows.values())
    need(report['failed']==failed and report['passed']==len(rows)-failed,'case accounting mismatch')
    need(report['ok']==(failed==0) and (rc==0)==report['ok'],'test status/exit mismatch')
    return rows
def validate_check(report,rc):
    req={'ok','checked','files','nodes','issues'}
    obj(report,req,req|{'cost','costLimit','costLimitSource','costRegressions'})
    need(type(rc) is int and rc in (0,1) and type(report['ok']) is bool,'invalid check status')
    need(all(integer(report[k]) for k in ('checked','files','nodes')) and report['files']==CHECK_FILES
         and report['checked']<=report['files'] and type(report['issues']) is list,'invalid package check accounting')
    errors=0; skipped=0
    for item in report['issues']:
        obj(item,{'severity','message','file'},{'severity','message','file','repairable','line','column'})
        need(item['severity'] in ('error','warning','skipped') and textval(item['message']) and textval(item['file']),
             'malformed check issue')
        need(all(integer(item[k]) for k in ('line','column') if k in item),'malformed issue location')
        need('repairable' not in item or item['repairable'] is True,'bad repairable flag')
        errors+=item['severity']=='error'; skipped+=item['severity']=='skipped'
    need((rc==0)==report['ok'] and report['ok']==(not errors),'package check status/exit mismatch')
    return report['ok'] and not skipped and report['checked']==CHECK_FILES and report['nodes']>0
def label(i,rel): return f'{i:02d}-{Path(rel).stem}'
def command(info,op,target):
    return [info['tool'],op,str(Path(info['root'])/target),'--profile',info['profile'],'--repo',info['root'],'--trust','app','--json']
def invoke(ev,key,argv,root):
    put(ev/(key+'.command.json'),argv)
    def limit_files(): resource.setrlimit(resource.RLIMIT_FSIZE,(LIMIT,LIMIT))
    with (ev/(key+'.stdout')).open('xb') as out, (ev/(key+'.stderr')).open('xb') as err:
        try:
            r=subprocess.run(argv,cwd=root,stdin=subprocess.DEVNULL,stdout=out,stderr=err,
                             timeout=180,preexec_fn=limit_files,check=False)
            rc=r.returncode
        except subprocess.TimeoutExpired: rc=124
        except OSError as e:
            err.write(('launcher: '+str(e)+'\n').encode()); rc=126
    (ev/(key+'.exit')).write_text(str(rc)+'\n')
def raw(ev,key,expected):
    need(load(ev/(key+'.command.json'))==expected,'recorded command differs')
    o=small(ev/(key+'.stdout'));e=small(ev/(key+'.stderr')); rawrc=small(ev/(key+'.exit'))
    need(re.fullmatch(rb'-?(0|[1-9][0-9]*)\n',rawrc),'invalid exit record')
    return read_json(o),int(rawrc),{'stdout':sha(o),'stderr':sha(e),'exit':sha(rawrc),'command':sha(dump(expected))}
def replay(ev,side):
    info=load(ev/'invocation.json'); decl=load(ev/'declarations.json')
    obj(info,{'root','tool','profile','toolSha256','side'}, {'root','tool','profile','toolSha256','side'})
    need(info['side']==side and all(textval(info[k]) and Path(info[k]).is_absolute() for k in ('root','profile','tool')) and
         isinstance(info['toolSha256'],str) and re.fullmatch('[a-f0-9]{64}',info['toolSha256']), 'invalid invocation')
    check_decl(decl,side)
    results={}; proof={}; errors=[]
    for i,rel in enumerate(sorted(decl)):
        key=label(i,rel); argv=command(info,'test',rel)
        try:
            rep,rc,proof[key]=raw(ev,key,argv)
            results[rel]=validate_test(rep,rc,decl[rel],argv[2])
        except (ValueError,OSError,RecursionError) as e:
            errors.append({'input':rel,'reason':str(e)[:640]})
    check_ok=False
    try:
        rep,rc,proof['package-check']=raw(ev,'package-check',command(info,'check',FOLDER))
        check_ok=validate_check(rep,rc)
    except (ValueError,OSError,RecursionError) as e:
        errors.append({'input':'package-check','reason':str(e)[:640]})
    rows=[r for group in results.values() for r in group.values()]
    n=sum(side_counts(side).values()); failed=sum(not r['passed'] for r in rows)
    valid=not errors and len(rows)==n and len(results)==len(decl)
    return {'side':side,'scope':SCOPE,'toolSha256':info['toolSha256'],'declarationSha256':DECL_SHA[side],
            'sourceCaseManifestSha256':CASE_MANIFEST_SHA,'expectedCaseCount':n,'suiteCount':len(decl),'validCaseCount':len(rows),'pass':len(rows)-failed,
            'fail':failed,'reportErrors':errors,'checkOk':check_ok,'results':results,'rawProof':proof,
            'valid':valid,'green':valid and check_ok and not failed}
def main(argv=None):
    cli=argparse.ArgumentParser(description=__doc__)
    for k in ('tool','app','profile','evidence'): cli.add_argument(k,type=Path)
    cli.add_argument('side',choices=tuple(DECL_SHA)); a=cli.parse_args(argv)
    ev=a.evidence.resolve(); ev.mkdir(parents=True,exist_ok=False)
    try:
        tool,root,profile=(p.resolve(strict=True) for p in (a.tool,a.app,a.profile))
        need(tool.is_file() and root.is_dir(),'invalid executable or root')
        with tool.open('rb') as f: toolsha=hashlib.file_digest(f,'sha256').hexdigest()
        info={'side':a.side,'tool':str(tool),'toolSha256':toolsha,'root':str(root),'profile':str(profile)}
        put(ev/'invocation.json',info)
        decl=collect(root,a.side);put(ev/'declarations.json',decl)
        for i,rel in enumerate(sorted(decl)):
            invoke(ev,label(i,rel),command(info,'test',rel),root)
        invoke(ev,'package-check',command(info,'check',FOLDER),root)
        summary=replay(ev,a.side)
    except (ValueError,OSError,RecursionError) as e:
        summary={'side':a.side,'scope':SCOPE,'valid':False,'green':False,'fatal':str(e)[:640]}
    put(ev/'summary.json',summary)
    print(json.dumps({k:v for k,v in summary.items() if k not in ('results','rawProof')},ensure_ascii=False))
    return 0 if summary['green'] else 1
if __name__=='__main__': sys.exit(main())
