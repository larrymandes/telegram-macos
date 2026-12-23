import CoreGraphics
import Foundation
import ImageIO
import PlatformMac
import PlatformServices
import XCTest

final class WallpaperNativeTests: XCTestCase {
    override func setUp() { super.setUp(); MacPlatform.install() }
    func testP3PNG16To8AndEightBitNoOp() throws {
        let cg16=try makeFixture(bits:16,mask:true)
        let png16=try encodeRef(cg16,"public.png")
        let (image16,inputType)=try decode(png16)
        try require(inputType=="public.png" && image16.bitsPerComponent==16,"16-bit source not genuine")
        let expected=try encodeRef(try un(reference8(image16),"baseline depth conversion"),"public.png")
        let observed=try un(candidateRewrite(png16),"production rewrite produced no output")
        let (left,_)=try decode(expected), (right,uti)=try decode(observed)
        try require(uti=="public.png" && right.bitsPerComponent==8,"rewrite type/depth")
        let actual=try compare(left,right,"PNG16 to PNG8")
        try require(Set(actual).count>50,"flat PNG fixture")
        let painted=try raw8(image16), baselineQuantization=try maxErr(painted,raw8(left)), actualQuantization=try maxErr(painted,actual)
        try require(actualQuantization<=baselineQuantization+1,"PNG quantization exceeds original by >1/channel")
        print("PNG16 display quantization original=\(baselineQuantization), candidate=\(actualQuantization)")
        try require(try candidateRewrite(observed)==nil,"8-bit rewrite should not run")
    }
    func testJPEGQualityAndP3Profile() throws {
        let im=try makeFixture()
        // The shipping app installs a compressor without a profile-preservation contract.
        // If that path wins for wallpaper this sentinel is not a JPEG and the test fails.
        let prev=MacPlatform.compressJPEG;defer{MacPlatform.compressJPEG=prev}
        var called=[Int32]();MacPlatform.compressJPEG={ _,quality in called.append(quality); return Data([0x42,0x24]) }
        let legacy=MacPlatform.makePlatformServices().jpegData(im,quality:0.75)
        try require(legacy==Data([0x42,0x24]) && called==[75],"legacy selector lost installed compressor")
        for level in [0,-55,55] {
            let percent=Double(abs(level))/100
            let reference=try un(referenceDark(im,intensity:CGFloat(percent),isPattern:false),"reference dark")
            let ref=try encodeRef(reference,"public.jpeg",0.7)
            let out=try un(candidateDark(im,percent:level,pattern:false),"candidate dark")
            let (left,refUTI)=try decode(ref);let (right,uti)=try decode(out)
            try require(refUTI=="public.jpeg" && uti==refUTI,"wrong UTI for basic dark")
            _=try compare(left,right,"JPEG "+String(level)+"%")
            let q=try quantization(ref), other=try quantization(encodeRef(reference,"public.jpeg",0.25)), actualQ=try quantization(out)
            try require(q != other && q == actualQ,"not the reference ImageIO quality .7 DQT")
            try require(out.range(of:Data("ICC_PROFILE\0".utf8)) != nil,"no JPEG APP2 ICC profile")
        }
        try require(called==[75],"profile-preserving wallpaper invoked legacy compressor")
    }
    func testP3PatternMaskOpacity() throws {
        let im=try makeFixture(mask:true);var alphas=[[UInt8]]()
        for level in [20,80] {
            let d=CGFloat(level)/100
            let ref=try encodeRef(try un(referenceDark(im,intensity:d,isPattern:true),"reference pattern"),"public.png",0.7)
            let out=try un(candidateDark(im,percent:level,pattern:true),"candidate pattern")
            let (left,_)=try decode(ref), (right,uti)=try decode(out)
            try require(uti=="public.png","mask is not a PNG");let raw=try compare(left,right,"mask "+String(level)+"%")
            let alpha=stride(from:3,to:raw.count,by:4).map{raw[$0]}
            try require(Set(alpha).count>6,"mask lost fractional alpha");alphas.append(alpha)
        }
        try require(try maxErr(alphas[0],alphas[1])>=60,"intensity had no effect on mask")
    }
    func testFloatingPointDarkRemainsTIFF() throws {
        let im=try makeFixture(bits:32,floating:true)
        try require(im.bitmapInfo.contains(.floatComponents),"not float source");try require(reference8(im)==nil,"reference quantized float")
        let ref=try encodeRef(im,"public.tiff",0.7),out=try un(candidateDark(im,percent:0,pattern:false),"candidate float")
        let (l,_)=try decode(ref), (r,uti)=try decode(out)
        try require(uti=="public.tiff" && l.bitmapInfo.contains(.floatComponents) && r.bitmapInfo.contains(.floatComponents),"float TIFF type/format")
        _=try compare(l,r,"TIFF float",requireP3:false)
        let x=try rawFloats(l), y=try rawFloats(r)
        try require(x.count==y.count && x.allSatisfy{$0.isFinite} && y.allSatisfy{$0.isFinite},"nonfinite float reference")
        let e=zip(x,y).map{abs($0.0-$0.1)}.max() ?? 0;try require(e<=0.00001,"float pixel delta");print("float RGBA delta \(e)")
    }
}
