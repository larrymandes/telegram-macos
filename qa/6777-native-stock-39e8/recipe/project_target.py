"""Private compile-error projection: return only an allowlisted phase + category.
Never emit diagnostic text, paths, command arguments, symbols, stack or environment.
"""
import os,re,stat,sys
from pathlib import Path
STAGES=frozenset(b'source-guard platform-guard environment-guard official-import stock-products native-dependencies build-variables swift-build-tests products-path helpers resources product-check'.split())
WINDOW=128*1024

def private_read(path):
    fd=os.open(path, os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC)
    f=os.fdopen(fd,'rb')
    st=os.fstat(fd)
    if not stat.S_ISREG(st.st_mode) or st.st_nlink!=1:
        f.close()
        raise ValueError('not single regular file')
    return f,st.st_size

def state(marker):
    try:
        f,n=private_read(marker)
        with f:
            if not 0<n<=80: return b'unknown',0
            x=re.fullmatch(rb'([a-z-]+) (0|[1-9][0-9]{0,18})\n',f.read(81))
            if x and x[1] in STAGES: return x[1],int(x[2])
    except (OSError,ValueError):
        pass
    return b'unknown',0

def category(log,offset):
    try:
        f,n=private_read(log)
        with f:
            if not 0<=offset<n: return b'nonzero-exit'
            # Consume only complete lines. Short last lines without LF are ignored.
            if n-offset<=WINDOW*2:
                f.seek(offset); data=f.read(WINDOW*2).rpartition(b'\n')[0]
            else:
                f.seek(offset); front=f.read(WINDOW).rpartition(b'\n')[0]
                f.seek(n-WINDOW); back=f.read(WINDOW).partition(b'\n')[2].rpartition(b'\n')[0]
                data=front+b'\n'+back
    except (OSError,ValueError):
        return b'nonzero-exit'
    kinds=set()
    for line in data.split(b'\n'):
        if not (1<=len(line)<=4096): continue
        if line.startswith((b'ld.lld: error: undefined symbol:',b'ld.lld: error: unable to find library ')):
            kinds.add(b'linker-unresolved')
            continue
        # The path is not returned or stored. Exclude source excerpts and traceback lines.
        m=re.match(rb'^[^|\x00\r\n]{1,2048}\.swift:[0-9]{1,8}:[0-9]{1,8}: error: (.+)$',line)
        if not m: continue
        msg=m[1]
        if msg.startswith((b'cannot find ',b'value of type ')) and (b' in scope' in msg or b' has no member ' in msg): kinds.add(b'swift-name')
        elif (msg.startswith((b'cannot convert value',b'cannot assign value',b'type of expression is ambiguous'))
              or re.fullmatch(rb"'[^'\r\n]{1,2048}' is ambiguous for type lookup(?: in this context)?",msg)): kinds.add(b'swift-type')
        elif msg.startswith(b'type ') and b'does not conform to protocol' in msg: kinds.add(b'swift-conformance')
        elif msg.startswith((b'no such module ',b'unable to find module dependency:')): kinds.add(b'swift-import')
        elif b'No space left on device' in msg: kinds.add(b'storage-full')
        else: kinds.add(b'other-swift-error')
    if len(kinds)>1: return b'mixed-observations'
    return next(iter(kinds),b'nonzero-exit')

def project(marker,log,rc):
    if not 1<=rc<=255: raise ValueError('nonzero target exit required')
    stage,offset=state(marker)
    c=(b'limit-or-signal-status' if rc in (124,137,143) else
       category(log,offset) if stage==b'swift-build-tests' else b'nonzero-exit')
    return stage+b':'+c+b'\n'

if __name__=='__main__':
    m,l,rc,o=sys.argv[1:]
    result=project(m,l,int(rc))
    # No pre-existing file is overwritten; script runs under umask 077.
    with Path(o).open('xb') as f: f.write(result)
