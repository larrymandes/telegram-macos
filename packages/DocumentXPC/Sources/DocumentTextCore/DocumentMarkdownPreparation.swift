import Foundation

public func markdownPreparedSource(data: Data) -> MarkdownPreparedSource? {
    guard data.count <= markdownSafetyLimits.maxFileSize,
          let decoded = markdownDecodedSourceText(data) else { return nil }
    let source = decoded.utf8.contains(0x0d) ? decoded.replacingOccurrences(of: "\r\n", with: "\n") : decoded
    guard let isFenced = markdownFencedLines(text: source, limits: markdownSafetyLimits) else { return nil }
    return markdownPreparedSource(text: source, limits: markdownSafetyLimits, isFenced: isFenced)
}

private let markdownVoidHTMLTags: Set<String> = [
    "area",
    "base",
    "br",
    "col",
    "embed",
    "hr",
    "img",
    "input",
    "link",
    "meta",
    "param",
    "source",
    "track",
    "wbr"
]

private let markdownVoidHTMLTagKeys: Set<UInt64> = Set(markdownVoidHTMLTags.map { tag in
    tag.utf8.reduce(0) { $0 << 8 | UInt64($1) }
})

private struct MarkdownSafetyLimits {
    let maxFileSize = 2_097_152
    let maxLineLength = 32_768
    let maxBlockquoteDepth = 64
    let maxListIndent = 96
    let maxRawHTMLTagCount = 8_000
    let maxRawHTMLNestingDepth = 64
    let maxFormulas = 200
    let maxFormulaSourceCharacters = 20_000
    let maxInlineFormulaLength = 256
    let maxBlockFormulaLength = 4_096
}

private let markdownSafetyLimits = MarkdownSafetyLimits()

public enum MarkdownFormulaMode {
    case inline
    case block
}

public struct MarkdownFormulaDescriptor {
    public let placeholder: String
    public let latex: String
    public let mode: MarkdownFormulaMode
}

public struct MarkdownPreparedSource {
    public let text: String
    public let formulasByPlaceholder: [String: MarkdownFormulaDescriptor]
}

private func markdownDecodedSourceText(_ data: Data) -> String? {
    if let text = String(data: data, encoding: .utf8) {
        return text
    }
    if data.starts(with: [0xff, 0xfe]) {
        return String(data: data, encoding: .utf16LittleEndian)
    }
    if data.starts(with: [0xfe, 0xff]) {
        return String(data: data, encoding: .utf16BigEndian)
    }
    return nil
}

private func markdownFencedLines(text: String, limits: MarkdownSafetyLimits) -> [Bool]? {
    let bytes = Array(text.utf8)
    let count = bytes.count
    var budget = DocumentMarkdownBudget(bytes: count)
    var blocks = markdownMayHaveFence(bytes) ? DocumentMarkdownBlocks(limit: count) : nil
    var isFenced: [Bool] = []
    var htmlTagCount = 0
    var htmlDepth = 0
    var lineStart = 0

    while true {
        var lineEnd = lineStart
        var hasAngle = false
        while lineEnd < count {
            let b = bytes[lineEnd]
            if b == 0x0a, lineEnd == lineStart || bytes[lineEnd - 1] != 0x0d { break }
            if b == 0x3c { hasAngle = true }
            lineEnd += 1
        }

        if lineEnd - lineStart > limits.maxLineLength, markdownUTF16Length(bytes, lineStart ..< lineEnd) > limits.maxLineLength {
            return nil
        }

        var fencedStart: Int?
        do { fencedStart = try blocks?.addLine(bytes, lineStart ..< lineEnd, &budget) } catch { return nil }
        isFenced.append(fencedStart != nil)

        let markup = lineStart ..< (fencedStart ?? lineEnd)
        if let first = bytes[markup].first, first == 0x20 || first == 0x09 || first == 0x3e {
            let prefix = markdownLinePrefix(bytes, markup)
            if prefix.depth > limits.maxBlockquoteDepth || prefix.indent > limits.maxListIndent { return nil }
        }
        if hasAngle, fencedStart == nil {
            let line = String(decoding: bytes[markup], as: UTF8.self)
            if !markdownScanRawHTMLTags(in: line, limits: limits, tagCount: &htmlTagCount, depth: &htmlDepth) { return nil }
        }

        if lineEnd == count { return isFenced }
        lineStart = lineEnd + 1
    }
}

private func markdownMayHaveFence(_ bytes: [UInt8]) -> Bool {
    var run = 0
    var previous: UInt8 = 0
    for byte in bytes {
        run = byte == previous ? run + 1 : 1
        if run >= 3, byte == 0x60 || byte == 0x7e { return true }
        previous = byte
    }
    return false
}

private func markdownUTF16Length(_ bytes: [UInt8], _ range: Range<Int>) -> Int {
    var units = 0
    var i = range.lowerBound
    while i < range.upperBound {
        let b = bytes[i]
        if b < 0x80 { units += 1 } else if b >= 0xf0 { units += 2 } else if b >= 0xc0 { units += 1 }
        i += 1
    }
    return units
}

private func markdownLinePrefix(_ bytes: [UInt8], _ range: Range<Int>) -> (depth: Int, indent: Int) {
    var depth = 0, indent = 0
    for i in range {
        let byte = bytes[i]
        switch byte {
        case 0x20, 0x09:
            if depth == 0 { indent += byte == 0x20 ? 1 : 4 }
        case 0x3e:
            depth += 1
        default:
            if byte >= 0x80, i > range.lowerBound {
                let last = bytes[i - 1]
                let tail = String(decoding: bytes[(i - 1)..<range.upperBound], as: UTF8.self)
                if tail.first?.asciiValue != last {
                    if last == 0x3e {
                        depth -= 1
                    } else if depth == 0 {
                        indent -= last == 0x20 ? 1 : 4
                    }
                }
            }
            return (depth, indent)
        }
    }
    return (depth, indent)
}

