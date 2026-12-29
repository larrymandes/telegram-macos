#!/usr/bin/env python3
"""INERT PRIVATE QA DRIVER. Not dispatched; only run after review in a new loopback-only
network namespace, fresh D-Bus/Xvfb and exact pinned disposable host build."""
import integrity as q
import argparse, hashlib, json, os, pathlib, re, stat, struct, subprocess, tempfile, time, zlib

def checked(argv, **kw):
    return subprocess.check_output(argv, stderr=subprocess.STDOUT, **kw).decode().removesuffix("\n")

def atomic_text(path, data):
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("x", encoding="utf-8") as f:
        f.write(data)
    tmp.replace(path)

def png_verify(path, width, height):
    blob=path.read_bytes()
    if not blob.startswith(b"\x89PNG\r\n\x1a\n"):
        raise RuntimeError("native capture is not PNG")
    p, ended, image_data = 8, False, False
    while p+12 <= len(blob):
        n=struct.unpack_from(">I",blob,p)[0]
        if p+12+n>len(blob): raise RuntimeError("PNG chunk truncated")
        tag=blob[p+4:p+8]; data=blob[p+8:p+8+n]
        if zlib.crc32(tag+data) != struct.unpack_from(">I",blob,p+8+n)[0]:
            raise RuntimeError("PNG chunk CRC")
        if p==8 and (tag!=b"IHDR" or struct.unpack_from(">II",data)!=(width,height)):
            raise RuntimeError("wrong PNG IHDR")
        if tag==b"IDAT": image_data=True
        p+=12+n
        if tag==b"IEND": ended=True; break
    if not ended or not image_data or p!=len(blob): raise RuntimeError("PNG malformed")

def windows(pid,width,env,previous=None):
    raw=checked(["xdotool","search","--onlyvisible","--pid",str(pid)],env=env)
    rows=[]
    for wid in raw.splitlines():
        if not re.fullmatch(r"[1-9][0-9]*",wid): raise ValueError("invalid WID from X11")
        g=checked(["xdotool","getwindowgeometry","--shell",wid],env=env)
        fields=dict(line.split("=",1) for line in g.splitlines() if "=" in line)
        rows.append((wid,checked(["xdotool","getwindowname",wid],env=env),
                     checked(["xdotool","getwindowpid",wid],env=env),fields.get("WIDTH"),fields.get("HEIGHT")))
    return q.window_match(rows,pid,width,previous)

