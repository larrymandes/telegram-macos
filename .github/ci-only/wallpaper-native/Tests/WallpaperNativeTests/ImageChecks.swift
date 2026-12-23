import CoreGraphics
import Foundation
import ImageIO

struct ProofError: Error, CustomStringConvertible { let description: String; init(_ s: String){description=s} }
func require(_ v: Bool,_ m: String) throws { if !v { throw ProofError(m) } }
func un<T>(_ v:T?, _ m:String)throws -> T { guard let r=v else{throw ProofError(m)};return r }

let p3 = CGColorSpace(name: CGColorSpace.displayP3)!
func makeFixture(bits: Int=8, mask: Bool=false, floating: Bool=false) throws -> CGImage {
    let n=64, h=48, space=floating ? CGColorSpace(name:CGColorSpace.extendedLinearSRGB)! : p3
    var flags=CGImageAlphaInfo.premultipliedLast.rawValue
    if bits==16 { flags |= CGBitmapInfo.byteOrder16Little.rawValue }
    if floating { flags |= CGBitmapInfo.floatComponents.rawValue | CGBitmapInfo.byteOrder32Little.rawValue }
    let ctx=try un(CGContext(data:nil,width:n,height:h,bitsPerComponent:bits,bytesPerRow:0,space:space,bitmapInfo:flags),"make fixture context")
    ctx.setBlendMode(.copy)
    for x in 0..<n {
        let v=CGFloat(x)/CGFloat(n-1), alpha:CGFloat=mask ? v : 1
        for y in 0..<h {
            let f=CGFloat(y)/CGFloat(h-1)
            let channels:[CGFloat]=[floating ? 1.15*v : v, x<16 ? 0 : f, (x+y)%11==0 ? 1 : 0.27,alpha]
            ctx.setFillColor(try un(CGColor(colorSpace:space,components:channels),"source colors"))
            ctx.fill(CGRect(x:x,y:y,width:1,height:1))
        }
    }
    return try un(ctx.makeImage(),"source CGImage")
}
func encodeRef(_ image:CGImage,_ uti:String,_ quality:Float?=nil)throws -> Data {
    let bytes=NSMutableData()
    let dest=try un(CGImageDestinationCreateWithData(bytes as CFMutableData,uti as CFString,1,nil),"reference destination "+uti)
    if let q=quality {
        CGImageDestinationSetProperties(dest,[:] as CFDictionary)
        CGImageDestinationAddImage(dest,image,[kCGImageDestinationLossyCompressionQuality:NSNumber(value:q)] as CFDictionary)
    } else { CGImageDestinationAddImage(dest,image,nil) }
    try require(CGImageDestinationFinalize(dest),"finalize "+uti)
    return bytes as Data
}
func decode(_ bytes:Data)throws -> (CGImage,String) {
    let src=try un(CGImageSourceCreateWithData(bytes as CFData,nil),"source")
    let img=try un(CGImageSourceCreateImageAtIndex(src,0,[kCGImageSourceShouldAllowFloat:true] as CFDictionary),"decode")
    return (img,try un(CGImageSourceGetType(src),"type") as String)
}
func raw8(_ image:CGImage)throws -> [UInt8] {
    let width=image.width, height=image.height, stride=width*4
    let ctx=try un(CGContext(data:nil,width:width,height:height,bitsPerComponent:8,bytesPerRow:stride,space:p3,bitmapInfo:CGImageAlphaInfo.premultipliedLast.rawValue|CGBitmapInfo.byteOrder32Big.rawValue),"canonical P3")
    ctx.setBlendMode(.copy)
    ctx.draw(image,in:CGRect(x:0,y:0,width:width,height:height))
    return Array(UnsafeRawBufferPointer(start:try un(ctx.data,"bitmap storage"),count:stride*height))
}
func rawFloats(_ image:CGImage)throws -> [Float] {
    let w=image.width,h=image.height,cs=CGColorSpace(name:CGColorSpace.extendedLinearSRGB)!
    let ctx=try un(CGContext(data:nil,width:w,height:h,bitsPerComponent:32,bytesPerRow:w*16,space:cs,bitmapInfo:CGImageAlphaInfo.premultipliedLast.rawValue|CGBitmapInfo.floatComponents.rawValue|CGBitmapInfo.byteOrder32Little.rawValue),"float canvas")
    ctx.setBlendMode(.copy);ctx.draw(image,in:CGRect(x:0,y:0,width:w,height:h))
    return Array(UnsafeBufferPointer(start:try un(ctx.data,"float bytes").assumingMemoryBound(to:Float.self),count:w*h*4))
}
func maxErr(_ a:[UInt8],_ b:[UInt8])throws->Int {try require(a.count==b.count,"pixel count");return zip(a,b).map{abs(Int($0.0)-Int($0.1))}.max() ?? 0}
func compare(_ a:CGImage,_ b:CGImage,_ label:String, requireP3:Bool=true)throws -> [UInt8] {
    try require(a.width==b.width && a.height==b.height && a.bitsPerComponent==b.bitsPerComponent,label+" dimensions/depth")
    let ac=try un(a.colorSpace,label+" baseline space"),bc=try un(b.colorSpace,label+" candidate space")
    let ia=try un(ac.copyICCData(),label+" reference ICC") as Data, ib=try un(bc.copyICCData(),label+" candidate ICC") as Data
    try require(!ia.isEmpty && ia==ib,label+" ICC profiles differ")
    if requireP3 {
        let destination=try un(CGColorSpace(name:CGColorSpace.extendedLinearSRGB),"extended color reference")
        func primaries(_ space:CGColorSpace)throws -> [CGFloat] {
            var out=[CGFloat]()
            let inputs:[[CGFloat]]=[[1,0,0,1],[0,1,0,1],[0,0,1,1]]
            for input in inputs {
                let col=try un(CGColor(colorSpace:space,components:input),"profile primary")
                let conv=try un(col.converted(to:destination,intent:.relativeColorimetric,options:nil),"primary conversion")
                out += try un(conv.components,"PCS components")
            }
            return out
        }
        let expected=try primaries(p3), observed=try primaries(ac)
        try require(expected.count==observed.count && zip(expected,observed).allSatisfy{ abs($0.0-$0.1)<0.004 },label+" reference primaries are not Display P3")
    }
    let x=try raw8(a),y=try raw8(b),delta=try maxErr(x,y)
    try require(delta<=1,label+" decoded color difference "+String(delta))
    print("\(label): \(b.width)×\(b.height), \(b.bitsPerComponent)bpc, ICC \(ib.count) bytes, max P3 delta \(delta)")
    return y
}
// Parse only our ImageIO-created test JPEG's marker segments before its first scan.
func quantization(_ jpeg:Data)throws -> [[UInt8]] {
    let a=Array(jpeg);try require(a.count>4 && a[0]==255 && a[1]==216,"not a JPEG")
    var i=2, packets=[[UInt8]]()
    while i+1<a.count {
        try require(a[i]==255,"invalid marker boundary");while i<a.count && a[i]==255{i+=1}
        try require(i<a.count,"missing marker");let code=a[i];i+=1
        if code==0xda || code==0xd9{break}
        if code==0x01 || (0xd0...0xd7).contains(code){continue}
        try require(i+1<a.count,"missing segment size");let size=Int(a[i])*256+Int(a[i+1])
        try require(size>=2 && i+size<=a.count,"segment range")
        if code==0xdb{packets.append(Array(a[(i+2)..<(i+size)]))};i+=size
    }
    try require(!packets.isEmpty,"no JPEG quantization tables");return packets
}
