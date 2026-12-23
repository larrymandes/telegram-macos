import AppKit
import XCTest
import HTMLBubblePolicy
import PlatformMac
import PlatformServices

private final class Owner {}
private final class OwnedView: NSView {
    let owner = Owner()
}

final class FeedOwnershipTests: XCTestCase {
    func testFeedRectanglesMatchNativeCoreGraphics() {
        let cases: [CGRect] = [
            .zero, .null, .infinite,
            CGRect(x: 10, y: 120, width: 40, height: 100),
            CGRect(x: 10, y: 260, width: 40, height: -160),
            CGRect(x: 10, y: 260, width: -40, height: -160),
            CGRect(x: 10, y: 80, width: 0, height: 160),
            CGRect(x: 10, y: 80, width: 40, height: 0),
            CGRect(origin: CGPoint(x: CGFloat.infinity, y: 80), size: CGSize(width: 40, height: 160)),
            CGRect(origin: CGPoint(x: 10, y: CGFloat.infinity), size: CGSize(width: 40, height: 160)),
        ]
        for requested in cases {
            XCTAssertEqual(HTMLTwidgetFeedWindow.Rect(requested).isEmpty, requested.isEmpty,
                           "native empty classification for \(requested)")
            for viewport in cases {
                let expected = Double(max(0, viewport.minY - requested.minY, requested.maxY - viewport.maxY))
                let rows = HTMLTwidgetFeedWindow.rows(in: .init(requested), viewport: .init(viewport), count: 1) { actual in
                    XCTAssertTrue(actual == expected || (actual.isNaN && expected.isNaN),
                                  "native inset for \(requested), \(viewport): \(actual) vs \(expected)")
                    return NSRange(location: 0, length: 1)
                }
                XCTAssertEqual(rows, 0..<1)
            }
        }
    }

    @MainActor
    func testRealScrollAndPreviewViewOwnership() {
        _ = NSApplication.shared
        let index = HTMLFeedHistoryIndex()
        let outer = NSView(frame: NSRect(x: 0, y: 0, width: 420, height: 300))
        let scroller = NSScrollView(frame: outer.bounds)
        let document = NSView(frame: NSRect(x: 0, y: 0, width: 480, height: 390))
        let widget = NSView(frame: NSRect(x: 10, y: 10, width: 100, height: 50))
        outer.addSubview(scroller)
        scroller.documentView = document
        document.addSubview(widget)
        func lookup(_ host: PlatformHost, fallback: (PlatformHost) -> Owner? = { _ in nil }) -> Owner? {
            index.history(of: host, parent: { $0.parentHost }, owner: { ($0 as? OwnedView)?.owner },
                          isScrollBoundary: { $0 is PlatformScrollBoundary }, fallback: fallback)
        }
        let outerOwner = Owner(), localOwner = Owner(), fallbackOwner = Owner(), anchorOwner = Owner()
        index.anchor(outerOwner, at: outer)
        XCTAssertNil(lookup(widget), "crossed a real native scroll boundary")
        XCTAssertTrue(lookup(widget, fallback: { original in
            XCTAssertTrue((original as AnyObject) === widget, "fallback lost original host")
            return fallbackOwner
        }) === fallbackOwner)
        index.anchor(localOwner, at: scroller)
        XCTAssertTrue(lookup(widget) === localOwner, "missed boundary's own anchor")
        let nearer = OwnedView(frame: document.bounds)
        document.addSubview(nearer)
        widget.removeFromSuperview()
        nearer.addSubview(widget)
        index.anchor(anchorOwner, at: nearer)
        XCTAssertTrue(lookup(widget) === nearer.owner, "anchored grandparent defeated closer actual owner")
        let own = Owner()
        index.anchor(own, at: widget)
        XCTAssertTrue(lookup(widget) === own, "direct widget anchor lost")
        let orphan = NSView()
        weak var weakOwner: Owner?
        autoreleasepool {
            let short = Owner()
            weakOwner = short
            index.anchor(short, at: orphan)
            XCTAssertTrue(lookup(orphan) === short)
        }
        XCTAssertNil(weakOwner)
        XCTAssertNil(lookup(orphan))
    }
}
