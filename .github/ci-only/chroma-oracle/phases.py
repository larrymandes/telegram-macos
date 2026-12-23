from pathlib import Path
import subprocess,sys,time
out=Path(sys.argv[1]); binary=sys.argv[2]; bad=False
for phase in sys.argv[3:]:
    f=out/(phase+".tsv"); limit=45 if phase.startswith("bench") else (45 if phase=="axis" else 25)
    print(f"START {phase} limit={limit}s",flush=True);start=time.monotonic()
    try:
        # Child stderr is inherited: last attempted shape remains visible in Actions.
        p=subprocess.run([binary,phase,str(f)],timeout=limit)
        status="success" if p.returncode==0 else f"failed rc={p.returncode}"
    except subprocess.TimeoutExpired:status=f"timed out ({limit}s)"
    with (out/"stages.txt").open("a") as summary:print(phase,status,round(time.monotonic()-start,3),file=summary)
    print(f"END {phase} {status}",flush=True)
    if status!="success":bad=True
    elif phase.startswith("bench"):print(f.read_text(),flush=True)
    else:
        for row in f.read_text().splitlines()[1:]:
            v=row.split("\t")
            if v[0] in ("444_17x13_p6_i0_a0_u","444_7x1_p10_i0_a0_u","422_1x7_p10_i0_a0_u"):
                print("Verified plane:",v[0],v[8],flush=True)
sys.exit(int(bad))
