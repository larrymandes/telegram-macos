#!/usr/bin/env python3
import hashlib,json,subprocess,sys,tempfile
from pathlib import Path

def require(v,m):
 if not v: raise ValueError(m)
def ghash(bs):return hashlib.sha1(f'blob {len(bs)}\0'.encode()+bs).hexdigest()
rt=Path(sys.argv[1]).resolve(); dirs=[Path(p).resolve() for p in sys.argv[2:4]]; pinned={
 'loom-bindings':'b441ab76f6aa89a89c830145e6325d5e0a9521e8','loom_app_data.py':'e8f094601ec96a9bcf0fcfbe10a202408f711019','l10n_generate.py':'904ab744634a72aefea0048811da746e4b1b3729'}
for n,h in pinned.items():require(ghash((rt/n).read_bytes())==h,n)
outputs=[];cats=[];catr=[];rec=[]
for side,p,expectedc,expecteda in zip(('before','after'),dirs,('d476790a2d419bcddb2b15f62b139861a39b3d46','187092514267e6bd45538d4822c43c6f35b9ceea'),('a40a983e0fa901a3c8b26e92c9100ce0c82b1ba1a1157c395159a79a28a07148','c5689b22c78b7e4fd5fe5702e68aca8218c89b5cfbb5f8c63a5dad29333c017b')):
 c=p/'packages/LoomTelegram/Sources/LoomTelegram/Resources/TelegramLibraries.json';b=c.read_bytes();require(ghash(b)==expectedc,str(c));catr.append(json.loads(b));cats.append({l['name']+'.'+f['name']+'/'+f['kind']:f for l in catr[-1] for f in l['functions']})
 with tempfile.TemporaryDirectory() as td:
  out=Path(td)/'AppData.swift';subprocess.run([sys.executable,'-X','utf8','-B',str(rt/'loom-bindings'),'--app-data',str(c),str(out)],check=True)
  b=out.read_bytes();sha=hashlib.sha256(b).hexdigest();require(sha==expecteda,side);outputs.append(b.decode().splitlines());rec.append({'side':side,'catalogBlob':expectedc,'bytes':len(b),'lines':len(outputs[-1]),'sha256':sha})
require(set(cats[0])==set(cats[1]) and all(len(c)==1720 for c in cats) and all(len(c)==139 for c in catr),'catalog membership'); changed=sorted(k for k in cats[0] if cats[0][k]!=cats[1][k]);require(changed==['business.message/source','business.quickReplies/source'],'unexpected catalog drift')
left=list(outputs[0]);right=outputs[1]; ix=next(i for i,s in enumerate(left) if '.businessIntro, .quickReplies, .businessChatbot' in s and 'AppDataSignature(' in s);left[ix]=left[ix].replace('.businessIntro, .quickReplies, .businessChatbot','.businessIntro, .businessChatbot');ix=next(i for i,s in enumerate(left) if 'case .businessRecipients: return AppDataSignature' in s);left.insert(ix,'        case .quickReplies: return AppDataSignature(minimum: 0, parameters: [.bool], defaults: [.bool(false)])'); require(left.count('        case quickReplies')==1,'fields');left[left.index('        case quickReplies')]='        case quickReplies(cacheOnly: Bool?)';ix=left.index('            case .quickReplies: fields = .quickReplies');left[ix]='            case .quickReplies: fields = .quickReplies(cacheOnly: try decoder.optional(.bool))';require(left==right,'other generated drift')
print(json.dumps({'scope':'Actual official generated Swift source comparison, not native execution','generatorBlobs':pinned,'generated':rec,'catalogChangedFunctions':changed,'ui.pickChats':'same upstream async catalog declaration','share.items':'identical seven-argument declaration and generated decoding','completeLineArrayEqualAfterExpectedEdits':True},indent=2))
