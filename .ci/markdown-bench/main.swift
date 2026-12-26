import Foundation
import Dispatch
#if os(Windows)
import WinSDK
#else
import Glibc
#endif
struct Stamp: Codable, Equatable {
    let key: String, placeholder: String, latex: String, mode: String
}
struct ResultStamp: Codable, Equatable {
    let text: String, formulas: [Stamp]
}
struct Snapshot: Codable {
    let name: String, result: ResultStamp?
}
enum Expect { case value(ResultStamp), rejected, parityOnly }
struct Fixture { let name: String; let bytes: Data; let expect: Expect }
func fixture(_ name: String, _ text: String, _ expect: Expect) -> Fixture {
    Fixture(name: name, bytes: Data(text.utf8), expect: expect)
}
func stamp(_ i: Int, _ latex: String, _ mode: String) -> Stamp {
    let key = "TGMDMATH\(i)TGMD"
    return Stamp(key: key, placeholder: key, latex: latex, mode: mode)
}
struct Builder {
    var input = "", output = "", formulas: [Stamp] = []
    mutating func line(_ raw: String, _ latex: String? = nil, _ mode: String = "inline") {
        input += raw + "\n"
        if let latex {
            let value = stamp(formulas.count, latex, mode)
            formulas.append(value)
            output += value.key + "\n"
        } else { output += raw + "\n" }
    }
    func make(_ name: String) -> Fixture {
        fixture(name, input, .value(.init(text: output, formulas: formulas.sorted { $0.key < $1.key })))
    }
}
func repeatText(_ s: String, _ n: Int) -> String { String(repeating: s, count: n) }
func inline(_ s: String) -> String { "\\(" + s + "\\)" }
func block(_ s: String) -> String { "\\[" + s + "\\]" }
func knownFixtures() -> [Fixture] {
    let plain = repeatText("A plain paragraph; nothing here.\n", 4000)
    let fenced = repeatText("~~~\n" + inline("literal") + "\n~~~\n\n", 900)
    var mixed = Builder(), count = Builder(), budget = Builder(), lengths = Builder()
    mixed.line(inline(" a "), " a ")
    mixed.line(block(" b "), "b", "block")
    mixed.line(inline(" "))
    mixed.line(inline(repeatText("😀", 129)))
    mixed.line(inline(repeatText("😀", 128)), repeatText("😀", 128))
    mixed.line(block(repeatText("a", 4097)))
    mixed.line(inline("z"), "z")
    for _ in 0..<100 { count.line(inline("x"), "x"); count.line(block("y"), "y", "block") }
    count.line(inline("too many")); count.line(block("too many"))
    for _ in 0..<4 { budget.line(block(repeatText("a", 4096)), repeatText("a", 4096), "block") }
    for _ in 0..<7 { budget.line(inline(repeatText("b", 256)), repeatText("b", 256)) }
    let tail = repeatText("😀", 911) + "c"
    budget.line(block(tail), tail, "block")
    budget.line(inline("yy")); budget.line(inline("z"), "z"); budget.line(block("w"))
    lengths.line(inline(repeatText("a", 257)))
    lengths.line(inline(repeatText("a", 256)), repeatText("a", 256))
    lengths.line(block(repeatText("b", 4097)))
    lengths.line(block(repeatText("b", 4096)), repeatText("b", 4096), "block")
    return [
        fixture("plain", plain, .value(.init(text: plain, formulas: []))),
        fixture("fenced", fenced, .value(.init(text: fenced, formulas: []))),
        mixed.make("mixed"), lengths.make("lengths"), count.make("count200"), budget.make("budget20k"),
        fixture("unmatched", repeatText(repeatText("\\(", 300) + "\n", 150), .parityOnly),
        fixture("badLine", repeatText("a", 32769) + "\n" + inline("x"), .rejected),
        fixture("badDepth", repeatText("> ", 65) + inline("x"), .rejected)
    ]
}
func fuzzFixtures() -> [Fixture] {
    let parts = ["a", "😀", " ", "\\(", "\\)", "\\[", "\\]", "$", "$$", "~~~", String(repeating: "\u{60}", count: 3), "\\", "\n", "\r\n", "<div>", "</div>", "> ", "&amp;"]
    var state: UInt64 = 0x6a09e667f3bcc909
    func next() -> Int { state ^= state << 13; state ^= state >> 7; state ^= state << 17; return Int(state % UInt64(parts.count)) }
    return (0..<128).map { i in
        var source = ""
        for _ in 0..<(24 + i % 37) { source += parts[next()] }
        return fixture("fuzz\(i)", source, .parityOnly)
    }
}
func snapshot(_ f: Fixture) -> Snapshot {
    let value = markdownPreparedSource(data: f.bytes).map { p in
        ResultStamp(text: p.text, formulas: p.formulasByPlaceholder.map { key, d in
            Stamp(key: key, placeholder: d.placeholder, latex: d.latex, mode: d.mode == .inline ? "inline" : "block")
        }.sorted { $0.key < $1.key })
    }
    let encoder = JSONEncoder(); encoder.outputFormatting = [.sortedKeys]
    switch f.expect {
    case .value(let expected):
        guard let value else { fatalError("expected value: \(f.name)") }
        precondition((try! encoder.encode(value)) == (try! encoder.encode(expected)), "expected result mismatch: \(f.name)")
    case .rejected: precondition(value == nil, "expected rejection: \(f.name)")
    case .parityOnly: break
    }
    return Snapshot(name: f.name, result: value)
}
@inline(never) func consume(_ f: Fixture) -> UInt64 {
    guard let r = markdownPreparedSource(data: f.bytes) else { return 1 }
    return UInt64(r.text.utf8.count) &* 1009 &+ UInt64(r.formulasByPlaceholder.count) &+ 2
}
func cpuNS() -> UInt64 {
    #if os(Windows)
    var creation = FILETIME(), exit = FILETIME(), kernel = FILETIME(), user = FILETIME()
    precondition(GetProcessTimes(GetCurrentProcess(), &creation, &exit, &kernel, &user))
    func units(_ t: FILETIME) -> UInt64 { (UInt64(t.dwHighDateTime) << 32) | UInt64(t.dwLowDateTime) }
    return (units(kernel) + units(user)) * 100
    #else
    var t = timespec(); precondition(clock_gettime(CLOCK_PROCESS_CPUTIME_ID, &t) == 0)
    return UInt64(t.tv_sec) * 1_000_000_000 + UInt64(t.tv_nsec)
    #endif
}
struct Sample: Codable { let name: String; let reps: Int; let wallNS: UInt64; let cpuNS: UInt64; let sink: UInt64 }
func sample(_ f: Fixture, _ n: Int) -> Sample {
    precondition(n > 0)
    let expected = consume(f)
    for _ in 0..<min(5, max(1, n / 10)) { precondition(consume(f) == expected) }
    let c = cpuNS(), w = DispatchTime.now().uptimeNanoseconds
    var sink: UInt64 = 0
    for _ in 0..<n { sink &+= consume(f) }
    let end = DispatchTime.now().uptimeNanoseconds, ce = cpuNS()
    precondition(sink == expected &* UInt64(n))
    return Sample(name: f.name, reps: n, wallNS: end - w, cpuNS: ce - c, sink: sink)
}
func emit<T: Encodable>(_ x: T) {
    let e = JSONEncoder(); e.outputFormatting = [.sortedKeys]
    FileHandle.standardOutput.write(try! e.encode(x))
}
let cases = knownFixtures()
let args = CommandLine.arguments
switch args.dropFirst().first {
case "verify": emit((cases + fuzzFixtures()).map(snapshot))
case "calibrate":
    var counts: [Int] = []
    for f in cases {
        var n = 1
        while true {
            let x = sample(f, n)
            if x.wallNS >= 640_000_000 && x.cpuNS >= 640_000_000 {
                FileHandle.standardError.write(Data("calibrated \(f.name): \(n) repetitions, wall \(x.wallNS) ns, cpu \(x.cpuNS) ns\n".utf8))
                counts.append(n)
                break
            }
            if n >= 8_388_608 {
                FileHandle.standardError.write(Data("calibration undersampled \(f.name): \(n) repetitions, wall \(x.wallNS) ns, cpu \(x.cpuNS) ns\n".utf8))
                fatalError("calibration undersampled")
            }
            n = min(n * 2, 8_388_608)
        }
    }
    emit(counts)
case "run":
    precondition(args.count == cases.count + 3)
    let offset = Int(args[2])!, counts = args.dropFirst(3).map { Int($0)! }
    emit((0..<cases.count).map { k in let i = (k + offset) % cases.count; return sample(cases[i], counts[i]) })
default: fatalError("verify | calibrate | run OFFSET COUNTS...")
}