def main():
    a = argparse.ArgumentParser()
    a.add_argument("--manifest", required=True, type=pathlib.Path)
    a.add_argument("--sha256", required=True)
    a.add_argument("--mode", choices=["hoursAbsent","savedOutsideNoHours","longSelected"], required=True)
    a.add_argument("--kind", choices=["away","greetings"], required=True)
    a.add_argument("--theme", choices=["day","night"], required=True)
    a.add_argument("--width", choices=[780,1200], type=int, required=True)
    o = a.parse_args()
    if o.mode != "longSelected" and o.kind != "away":
        raise SystemExit("hours test must open Away")
    overlay_sha=q.blob(pathlib.Path(__file__).with_name("BusinessShortcutFixtureQA.swift"))
    m=q.verified(o.manifest,o.sha256,overlay_sha)
    exe=pathlib.Path(m["products"])/q.RUNNER
    if os.geteuid()==0: raise SystemExit("refuse root")
    links = [line.split(":")[0].strip() for line in pathlib.Path("/proc/self/net/dev").read_text().splitlines()[2:]]
    if links != ["lo"] or not os.environ.get("DISPLAY") or not os.environ.get("DBUS_SESSION_BUS_ADDRESS"):
        raise SystemExit("refuse: requires independently isolated loopback + fresh D-Bus and Xvfb")
    os.umask(0o077)
    root = pathlib.Path(tempfile.mkdtemp(prefix="tg-biz-native-")).resolve()
    for part in ["home","home/cache","home/config","home/data","home/runtime","tmp","proof","sample"]:
        (root/part).mkdir(mode=0o700)
    env = {k: os.environ[k] for k in ("PATH","DISPLAY","XAUTHORITY","DBUS_SESSION_BUS_ADDRESS") if k in os.environ}
    env.update(HOME=str(root/"home"), XDG_CONFIG_HOME=str(root/"home/config"), XDG_DATA_HOME=str(root/"home/data"), XDG_CACHE_HOME=str(root/"home/cache"), XDG_RUNTIME_DIR=str(root/"home/runtime"), TMPDIR=str(root/"tmp"), LANG="C.UTF-8", LC_ALL="C.UTF-8", XDG_SESSION_TYPE="x11", GPUI_RENDERER="cpu", TG_BIZSHORTCUT_QA_NATIVE="1", TG_BIZSHORTCUT_QA_SANDBOX=str(root), TG_BIZSHORTCUT_QA_MODE=o.mode, TG_BIZSHORTCUT_QA_KIND=o.kind, TG_BIZSHORTCUT_QA_THEME=o.theme, TG_BIZSHORTCUT_QA_WIDTH=str(o.width))
    proof = root/"proof"
    phases = ["selected"] if o.mode == "longSelected" else ["initial","present","nil-again"]
    test = q.SELECTOR
    timeline = []
    # Exact test selector matches the repository's existing runAlone XCTest pattern.
    # No shell, external services, upload, old account path or arbitrary environment forwarded.
    with (root/"test-private.log").open("xb") as log:
        proc = subprocess.Popen([str(exe),test], cwd=exe.parent, env=env, stdout=log, stderr=subprocess.STDOUT)
        started = time.monotonic()
        try:
            for phase in phases:
                marker = proof/(phase+".ready.json")
                limit = time.monotonic()+240
                while not marker.is_file():
                    if proc.poll() is not None or time.monotonic() > limit:
                        raise RuntimeError(f"missing phase {phase}; inspect local log")
                    time.sleep(.10)
                data = json.loads(marker.read_text())
                expected = dict(pid=proc.pid,mode=o.mode,phase=phase,kind=o.kind,theme=o.theme,width=o.width)
                if any(data.get(k)!=v for k,v in expected.items()) or not re.fullmatch(r"[a-fA-F0-9-]{36}",data.get("nonce","")) or data.get("currentPageConfirmed") is not True:
                    raise RuntimeError("phase/current-page identity mismatch")
                q.marker_geo(data)
                bound_ready=q.proc_check(m,proc.pid)
                preview_hash=None
                if o.mode=="longSelected":
                    label="AWAY" if o.kind=="away" else "GREETING"
                    clause="The studio is closed; leave a note for the next working day. " if o.kind=="away" else "Welcome to the studio; tell us about the project you have in mind. "
                    full=f"QA {label} FIRST | "+clause*15+f"| QA {label} LAST #1"
                    if (data.get("modelPreviewText"),data.get("elementPreviewText"),data.get("previewTextCharacters")) != (full,full,len(full)):
                        raise RuntimeError("selected model/element content mismatch")
                    preview_hash=hashlib.sha256(full.encode()).hexdigest()
                if phase != phases[0]:
                    if (data["windowIdentity"],data["pageIdentity"]) != (timeline[0]["window"],timeline[0]["page"]):
                        raise RuntimeError("app page or window replaced")
                # Find one *visible* actual client window owned by the test's PID, verify the
                # width/height (not a screenshot of a different window, shell, or desktop).
                original=timeline[0]["x11"] if timeline else None
                wid=windows(proc.pid,o.width,env,original)
                out=proof/(phase+"-native.png")
                subprocess.run(["import","-window",wid,str(out)],check=True,timeout=8,env=env)
                if checked(["identify","-format","%wx%h",str(out)],env=env)!=f"{o.width}x800" or out.stat().st_size<1000:
                    raise RuntimeError("invalid native PNG")
                png_verify(out,o.width,800)
                if proc.poll() is not None or windows(proc.pid,o.width,env,wid)!=wid:
                    raise RuntimeError("host/window replaced before capture")
                with out.open("rb") as f: shot_digest=hashlib.file_digest(f,"sha256").hexdigest()
                bound_capture=q.proc_check(m,proc.pid)
                timeline.append(dict(phase=phase,mapped_ready=bound_ready,mapped_capture=bound_capture,title=q.TITLE,window=data["windowIdentity"],page=data["pageIdentity"],x11=wid,png_sha256=shot_digest,selected_text_sha256=preview_hash,elapsed_s=round(time.monotonic()-started,3),capture_ack_monotonic_ns=time.monotonic_ns()))
                atomic_text(proof/(phase+".ack"),phase+":"+data["nonce"])
            status=proc.wait(timeout=45)
            if status!=0 or (proof/"native-complete.txt").read_text()!="complete\n":
                raise RuntimeError("native specimen failed or did not complete")
            # An XCTest selector that executed 0 tests or a skipped test must never pass.
            text=(root/"test-private.log").read_text(errors="replace")
            q.passed(text)
            q.verified(o.manifest,o.sha256,overlay_sha)
            atomic_text(proof/"driver-observations.json",json.dumps(dict(selector=test,manifest_sha256=o.sha256,runner=m["staged"][q.RUNNER],test_module=m["staged"][q.DSO],elapsed_only_not_benchmark=True,phases=timeline),indent=2))
        finally:
            if proc.poll() is None:
                proc.terminate()
                try: proc.wait(timeout=5)
                except subprocess.TimeoutExpired: proc.kill(); proc.wait()
            # Do not destroy proof or upload the synthetic profile/home/log. Reviewer chooses
            # only individually inspected evidence; this is a private local path.
            print(f"Private local sandbox: {root}",flush=True)
if __name__=="__main__":
    main()
