import SwiftUI
import Testing
@testable import SkyfallClient

@Test func blueDotTracksActionPoint() {
    let box = CGRect(x: 0, y: 0, width: Theme.Buddy.size, height: Theme.Buddy.size)
    let dot = DropShape().path(in: box)
    #expect(dot.boundingRect == CGRect(x: 5, y: 5, width: 18, height: 18))
    #expect(dot.contains(Theme.Buddy.tip))
    #expect(!dot.contains(CGPoint(x: 3, y: 3)))
    #expect(Theme.Buddy.tip == CGPoint(x: box.midX, y: box.midY))
    #expect(Theme.Buddy.tipToCenter == .zero)
    let scaled = DropShape().path(in: CGRect(x: 10, y: 20, width: 56, height: 84))
    #expect(scaled.boundingRect == CGRect(x: 20, y: 44, width: 36, height: 36))
}
