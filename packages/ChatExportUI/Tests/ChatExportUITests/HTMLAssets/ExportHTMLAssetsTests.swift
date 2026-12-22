import Foundation
import XCTest
@testable import ChatExportUI

final class ExportHTMLAssetsTests: XCTestCase {
    func testPackedThemeWritesTheSameAssetsAsSixDigitRGB() throws {
        let packed = ExportThemeColors(
            background: 0xff000001, text: 0x80abcdef, secondaryText: 0x00123456, accent: 0x7f00aa09,
            link: 0xff010203, surface: 0xffffffff, border: 0x80000000
        )
        let rgb = ExportThemeColors(
            background: "#000001", text: "#abcdef", secondaryText: "#123456", accent: "#00aa09",
            link: "#010203", surface: "#ffffff", border: "#000000"
        )
        let root = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        defer { try? FileManager.default.removeItem(at: root) }
        let expected = root.appendingPathComponent("rgb")
        let actual = root.appendingPathComponent("argb")
        try ExportHTMLAssets.write(to: expected, colors: rgb)
        try ExportHTMLAssets.write(to: actual, colors: packed)
        for path in ["css/style.css", "js/script.js"] {
            let original = try Data(contentsOf: expected.appendingPathComponent(path))
            XCTAssertFalse(original.isEmpty)
            XCTAssertEqual(try Data(contentsOf: actual.appendingPathComponent(path)), original, path)
        }
    }
}