private func markdownScanRawHTMLTags(in line: String, limits: MarkdownSafetyLimits, tagCount: inout Int, depth: inout Int) -> Bool {
    let units = Array(line.utf16)

    for tag in DocumentMarkdownScanner.rawTags(units) {
        tagCount += 1
        guard tagCount <= limits.maxRawHTMLTagCount else {
            return false
        }

        let open = tag.range.location
        let len = tag.range.length
        if len >= 2, units[open] == 60, units[open + 1] == 47 {
            depth = max(0, depth - 1)
        } else if !(len >= 2 && units[open + len - 2] == 47 && units[open + len - 1] == 62) {
            var isVoid = false
            let nameLen = tag.name.length
            if nameLen <= 6 {
                var key: UInt64 = 0
                for offset in 0 ..< nameLen {
                    let u = units[tag.name.location + offset]
                    key = key << 8 | UInt64(u | 32)
                }
                isVoid = markdownVoidHTMLTagKeys.contains(key)
            }
            if !isVoid {
                depth += 1
                guard depth <= limits.maxRawHTMLNestingDepth else {
                    return false
                }
            }
        }
    }

    return true
}

private func markdownPreparedSource(text: String, limits: MarkdownSafetyLimits, isFenced: [Bool]) -> MarkdownPreparedSource {
    guard DocumentMarkdownScanner.markdownContainsFormulaTrigger(text) else {
        return MarkdownPreparedSource(text: text, formulasByPlaceholder: [:])
    }

    let lines = markdownLinesPreservingEndings(text)
    var blockFormulas = DocumentMarkdownBlockFormulas(lines, isFenced: isFenced)

    var registry = MarkdownFormulaRegistry(limits: limits)
    var result = ""
    result.reserveCapacity(text.utf8.count)

    var lineIndex = 0
    while lineIndex < lines.count {
        let line = lines[lineIndex]

        if isFenced[lineIndex] || !DocumentMarkdownScanner.markdownContainsFormulaTrigger(line) {
            result.append(contentsOf: line)
            lineIndex += 1
            continue
        }

        if let replacement = registry.blockReplacement(
            in: &blockFormulas,
            at: lineIndex
        ) {
            result.append(contentsOf: replacement.replacement)
            lineIndex = replacement.nextLine
            continue
        }

        let processedLine = registry.replacingInlineFormulas(in: line)
        result.append(contentsOf: processedLine)
        lineIndex += 1
    }

    return MarkdownPreparedSource(text: result, formulasByPlaceholder: registry.formulasByPlaceholder)
}

private func markdownLinesPreservingEndings(_ text: String) -> [String] {
    guard !text.isEmpty else {
        return []
    }

    var result: [String] = []
    let utf8 = text.utf8
    var lineStart = utf8.startIndex
    var index = utf8.startIndex
    var previous: UInt8 = 0

    while index < utf8.endIndex {
        let byte = utf8[index]
        if byte == 0x0a, previous != 0x0d {
            let nextIndex = utf8.index(after: index)
            result.append(String(text[lineStart ..< nextIndex]))
            lineStart = nextIndex
            index = nextIndex
        } else {
            index = utf8.index(after: index)
        }
        previous = byte
    }

    if lineStart < utf8.endIndex {
        result.append(String(text[lineStart...]))
    }

    return result
}

private struct MarkdownFormulaRegistry {
    private let limits: MarkdownSafetyLimits
    private(set) var formulasByPlaceholder: [String: MarkdownFormulaDescriptor] = [:]
    private var totalFormulaCharacters = 0

    init(limits: MarkdownSafetyLimits) {
        self.limits = limits
    }

    private mutating func accept(
        _ latex: String,
        mode: MarkdownFormulaMode
    ) -> String? {
        let normalizedLatex = mode == .inline ? latex : latex.trimmingCharacters(in: .whitespacesAndNewlines)

        guard !normalizedLatex.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else {
            return nil
        }

        let latexLength = (normalizedLatex as NSString).length
        let maxLength = mode == .inline ? limits.maxInlineFormulaLength : limits.maxBlockFormulaLength
        guard latexLength <= maxLength else {
            return nil
        }
        guard formulasByPlaceholder.count < limits.maxFormulas else {
            return nil
        }
        guard totalFormulaCharacters + latexLength <= limits.maxFormulaSourceCharacters else {
            return nil
        }

        let placeholder = "TGMDMATH\(formulasByPlaceholder.count)TGMD"
        totalFormulaCharacters += latexLength
        formulasByPlaceholder[placeholder] = MarkdownFormulaDescriptor(placeholder: placeholder, latex: normalizedLatex, mode: mode)
        return placeholder
    }

    mutating func blockReplacement(
        in formulas: inout DocumentMarkdownBlockFormulas<[String]>,
        at index: Int
    ) -> (replacement: String, nextLine: Int)? {
        guard formulasByPlaceholder.count < limits.maxFormulas,
              let formula = formulas.match(at: index, maximumLength: min(limits.maxBlockFormulaLength, limits.maxFormulaSourceCharacters - totalFormulaCharacters)),
              let key = accept(formula.latex, mode: .block) else {
            return nil
        }
        return (formula.indentation + key + formula.ending, formula.nextLine)
    }

    mutating func replacingInlineFormulas(in line: String) -> String {
        let (content, ending) = DocumentMarkdownScanner.content(of: line)
        guard !content.isEmpty else {
            return line
        }
        return DocumentMarkdownScanner.replacingFormulas(in: content, maximumLength: limits.maxInlineFormulaLength) { latex in
            accept(latex, mode: .inline)
        } + ending
    }
}
