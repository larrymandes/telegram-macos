"""Public reference only. Usage: python3 verify.py APP_CHECKOUT ; outputs to RUNNER_TEMP."""
from pathlib import Path
import concurrent.futures, hashlib, os, re, platform, subprocess, sys, tempfile
side=Path(__file__).resolve().parent
app=Path(sys.argv[1]).resolve()
pin='4334a025cfdfcbf10ed5d98d5f07914797e7c19f'
base='f5c3092887fc5f36337e3c8fe0d7493bfe8f0f71'
src=Path('packages/MediaRecorder/Sources/MediaRecorder')
w=Path(tempfile.mkdtemp(prefix='public-opus-',dir=os.environ.get('RUNNER_TEMP')))
print('WORKSPACE',w,'REFERENCE',pin,'NOT the app gitlink',flush=True)
def run(*a, cwd=None): subprocess.run(list(map(str,a)),cwd=cwd,check=True)
paths=['PublicHeaders/OpusBinding/'+x+'.h' for x in ['TGDataItem','TGOggOpusWriter','OggOpusReader']]
paths+=['Sources/'+x for x in ['ogg/bitwise.c','ogg/framing.c','ogg/os_types.h','ogg/ogg.h','opusfile/info.c','opusfile/internal.c','opusfile/internal.h','opusfile/opusfile.c','opusfile/opusfile.h','opusfile/stream.c','opusenc/opusenc.m','opusenc/opus_header.c','opusenc/opus_header.h','TGDataItem.m','OggOpusReader.m']]
paths=['submodules/OpusBinding/'+p for p in paths]+['third-party/opus/opus-1.6.1.tar.gz']
blobs={'submodules/OpusBinding/PublicHeaders/OpusBinding/OggOpusReader.h': '383b0b94e12ff816bee23ebafd7b76502a081b0c', 'submodules/OpusBinding/PublicHeaders/OpusBinding/TGDataItem.h': 'b92deaf776578cd4ac0ba446c92afb6711d2250c', 'submodules/OpusBinding/PublicHeaders/OpusBinding/TGOggOpusWriter.h': '0f89f6114b819ac32857692acc42d0f7ecff2e74', 'submodules/OpusBinding/Sources/OggOpusReader.m': '85fdc1e37bb352788d0fbd138d29d21c0a205b75', 'submodules/OpusBinding/Sources/TGDataItem.m': 'edaca6c9b03bd6535f7ae6b9d7110a3e20d0ca3c', 'submodules/OpusBinding/Sources/ogg/bitwise.c': '68aca67548f44decfc450f477935332d3a3857c6', 'submodules/OpusBinding/Sources/ogg/framing.c': '3a2f0a6058ab647715271c6e94030676db7c0f85', 'submodules/OpusBinding/Sources/ogg/ogg.h': 'cea4ebed75d26b42605304287911a320ec0a1014', 'submodules/OpusBinding/Sources/ogg/os_types.h': 'd6691b703d502303af8691df738d41862c89d67c', 'submodules/OpusBinding/Sources/opusenc/opus_header.c': 'd00d4fba237a82237571ef4230ea305fda30bae5', 'submodules/OpusBinding/Sources/opusenc/opus_header.h': '473e03f29fdea433cf5335e3efa4150fb98d1747', 'submodules/OpusBinding/Sources/opusenc/opusenc.m': '1a3ca349c8aa26c16534aaa3959f71898dbcc116', 'submodules/OpusBinding/Sources/opusfile/info.c': '6cf98516a06cae687d738d416efe2aa93c7dd162', 'submodules/OpusBinding/Sources/opusfile/internal.c': '96c80def82f23585984fdc1746d9ca8cb946848c', 'submodules/OpusBinding/Sources/opusfile/internal.h': '1d21ca6faf2148771b491afc87d7f86de97b19ee', 'submodules/OpusBinding/Sources/opusfile/opusfile.c': '58383ca6dd2b114e60bec1bfb00dff9a3f7410c4', 'submodules/OpusBinding/Sources/opusfile/opusfile.h': 'fd7317ec6d523743a45d9f61f14bdb3ba48dd23e', 'submodules/OpusBinding/Sources/opusfile/stream.c': '0238a6b31bd9c730f326c0864a94c27ab2a6a305', 'third-party/opus/opus-1.6.1.tar.gz': '1fd46dc05644691888dc66aed8e470e9279517df'}
def fetch(p):
    dest=w/p; dest.parent.mkdir(parents=True,exist_ok=True)
    run('curl','-fsSL','--retry','4','--retry-all-errors','--connect-timeout','8','--max-time','90',
      'https://raw.githubusercontent.com/TelegramMessenger/Telegram-iOS/'+pin+'/'+p,'-o',dest)
    data=dest.read_bytes()
    blob=hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()
    assert blob==blobs[p],(p,blob)
    print('PUBLIC BLOB',blob,p,flush=True)
