from pathlib import Path
import hashlib,sys
source=Path("packages/MediaDecodeXPC/Sources/MediaDecodeFFmpeg/MediaDecodeFFmpeg.c").read_bytes()
assert hashlib.sha1(b"blob "+str(len(source)).encode()+b"\0"+source).hexdigest()=="dc75074b752d1d30478450601ecf80a68ee4347f"
s=source.decode().split("static AVFrame *planar_frame_for_420(",1)[1].split("\n}\n",1)[0].splitlines()
a=next(i for i,v in enumerate(s) if v=="    for (int plane = 1; plane <= 2; plane++) {")
b=next(i for i in range(a+1,len(s)) if s[i]=="    }")
block="\n".join(s[a:b+1])+"\n"
assert block.count("vImageScale_Planar8(&source, &destination, NULL, kvImageDoNotTile)")==1
Path(sys.argv[1]).write_text(block)
print("Pinned production U/V loop sha256:",hashlib.sha256(block.encode()).hexdigest())
