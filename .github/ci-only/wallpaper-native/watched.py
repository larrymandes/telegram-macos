# CI-only: stream SwiftPM output, retain partial logs and stop a hung process group.
import datetime, os, signal, subprocess, sys, threading, time
timeout, path = int(sys.argv[1]), sys.argv[2]
start = time.monotonic()
with open(path, "w", buffering=1) as log:
    p = subprocess.Popen(sys.argv[3:], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         text=True, errors="replace", start_new_session=True, bufsize=1)
    def write(line):
        print(line, end="", flush=True)
        log.write(line)
    def relay():
        for line in p.stdout:
            write(line)
    t = threading.Thread(target=relay, daemon=True)
    t.start()
    while p.poll() is None:
        elapsed = time.monotonic() - start
        write("wallpaper proof heartbeat %s, %ds\n" % (datetime.datetime.now(datetime.timezone.utc).isoformat(), elapsed))
        if elapsed >= timeout:
            os.killpg(p.pid, signal.SIGTERM)
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                os.killpg(p.pid, signal.SIGKILL)
                p.wait()
            t.join(5)
            sys.exit(124)
        try:
            p.wait(timeout=min(25, max(1, timeout - elapsed)))
        except subprocess.TimeoutExpired:
            pass
    t.join(5)
    sys.exit(p.returncode)
