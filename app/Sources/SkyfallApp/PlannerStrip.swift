import AppKit
import SwiftUI

enum TalkIndicator {
    static func visible(holding: Bool, listening: Bool, live: Bool, expanded: Bool) -> Bool {
        holding && listening && !live && !expanded
    }

    @MainActor static func panel() -> NSPanel {
        let panel = NSPanel(contentRect: NSRect(x: 0, y: 0, width: 36, height: 30),
                            styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: false)
        panel.isOpaque = false
        panel.backgroundColor = .clear
        panel.level = .statusBar
        panel.hidesOnDeactivate = false
        panel.ignoresMouseEvents = true
        panel.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .ignoresCycle]
        panel.contentView = NSHostingView(rootView: PlannerStrip())
        return panel
    }
}

struct PlannerStrip: View {
    var body: some View {
        Image(systemName: "mic.fill")
            .font(.system(size: 15, weight: .semibold))
            .foregroundColor(P.canopy)
            .frame(width: 36, height: 30)
            .background(.black, in: Capsule())
            .accessibilityLabel("Bossmouse microphone active")
    }
}