with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:list(pool.map(fetch,paths))
def product(mode,p):
    return subprocess.check_output(['git','-C',app,'show',base+':'+str(src/p)]).decode() if mode=='base' else (app/src/p).read_text()
def declaration(s,name):
    idx=s.index('func '+name+'('); j=s.index('{',idx); level=1; k=j+1
    while level:
        level+=(s[k]=='{')-(s[k]=='}'); k+=1
    return s[idx:k]
template=(side/'main.in').read_text()
def prepare(mode):
    p=w/mode; p.mkdir()
    original=product(mode,'ManagedAudioRecorder.swift')
    methods='\n'.join(declaration(original,n) for n in ('consumePCM','encodePacket','finishPCM','takeData'))
    (p/'main.swift').write_text(template.replace('__METHODS__',methods))
    (p/'RecorderPCM.swift').write_text(product(mode,'PCM/RecorderPCM.swift'))
for mode in ['base','candidate']: prepare(mode)
def pages(mode):
    for n in [1,959,960,961,1919,1920,1921]:
        b=(w/(mode+'-'+str(n)+'.ogg')).read_bytes(); i=0; a=[]
        while i<len(b):
            assert b[i:i+4]==b'OggS' and b[i+4]==0
            k=b[i+26]; h=i+27+k; end=h+sum(b[i+27:h]); assert end<=len(b)
            a.append((b[i+5],int.from_bytes(b[i+6:i+14],'little',signed=True),b[h:end])); i=end
        assert a[0][0]&2 and a[0][2][:8]==b'OpusHead' and a[1][2][:8]==b'OpusTags'
        assert sum(bool(f&4) for f,g,d in a)==1 and a[-1][0]&4
        preskip=int.from_bytes(a[0][2][10:12],'little')
        want=n//960*960 if mode=='base' else n
        assert a[-1][1]-preskip==want
        print(mode,'input',n,'preskip',preskip,'eosGranule',a[-1][1],'decodedExpected',want)
bind=w/'submodules/OpusBinding'; s=bind/'Sources'; h=bind/'PublicHeaders/OpusBinding'
prefix=w/'codec'; run('tar','-xzf',w/paths[-1],'-C',w)
codec=w/'opus-1.6.1'
run('./configure','--disable-shared','--disable-doc','--disable-extra-programs','--prefix='+str(prefix),cwd=codec)
run('make','-s','-j4',cwd=codec);run('make','-s','install',cwd=codec)
inc=['-I'+str(p) for p in [s,s/'opusfile',h,prefix/'include',prefix/'include/opus']]
cfiles=[*sorted((s/'ogg').glob('*.c')),*sorted((s/'opusfile').glob('*.c')),s/'opusenc/opus_header.c']
objc=[s/'opusenc/opusenc.m',s/'TGDataItem.m',s/'OggOpusReader.m']
objects=[]
for code in cfiles+objc:
    dest=w/(code.name+'.o')
    extra=['-fobjc-arc','-Wno-deprecated-declarations'] if code.suffix=='.m' else []
    run('cc','-O2',*inc,*extra,'-c',code,'-o',dest)
    objects.append(dest)
bridge=w/'Bridge.h';bridge.write_text('\n'.join('#import "'+str(h/(n+'.h'))+'"' for n in ['TGDataItem','TGOggOpusWriter','OggOpusReader'])+'\n')
for mode in ['base','candidate']:
    d=w/mode
    run('swiftc','-O','-import-objc-header',bridge,d/'main.swift',d/'RecorderPCM.swift',*objects,prefix/'lib/libopus.a','-framework','Foundation','-o',d/'verify')
    run(d/'verify',w,mode); pages(mode)
