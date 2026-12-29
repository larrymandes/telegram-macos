#!/usr/bin/env python3
"""Check real Swift/XCTest text logs; zero-match companion is never a passing case."""
import collections, json, re, sys
COMMON = ('testClosingStopsBackendWorkAndNothingStartsUnread','testDeclaredFunctionsMatchTheImplementation',
          'testEveryAppDataSignatureRejectsMalformedArguments','testHubDropsRepeatsAndLateValues',
          'testPageArgumentsAndChangingCursor','testReadNormalizationAndScopes')
FRESH = COMMON + ('testGroupStatsTakeAPeer',)

def check(raw, names=FRESH):
    expected=collections.Counter('LoomAppDataTests.'+n for n in names)
    matches=re.findall(r"^Test Case '([^']+)' (started at .+|passed \([^\r\n)]*\)|[^\r\n]+)$",raw,re.M)
    starts=collections.Counter(k for k,v in matches if v.startswith('started at '))
    passes=collections.Counter(k for k,v in matches if v.startswith('passed ('))
    if len(matches)!=2*len(expected) or not starts==passes==expected: raise ValueError(f'wrong/missing/duplicate/skipped/failed cases: {starts}, {passes}')
    for k in expected:
        events=[v for case,v in matches if case==k];
        if not (events[0].startswith('started at ') and events[1].startswith('passed (')): raise ValueError('reversed case: '+k)
    sums=re.findall(r'^\s*Executed (\d+) tests?, with (?:(\d+) tests? skipped and )?(\d+) failures? \((\d+) unexpected\)',raw,re.M)
    if not sums or any(int(skip or 0) or int(fail) or int(unex) or int(n) not in (0,len(expected)) for n,skip,fail,unex in sums) or not any(int(n)==len(expected) for n,*_ in sums): raise ValueError('bad summary')
    if re.search(r"^Test Suite '.+' failed at |^error: |^Fatal error: ",raw,re.M): raise ValueError('failed suite or process error')
    return {'distinct':len(expected),'passedExactlyOnce':sorted(passes),'summaryCounts':[int(s[0]) for s in sums]}
if __name__=='__main__':
    if sys.argv[1:] == ['--filter']:print('LoomAppDataTests/('+'|'.join(FRESH)+')$')
    else:
        with open(sys.argv[1],encoding='utf-8',errors='strict') as f: print(json.dumps(check(f.read()),indent=2))
