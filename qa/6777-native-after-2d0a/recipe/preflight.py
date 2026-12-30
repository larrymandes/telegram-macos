#!/usr/bin/env python3
"""Candidate only. Independently validate freshly produced metadata and loader paths inside read-only mount, not remote provenance."""
import argparse,hashlib,json,os,re,subprocess,sys
from pathlib import Path
import independent as v
def go(root,manifest,swiftroot):
    v.need(os.geteuid()!=0,'never run test or preflight as root')
    for p in (root,manifest,swiftroot,Path(__file__).resolve().parent):v.need(os.statvfs(p).f_flag&os.ST_RDONLY,'writable admission inputs')
    v.need([l.split(':')[0].strip() for l in Path('/proc/self/net/dev').read_text().splitlines()[2:]]==['lo'],'non-local networking')
    reviewed=v.equal(root,manifest)
    prod=root/v.PRODUCT; core=[prod/'TelegramTests-test-runner',prod/'TelegramTests.so',*[root/p for p in v.LIBS]]
    lib=Path('/usr/lib/x86_64-linux-gnu').resolve(strict=True)
    ld=(lib/'ld-linux-x86-64.so.2').resolve(strict=True)
    v.need(ld.is_relative_to(lib) and swiftroot.name=='swift-6.4.4-RELEASE-ubuntu24.04','unexpected runtime')
    expected=set(core);seen={}; lines=[]
    clean={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C','HOME':os.environ['HOME']}
    for f in core:
        data=subprocess.check_output(['/usr/bin/readelf','-h','-d',f],env=clean,text=True,stderr=subprocess.STDOUT)
        v.need('ELF64' in data and 'Advanced Micro Devices X86-64' in data and not re.search(r'\((?:AUDIT|DEPAUDIT|FILTER|AUXILIARY)\)',data),'wrong ELF/loader role')
        # These are reviewed trusted products of the pinned official build; loader inspection
        # is offline, nonroot, no test selector, no account, clean environment. Run both runner
        # and DSO: test discovery can dlopen the latter rather than list it in runner DT_NEEDED.
        info=subprocess.check_output([ld,'--list',f],env=clean,text=True,stderr=subprocess.STDOUT,timeout=18)
        v.need('not found' not in info and len(info)<150000,'unresolved loader entry')
        for line in info.splitlines():
            if re.fullmatch(r'\s*linux-vdso\.so\.1 \(0x[0-9a-f]+\)',line):continue
            m=re.fullmatch(r'\s*(?:[^\s]+ => )?(/[^\n]+) \(0x[0-9a-f]+\)',line)
            v.need(m,'unexpected loader output'); p=Path(m[1]).resolve(strict=True)
            if p.is_relative_to(root):v.need(p in expected,'unapproved checkout DSO: '+p.relative_to(root).as_posix())
            else:v.need(p.is_relative_to(lib) or p.is_relative_to(swiftroot/'usr/lib'),'unapproved runtime root')
            st=p.stat()
            if p not in seen:
                with p.open('rb') as stream: dig=hashlib.file_digest(stream,'sha256').hexdigest()
                seen[p]={'bytes':st.st_size,'sha256':dig}
            lines.append([f.name,p.name,seen[p]['sha256']])
    return {'manifest':reviewed,'paths':sorted(lines),'core':[str(p) for p in core]}
