#!/usr/bin/env python3
"""Private unrun Linux native test-link companion. No Swift code/build.py substitution.
Use after the ordinary full app build; its output is required below. The unmodified app
CLI '--test' also runs the entire suite so it is not the selected-target interface.
"""
import argparse,hashlib,importlib.util,os,platform,sys
from pathlib import Path
def need(test,msg):
    if not test: raise RuntimeError(msg)
def githash(b): return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def main(root,engine):
    need(githash((root/'packages/TelegramHost/build.py').read_bytes())=='df856c975b4c2571444f015b2d73d68fd6ea0ea7','changed build.py')
    need(platform.system()=='Linux' and platform.machine()=='x86_64' and len(os.sched_getaffinity(0))==2,'platform/affinity')
    banned=('LOOM_PORTABLE','TELEGRAM_ENGINE','TELEGRAM_RUST_STANDALONE','CARGO_BUILD_TARGET','CLIENT_NATIVE_LIBRARY','LOOM_HOST_LIBRARY','LD_PRELOAD','LD_LIBRARY_PATH','TG_BIZSHORTCUT_QA_NATIVE','TG_BIZSHORTCUT_QA_HEADLESS')
    need(not any(k in os.environ for k in banned),'nondefault native environment')
    sp=importlib.util.spec_from_file_location('fixture_official_build',root/'packages/TelegramHost/build.py')
    b=importlib.util.module_from_spec(sp);sp.loader.exec_module(b)
    scratch=b.PACKAGE/'.build'; cfg='debug'; info=b.app_information(b.PACKAGE,'Debug')
    out=scratch/'out/Products/Debug-linux-x86_64'
    need(out==out.resolve(strict=True) and (out/'Telegram').is_file() and (out/'Info.plist').is_file(),'first build missing')
    native=b.engine_library(engine,2); window=b.window_library(2)
    folders=b.variables(engine,window,native)
    flags=['--manifest-cache','none','--configuration',cfg,'--jobs',2,'-Xswiftc','-D'+info['SOURCE'],
           '-Xswiftc','-use-ld=lld','-Xlinker','-z','-Xlinker','nostart-stop-gc','-Xlinker','-lfreetype','-Xlinker','-lfontconfig']
    with b.short_folder(scratch) as short: b.build_app('swift','build','--build-tests',*short,*flags,**folders)
    need(b.products(cfg,'--scratch-path',scratch,**folders)==out,'unexpected products path')
    b.build_helpers(out,2,scratch/'helpers',libraries=b.MEDIA_LIBRARIES)
    b.run(sys.executable,'-I',b.OFFICIAL_SKINS.with_name('pack.py'),'--official',cwd=root)
    b.copy_data(root,'Telegram-Mac/en.lproj/*',out)
    b.place_resources(window,native,out); b.build_webkit(out,2); b.copy_zoneinfo(out); b.copy_plane(out)
    (out/'Info.plist').write_bytes(b.plistlib.dumps(info))
    need(all((out/n).is_file() for n in ('TelegramTests-test-runner','TelegramTests.so','Telegram','Info.plist')),'missing native product')
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('checkout',type=Path);a.add_argument('engine',type=Path)
    p=a.parse_args();main(p.checkout.resolve(strict=True),p.engine.resolve(strict=True))
