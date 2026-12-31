"""Finite observations, never a diagnosis. No raw fields or unbounded reads."""
import os
import re
import stat
import sys
from pathlib import Path

WINDOW = 512 * 1024
SOURCE = b'packages/BusinessUI/Sources/BusinessUI/BusinessPage.swift'
CHANGED = {str(n).encode(): b'bp-' + str(n).encode() for n in (46,47,*range(69,79))}
POS = re.compile(rb"(/[^:|\x00-\x1f\x7f]{1,2048}\.swift):([1-9][0-9]{0,7}):[1-9][0-9]{0,7}: error: (.+)")
NAME = re.compile(rb"(?:cannot find (?:type )?'[^']+' in scope|(?:value of type|type) '[^']+' has no member '[^']+')")
TYPE = re.compile(rb"(?:cannot convert value of type .+ to expected argument type .+|cannot assign value of type .+ to type .+|type of expression is ambiguous without a type annotation|'[^']+' is ambiguous for type lookup(?: in this context)?|generic parameter '[^']+' could not be inferred|cannot infer contextual base in reference to member '[^']+')")
CONFORM = re.compile(rb"type '[^']+' does not conform to protocol '[^']+'")
IMPORT = re.compile(rb"(?:no such module '[^']+'|unable to find module dependency: '[^']+')")

def tail(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    with os.fdopen(fd, 'rb') as f:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or st.st_size == 0:
            return []
        start = max(0,st.st_size-WINDOW)
        f.seek(start)
        data = f.read(min(st.st_size,WINDOW))
        if len(data) != min(st.st_size,WINDOW) or not data.endswith(b'\n'):
            return []
        if start: data = data.partition(b'\n')[2]
        return data[:-1].split(b'\n')

def swift_product_trace(lines, root):
    # Only the final complete Python traceback, exact three pinned frames, and
    # exact public build.py:1323 Linux argv. Do not infer this from progress.
    try: idx = len(lines)-1-lines[::-1].index(b'Traceback (most recent call last):')
    except ValueError: return None
    bt = lines[idx:]
    if len(bt) > 80: return None
    driver = b'  File "' + root + b'/packages/TelegramHost/build.py", line '
    frames = [x for x in bt if x.startswith(driver)]
    if frames[-3:] != [driver+s for s in (b'1323, in build_client',b'108, in build_app',b'65, in run')]:
        return None
    argv1 = ['swift','build','--product','Telegram','--scratch-path',os.fsdecode(root) + '/packages/TelegramHost/.build','--manifest-cache','none','--configuration','debug','--jobs','2','-Xswiftc']
    argv2 = ['-Xswiftc','-use-ld=lld','-Xlinker','-z','-Xlinker','nostart-stop-gc','-Xlinker','-lfreetype','-Xlinker','-lfontconfig']
    pattern = (re.escape(b"subprocess.CalledProcessError: Command '"+repr(argv1).encode()[:-1]+b", '")
               + rb"-D[A-Za-z0-9_]{1,64}" + re.escape(b"', "+repr(argv2).encode()[1:]+b"' ")
               + rb"(returned non-zero exit status (?:[1-9][0-9]?|1[0-9]{2}|2[0-4][0-9]|25[0-5])|died with <Signals\.SIG(?:KILL: 9|TERM: 15|SEGV: 11|ABRT: 6)>)\.")
    m=re.fullmatch(pattern,bt[-1]) if len(bt[-1])<=4096 else None
    if not m: return None
    return idx, m[1].startswith(b'died')

def project(log, root, rc):
    if not re.fullmatch(r'(?:[1-9][0-9]?|1[0-9]{2}|2[0-4][0-9]|25[0-5])', rc):
        raise ValueError('canonical nonzero status required')
    if int(rc)==124: return b'driver:timeout-status:none\n'
    if 129<=int(rc)<=192: return b'driver:signal-range-status:none\n'
    try: lines=tail(log)
    except OSError: lines=[]
    root=os.fsencode(root)
    if not lines: return b'driver:unknown:none\n'
    final=lines[-1]
    # Direct terminal Python exceptions only: no guessing OOM from SIGKILL.
    last80=lines[-80:]
    traceback=b'Traceback (most recent call last):'
    recent=last80[len(last80)-last80[::-1].index(traceback):] if traceback in last80 else []
    driver_frame=rb'  File "'+re.escape(root)+rb'/packages/TelegramHost/build\.py", line [1-9][0-9]{0,3}, in [A-Za-z_][A-Za-z0-9_]*'
    if len(final)<=4096 and any(re.fullmatch(driver_frame,l) for l in recent):
        if re.fullmatch(rb'OSError: \[Errno 28\] No space left on device(?:: .+)?',final):
            return b'driver:storage-full:none\n'
        if re.fullmatch(rb'(?:MemoryError|OSError: \[Errno 12\] Cannot allocate memory(?:: .+)?)',final):
            return b'driver:memory-resource:none\n'
    stamp=(b"The app didn't build, and nothing says what "+root+b"/core-xprojects/calls/build/x64 was built from, so it may be older than its sources. Remove it and run build.py again")
    # Pinned build_app's sole driver callsite uses --product Telegram; on
    # an unstamped call engine it replaces CalledProcessError with this text.
    trace=(len(lines)-1,False) if final==stamp else swift_product_trace(lines,root)
    if trace is None: return b'driver:unknown:none\n'
    end,signaled=trace
    if signaled: return b'swift-telegram:child-signal-observed:none\n'
    kinds=set(); locations=set()
    # SwiftPM step is terminal, but observations in a tail are not causal proof.
    # Only absolute located Swift diagnostic records; never source excerpts.
    # SwiftPM can have printed earlier output for other tools. Only inspect the
    # last debug-build interval if its banner survived the bounded tail.
    # No join across a truncated banner, no release-build or prior command reuse.
    markers=[i for i,line in enumerate(lines[:end]) if line in (b'Building for debugging...',b'Building for production...')]
    if not markers or lines[markers[-1]]!=b'Building for debugging...':
        return b'swift-telegram:unknown:none\n'
    for line in lines[markers[-1]+1:end]:
        if not 1<=len(line)<=4096 or any(x<32 or x==127 for x in line): continue
        if re.fullmatch(rb'ld\.lld: error: (?:undefined symbol: .+|unable to find library .+)',line):
            kinds.add(b'linker'); locations.add(b'none'); continue
        if re.fullmatch(rb'(?:ld\.lld: error: |LLVM ERROR: )(?:IO failure on output stream: |failed to write output .+: )No space left on device',line):
            kinds.add(b'storage-full'); locations.add(b'none'); continue
        m=POS.fullmatch(line)
        if not m or not m[1].startswith(b'/'): continue
        message=m[3]
        matches=[name for regex,name in ((NAME,b'swift-name'),(TYPE,b'swift-type'),(CONFORM,b'swift-conformance'),(IMPORT,b'swift-import')) if regex.fullmatch(message)]
        kind=matches[0] if len(matches)==1 else b'other-swift-error'
        kinds.add(kind)
        locations.add(CHANGED.get(m[2],b'none') if m[1]==root+b'/'+SOURCE else b'none')
    if not kinds: return b'swift-telegram:unknown:none\n'
    if len(kinds)!=1: return b'swift-telegram:mixed:none\n'
    return b'swift-telegram:'+kinds.pop()+b':'+(locations.pop() if len(locations)==1 else b'none')+b'\n'

if __name__=='__main__':
    log,root,rc,out=sys.argv[1:]
    value=project(log,root,rc)
    with Path(out).open('xb') as f: f.write(value)
