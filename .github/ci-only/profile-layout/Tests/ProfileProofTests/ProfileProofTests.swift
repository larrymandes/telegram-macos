import AppKit
import XCTest
import WidgetSandbox
import WidgetSandboxQuickJS

protocol GeometryDriving: AnyObject {
    init(_ bubble: WidgetBubble)
    func configureProfilePage(viewportHeight: CGFloat, safeArea: WidgetSafeArea, contentSafeArea: WidgetContentSafeArea)
    func setWidgetContentSafeArea(timestampSize: CGSize, overlays: Bool, rightToLeft: Bool)
}

final class ProfileProofTests: XCTestCase {
    @MainActor
    func testBaselineDisplaysTheOlderQueuedGeometry() async throws {
        try await check(BaselineGeometry.self, expectsStale: true)
    }

    @MainActor
    func testFixedWidgetDisplaysTheLatestProfileGeometry() async throws {
        try await check(CurrentGeometry.self, expectsStale: false)
    }

    @MainActor
    private func check<S: GeometryDriving>(_ type: S.Type, expectsStale: Bool) async throws {
        _ = NSApplication.shared
        registerQuickJSEngines()
        QuickJSBackend.default = .native
        QuickJSBackend.validatorDefault = .native
        let window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 390, height: 640),
                              styleMask: [.borderless], backing: .buffered, defer: false)
        window.isReleasedWhenClosed = false
        defer { window.close() }
        var options = WidgetHost.Options()
        options.context.surface = .profile
        options.engine = .native
        options.viewportHeight = 640
        let bubble = WidgetBubble(html: "<p>Profile geometry proof</p>", theme: WidgetTheme(), width: 390, options: options, feed: nil)
        let state = type.init(bubble)
        let host = try XCTUnwrap(bubble.ensureHost())
        defer { host.destroy() }
        let content = try XCTUnwrap(window.contentView)
        host.view.frame = content.bounds
        content.addSubview(host.view)
        window.orderFrontRegardless()
        XCTAssertTrue(host.view.window === window)
        XCTAssertTrue(host.rendererObject is RendererWebView)
        let end = Date().addingTimeInterval(30)
        while Date() < end && !host.diagnostics.rendered && host.diagnostics.dead == nil {
            try await Task.sleep(nanoseconds: 50_000_000)
        }
        XCTAssertNil(host.diagnostics.dead)
        guard host.diagnostics.rendered else { return XCTFail("No real renderer ACK: \(host.diagnostics)") }

        let queued = DispatchSemaphore(value: 0)
        DispatchQueue.global().async {
            state.configureProfilePage(viewportHeight: 700, safeArea: .init(top: 5), contentSafeArea: .init(top: 64))
            queued.signal()
        }
        guard queued.wait(timeout: .now()+5) == .success else { return XCTFail("Background update was not queued") }
        state.configureProfilePage(viewportHeight: 580, safeArea: .init(top: 32), contentSafeArea: .init(top: 12))
        state.setWidgetContentSafeArea(timestampSize: CGSize(width: 61, height: 16), overlays: true, rightToLeft: false)
        await withCheckedContinuation { (c: CheckedContinuation<Void, Never>) in
            DispatchQueue.main.async { c.resume() }
        }
        XCTAssertEqual(bubble.options.viewportHeight, expectsStale ? 700 : 580)
        XCTAssertEqual(bubble.options.safeArea, .init(top: expectsStale ? 5 : 32))
        XCTAssertEqual(bubble.options.contentSafeArea, expectsStale ? .init(top: 64) : .init(bottom: 24, cornerRight: 69))
        // SDK §2.19: a profile exposes no timestamp corners, even when the bubble stores one.
        let expected = expectsStale ? "1|700px|5px|64px|0px|0px" : "1|580px|32px|0px|24px|0px"
        let js = """
        (function() { var e=document.documentElement,s=getComputedStyle(e);
        var visible=Array.from(document.querySelectorAll('p')).some(function(p){return p.textContent.trim()==='Profile geometry proof' && p.getBoundingClientRect().height>0;});
        return [visible?'1':'0'].concat(['--tg-viewport-height','--tg-safe-area-inset-top',
        '--tg-content-safe-area-inset-top','--tg-content-safe-area-inset-bottom','--tg-content-safe-area-corner-right'
        ].map(function(k){return s.getPropertyValue(k).trim();})).join('|'); })()
        """
        var observed = ""
        let deadline = Date().addingTimeInterval(8)
        repeat {
            observed = await withCheckedContinuation { c in host.evaluateInRenderer(js) { c.resume(returning: $0) } }
            if observed == expected { break }
            try await Task.sleep(nanoseconds: 40_000_000)
        } while Date() < deadline
        print("Profile DOM \(type): \(observed)")
        XCTAssertTrue(host.view.window === window && bubble.host === host)
        XCTAssertNil(host.diagnostics.dead)
        XCTAssertEqual(observed, expected)
    }
}
