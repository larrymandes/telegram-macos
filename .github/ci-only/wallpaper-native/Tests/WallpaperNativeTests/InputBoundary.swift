import Foundation
import ImageIO
import PlatformServices
// Test-only fixtures own their filesystem and use ImageIO solely on locally generated input.
// Production ImageDecodeXPC isolation and Postbox are outside this executable.
enum MediaBoxContent {
    static func read(path:String)->Data? {try? Data(contentsOf:URL(fileURLWithPath:path))}
    static func read(path:String,offset:Int,count:Int)->Data? {read(path:path).map { Data($0.dropFirst(offset).prefix(count)) }}
    static func write(_ data:Data,to path:String)->Bool {do{try data.write(to:URL(fileURLWithPath:path));return true}catch{return false}}
}
func isolatedImageChannelDepth(data:Data)->Int? {
    guard let s=CGImageSourceCreateWithData(data as CFData,nil), let props=CGImageSourceCopyPropertiesAtIndex(s,0,nil) as? [CFString:Any] else{return nil}
    return props[kCGImagePropertyDepth] as? Int
}
func isolatedPlatformImage(data:Data,preservingSourceColorSpace:Bool)->PlatformImage? {
    guard preservingSourceColorSpace, let (input,_)=try? decode(data) else{return nil}
    return Platform.current.image(input)
}
func candidateRewrite(_ input:Data)throws ->Data? {
    let path=FileManager.default.temporaryDirectory.appendingPathComponent("wallpaper-oracle-"+UUID().uuidString+".png")
    defer{try? FileManager.default.removeItem(at:path)}
    try input.write(to:path);let rewritten=rewritePNGWithEightBitChannels(atPath:path.path),actual=try Data(contentsOf:path)
    if !rewritten {try require(input==actual,"no-op mutated file bytes");return nil}
    return actual
}
