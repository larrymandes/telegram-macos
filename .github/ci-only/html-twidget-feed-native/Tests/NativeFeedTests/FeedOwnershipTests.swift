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
