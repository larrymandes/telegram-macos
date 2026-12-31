"""Generate a private manifest for independent review; this is not native execution."""
import argparse, json, os, subprocess
from pathlib import Path
import integrity as q

def git(root,*argv):
    return subprocess.check_output(["git","-C",str(root),*argv],text=True).strip()

def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument("--checkout",type=Path,required=True)
    a.add_argument("--side",choices=q.TREES,required=True)
    a.add_argument("--mapped-extra",type=Path,action="append",default=[])
    a.add_argument("--other-checkout",type=Path,action="append",default=[])
    a.add_argument("--out",type=Path,required=True)
    o=a.parse_args(); root=q.canonical_dir(o.checkout)
    q.insist(git(root,"rev-parse","HEAD")==q.SOURCE and git(root,"write-tree")==q.TREES[o.side],"wrong app commit/index tree")
    q.insist(not git(root,"diff","--name-only","--ignore-submodules=all"),"non-indexed tracked changes")
    q.insist(git(root/"packages/Loom","rev-parse","HEAD")==q.LOOM and not git(root/"packages/Loom","status","--porcelain","--untracked-files=no","--ignore-submodules=all"),"wrong/dirty Loom pin")
    q.insist(not git(root,"ls-files","--",str(q.OVERLAY)),"fixture must be untracked")
    m=q.spec(root,o.side,o.mapped_extra,o.other_checkout,q.blob(Path(__file__).with_name("BusinessShortcutFixtureQA.swift")))
    os.umask(0o077)
    q.insist(not o.out.resolve().is_relative_to(root),"write manifest outside checkout")
    with o.out.open("x") as f: json.dump(m,f,sort_keys=True,indent=2); f.write("\n")
    print("Inspect separately before recording trusted SHA-256:",q.blob(o.out))
if __name__=="__main__": main()
