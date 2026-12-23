import SwiftUI
import Testing
@testable import SkyfallClient

@Test func theNoseIsTheActionPoint() {
    let box = CGRect(x: 0, y: 0, width: Theme.Buddy.size, height: Theme.Buddy.size)
    #expect(Theme.Buddy.tip == CGPoint(x: box.midX, y: box.midY) && Theme.Buddy.tipToCenter == .zero)
    for rect in [box, CGRect(x: 10, y: 20, width: 56, height: 84)] {
        let mouse = MouseShape().path(in: rect), tip = CGPoint(x: rect.midX, y: rect.midY)
        #expect(!mouse.contains(CGPoint(x: tip.x - 2, y: tip.y - 2)))  // nothing in front of the nose
        #expect(mouse.contains(CGPoint(x: tip.x + 3, y: tip.y + 4)))  // the head right behind it
    }
    let whole = MouseShape(whole: true).path(in: box).boundingRect
    #expect(box.insetBy(dx: -0.01, dy: -0.01).contains(whole))  // the brand mark fits its frame
}
