"""Independent build-tool witness. Usage: python native_cache_probe.py CHECKOUT --expect stock|fixed."""
import argparse
import contextlib
import io
import os
import shutil
import subprocess as sp
import sys
import tempfile
import time
from pathlib import Path


def run(cmd, **kw):
    return sp.run(cmd, check=True, stdout=sp.PIPE, stderr=sp.PIPE, text=True, **kw)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('checkout', type=Path)
    parser.add_argument('--expect', choices=['stock', 'fixed'], required=True)
    options = parser.parse_args()
    source = options.checkout.resolve()
    hosted = sys.platform == 'win32'
    with tempfile.TemporaryDirectory() as tmp:
        scratch = Path(tmp).resolve()
        fixture = scratch/'source'
        recipes = fixture/'core-xprojects/calls'
        recipes.mkdir(parents=True)
        for path in ('core-xprojects/stamp.py','core-xprojects/calls/calls_windows.py','core-xprojects/calls/calls.py', 'core-xprojects/openssl/OpenSSLEncryption/build.sh','core-xprojects/libopus/libopus/build.sh','core-xprojects/ffmpeg/ffmpeg/build.sh'):
            (fixture/path).parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(source/path,fixture/path)
        sys.path.insert(0,str(recipes))
        sys.dont_write_bytecode=True
        import calls
        import calls_windows
        for path in [*calls.ENGINE,*(fixture/p for p in calls.SUBMODULES),calls.IOS/'third-party/rnnoise',*(Path(str(p).format(version=calls.pinned(name)[0] if name in calls.PINS else '')) for name,p in calls.TREES.items())]:
            path.mkdir(parents=True,exist_ok=True)
            (path/'tiny.c').write_text('int test_source;\n',encoding='utf-8')
        # The disposable source tree has real local gitlinks, not an installed media stack.
        # If every Windows tool is present, the genuine check below stops at missing Opus.
        run(['git','init','-q',fixture])
        for path in calls.SUBMODULES:
            sub=fixture/path
            run(['git','init','-q',sub]);run(['git','-C',sub,'add','.'])
            run(['git','-C',sub,'-c','user.name=probe','-c','user.email=probe@example.invalid','commit','-qm','fixture dependency'])
            run(['git','-C',fixture,'config','-f','.gitmodules',f'submodule.{path}.path',path])
            run(['git','-C',fixture,'config','-f','.gitmodules',f'submodule.{path}.url',str(sub)])
            run(['git','-C',fixture,'config',f'submodule.{path}.url',str(sub)])
        run(['git','-C',fixture,'add','.'])
        run(['git','-C',fixture,'-c','user.name=probe','-c','user.email=probe@example.invalid','commit','-qm','fixture'])
        csource,psource=scratch/'media.c',scratch/'probe.c'
        csource.write_text('__declspec(dllexport) int fixture_media(void) { return 73; }\n');psource.write_text('__declspec(dllimport) int fixture_media(void); int entry(void) { return fixture_media() == 73 ? 0 : 4; }\n')
        out=scratch/'cache'; folder=out/'x64'; lib=folder/'lib'; lib.mkdir(parents=True)
        dll,imp=lib/'call_media.dll',lib/'call_media.lib'; exe=lib/'caller.exe'
        run(['clang','--target=x86_64-pc-windows-msvc','-c',csource,'-o',scratch/'media.obj']);run(['clang','--target=x86_64-pc-windows-msvc','-c',psource,'-o',scratch/'caller.obj']);run(['lld-link','/dll','/noentry','/nodefaultlib',scratch/'media.obj',f'/out:{dll}',f'/implib:{imp}'])
        link=['lld-link','/nodefaultlib','/subsystem:console','/entry:entry',scratch/'caller.obj',imp,f'/out:{exe}']
        run(link)
        if hosted: run([exe],timeout=10)
        exe.unlink()
        stamps=calls.digests(tuple(calls_windows.RECIPES),calls.own_files(calls_windows.LINUX_ONLY),'x64');assert len(stamps)==2 and all(stamps),stamps
        with contextlib.redirect_stdout(io.StringIO()): calls.finish(folder,'x64',time.monotonic(),stamps)
        env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1')
        cmd=[sys.executable,'-B',str(recipes/'calls_windows.py')]
        if not hosted:
            cmd=[sys.executable,'-B','-c',f'import sys;sys.path.insert(0,{str(recipes)!r});import calls_windows;sys.platform="win32";calls_windows.main()']
        cmd += [str(out),'--arch','x64','--jobs','1']
        def cli(case,missing=False):
            reply=sp.run(cmd,env=env,capture_output=True,text=True,timeout=30)
            expected=int(missing and options.expect=='fixed')
            assert reply.returncode==expected,(case,reply.returncode,reply.stdout,reply.stderr)
            if expected:
                diagnostic = reply.stderr.strip().splitlines()[-1]
                allowed = (
                    'put the Swift for Windows toolchain on PATH before building',
                    'check out submodules/telegram-ios as core-xprojects/calls/README.md says',
                )
                if hosted:
                    assert diagnostic in allowed or (diagnostic.startswith('put ') and diagnostic.endswith(' on the PATH, see core-xprojects/calls/README.md')),diagnostic
                else:
                    assert 'install the Visual Studio Build Tools' in diagnostic,diagnostic
                print(f'  Native recipe reports: {diagnostic}')
            assert not (folder/'unfinished').exists()
            print(f'{case}: CLI rc={reply.returncode}'+(' (preflight as expected)' if expected else ''))
        cli('complete');
        for artifact,desc in ((dll,'runtime DLL'),(imp,'import library')):
            blob=artifact.read_bytes(); artifact.unlink(); cli('deleted '+desc,True)
            if artifact==imp:
                broken=sp.run(link,capture_output=True,text=True);assert broken.returncode!=0 and 'call_media.lib' in broken.stderr,broken
                print(f'caller link without import library: rc={broken.returncode}')
            else:
                try: shutil.copy2(dll,scratch/'staged.dll');raise AssertionError('staged missing DLL')
                except FileNotFoundError: pass
            assert (folder/'stamp').read_text().split()==list(stamps)
            artifact.write_bytes(blob);cli('restored '+desc)
        run(link)
        if hosted: run([exe],timeout=10)
        (folder/'stamp').unlink()
        cli('complete unmanaged cache')
        blob=imp.read_bytes(); imp.unlink()
        cli('incomplete unmanaged cache',True)
        assert (folder/'SHA256SUMS').is_file() and dll.read_bytes()[:2]==b'MZ' and not (folder/'stamp').exists()
        imp.write_bytes(blob)
        print('native Windows PE caller executed twice' if hosted else 'PE caller linked twice on Linux; did not run Windows code')
        print('Unmodified builder entrypoint' if hosted else 'Linux selected win32 after module import; not native Windows proof')

if __name__=='__main__':main()
