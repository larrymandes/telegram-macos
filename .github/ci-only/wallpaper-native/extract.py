from pathlib import Path
import hashlib,subprocess,sys
job=Path(sys.argv[1]);base="48993615895b9400fbc76374ed1079e27ef2fffb"
p="packages/TelegramMedia/Sources/WallpaperMedia/WallpaperCache.swift"
old=subprocess.check_output(["git","show",base+":"+p]).decode()
assert hashlib.sha1(b"blob "+str(len(old.encode())).encode()+b"\0"+old.encode()).hexdigest()=="0ede79eeb5f320f4ee3760f707b4a8955148bd7f"
new=Path(p).read_text()
def block(s,first,after):
    assert s.count(first)==1,(first,s.count(first))
    i=s.index(first);end=s.index(after,i)
    return s[i:end]
ref=block(old,"func imageWithEightBitChannels(", "func imageChannelDepth(")
out=job/"Tests/WallpaperNativeTests"
(out/"Original.swift").write_text("import CoreGraphics\nimport Colors\nimport PlatformServices\n"+ref+
    "func reference8(_ image:CGImage)->CGImage? {imageWithEightBitChannels(image)}\nfunc referenceDark(_ image:CGImage,intensity:CGFloat,isPattern:Bool)->CGImage? { darkWallpaperImage(image,intensity:intensity,isPattern:isPattern) }\n")
rewrite=block(new,"func imageChannelDepth(atPath path:", "@discardableResult\npublic func migrateWallpapers")
dark=block(new,"            let intensity = CGFloat(", "\n        }\n")
assert "quality: 0.7" in dark and "preservingColorProfile: true" in dark
(out/"Current.swift").write_text("import CoreGraphics\nimport Foundation\nimport ImageIO\nimport PlatformMac\nimport PlatformServices\nimport WallpaperCacheCore\n"+rewrite+
    "func candidateDark(_ cg:CGImage,percent:Int,pattern:Bool)->Data? {\n"
    +"    let settings = (intensity:Optional(Int32(percent)),colors:pattern ? [0,1] : [0])\n"
    +"    guard var image=Platform.current.image(cg) else{return nil}\n"+dark+"\n}\n")
for label,s in [("original render methods",ref),("candidate exact rewrite and metadata",rewrite),("candidate exact dark decision",dark)]:
    print(label,hashlib.sha256(s.encode()).hexdigest())

# Exercise the official combined compressor/thumbnail regression byte-for-byte, not a local clone.
testPath="packages/PlatformMac/Tests/PlatformMacTests/MacImageEncodingTests.swift"
referenceTests=subprocess.check_output(["git","show",base+":"+testPath]).decode()
candidateTests=Path(testPath).read_text()
m="    func testTheInstalledCompressorIsAskedFirstAndImageIOEncodesTheRest()"
n="    func testPngDataEncodesCGImageAndRejectsOtherObjects()"
up=block(referenceTests,m,n);merged=block(candidateTests,m,n)
assert up==merged and "jpegThumbnail(image, maximumPixelSize: 4" in merged and "[4, 2]" in merged
print("official unchanged compressor and thumbnail test",hashlib.sha256(merged.encode()).hexdigest())
