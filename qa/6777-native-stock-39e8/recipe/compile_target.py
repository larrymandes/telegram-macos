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
def main(root,engine,progress):
    # Private marker only. Save an offset so earlier subprocess output cannot
    # masquerade as an error from the Swift build call.
    def mark(phase):
        sys.stdout.flush()
        progress.write_bytes((phase + " " + str(os.fstat(1).st_size) + "\n").encode("ascii"))
    mark('source-guard')
    need(githash((root/'packages/TelegramHost/build.py').read_bytes())=='25f3c1188ea014db48117d984d74765b726e3ad1','changed build.py')
    mark('platform-guard')
    need(platform.system()=='Linux' and platform.machine()=='x86_64' and len(os.sched_getaffinity(0))==2,'platform/affinity')
    mark('environment-guard')
    banned=('LOOM_PORTABLE','TELEGRAM_ENGINE','TELEGRAM_RUST_STANDALONE','CARGO_BUILD_TARGET','CLIENT_NATIVE_LIBRARY','LOOM_HOST_LIBRARY','LD_PRELOAD','LD_LIBRARY_PATH','TG_BIZSHORTCUT_QA_NATIVE','TG_BIZSHORTCUT_QA_HEADLESS')
    need(not any(k in os.environ for k in banned),'nondefault native environment')
    mark('official-import')
    sp=importlib.util.spec_from_file_location('fixture_official_build',root/'packages/TelegramHost/build.py')
    b=importlib.util.module_from_spec(sp);sp.loader.exec_module(b)
    mark('stock-products')
    scratch=b.PACKAGE/'.build'; cfg='debug'; info=b.app_information(b.PACKAGE,'Debug')
    out=scratch/'out/Products/Debug-linux-x86_64'
    need(out==out.resolve(strict=True) and (out/'Telegram').is_file() and (out/'Info.plist').is_file(),'first build missing')
    mark('native-dependencies')
    native=b.engine_library(engine,2); window=b.window_library(2)
    mark('build-variables')
    folders=b.variables(engine,window,native)
    flags=['--manifest-cache','none','--configuration',cfg,'--jobs',2,'-Xswiftc','-D'+info['SOURCE'],
           '-Xswiftc','-use-ld=lld','-Xlinker','-z','-Xlinker','nostart-stop-gc','-Xlinker','-lfreetype','-Xlinker','-lfontconfig']
    mark('swift-build-tests')
    with b.short_folder(scratch) as short: b.build_app('swift','build','--build-tests',*short,*flags,**folders)
    mark('products-path')
    need(b.products(cfg,'--scratch-path',scratch,**folders)==out,'unexpected products path')
    mark('helpers')
    b.build_helpers(out,2,scratch/'helpers',libraries=b.MEDIA_LIBRARIES, window=None)
    mark('resources')
    b.run(sys.executable,'-I',b.OFFICIAL_SKINS.with_name('pack.py'),'--official',cwd=root)
    b.copy_data(root,'Telegram-Mac/en.lproj/*',out)
    b.place_resources(window,native,out); b.build_webkit(out,2); b.copy_zoneinfo(out); b.copy_plane(out)
    (out/'Info.plist').write_bytes(b.plistlib.dumps(info))
    mark('product-check')
    need(all((out/n).is_file() for n in ('TelegramTests-test-runner','TelegramTests.so','Telegram','Info.plist')),'missing native product')
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('checkout',type=Path);a.add_argument('engine',type=Path);a.add_argument('private_progress',type=Path)
    p=a.parse_args();main(p.checkout.resolve(strict=True),p.engine.resolve(strict=True),p.private_progress)
