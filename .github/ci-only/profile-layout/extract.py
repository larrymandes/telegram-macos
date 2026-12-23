from pathlib import Path
import hashlib, subprocess, sys
base, job = sys.argv[1:]
f = "packages/HTMLBubbles/Sources/HTMLBubbles/HTMLBubbleState.swift"
lines = ["import AppKit", "import HTMLBubblePolicy", "import WidgetSandbox"]
for name, ref in [("BaselineGeometry", base), ("CurrentGeometry", "HEAD")]:
    src = subprocess.check_output(["git", "show", ref + ":" + f]).decode()
    def block(start, end):
        assert src.count(start) == src.count(end) == 1
        return src[src.index(start):src.index(end, src.index(start))]
    geometry = block("    private var currentContentSafeArea =", "    var widgetData: WidgetData")
    caches = block("    private struct TwidgetLayout {", "    private var remotePrepared:")
    lines += ["final class " + name + ": GeometryDriving {",
              "    private let lock = NSLock()", "    private var twidgetBubble: WidgetBubble?",
              "    init(_ bubble: WidgetBubble) { twidgetBubble = bubble; isProfilePage = true }",
              caches, geometry, "}"]
    print(f"{name} exact geometry block SHA256: {hashlib.sha256(geometry.encode()).hexdigest()}")
(Path(job)/"Tests/ProfileProofTests/ExtractedGeometry.swift").write_text("\n".join(lines)+"\n")
