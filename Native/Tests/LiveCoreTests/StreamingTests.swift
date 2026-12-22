import LiveCore
import XCTest

final class StreamingTests: XCTestCase {
    func testOnlyMissingGrants() {
        for mask in 0..<8 {
            let s = mask & 1 != 0, m = mask & 2 != 0, a = mask & 4 != 0
            let step = AccessStep.next(screen:s,microphone:m,accessibility:a)
            XCTAssertEqual(step,!s ? .screen : !m ? .microphone : !a ? .accessibility : nil)
        }
    }
    func testNoOldFrames() {
        var q = LatestVideo<Int>()
        XCTAssertEqual(q.offer(0,now:0),0)
        XCTAssertEqual(q.drain(),0)
        q.sent(now:0)
        for n in 1...1000 {
            let t = Double(n-1)
            XCTAssertEqual(q.offer(0,now:t+0.25),0.75)
            for j in 1...8 { XCTAssertNil(q.offer(j,now:t+0.25+Double(j)*0.08)) }
            XCTAssertEqual(q.drain(),8)
            q.sent(now:t+1)
        }
        _ = q.offer(42,now:1000.1)
        q.discard()
        XCTAssertNil(q.drain())
    }
    func testPrivacyKeepsAudio() {
        var media = MediaQueue()
        media.enqueue(Data([1]),video:true)
        media.enqueue(Data([2]),video:false)
        media.discardVideo()
        XCTAssertEqual(media.take()?.0,Data([2]))
        XCTAssertNil(media.take())
    }
    func testStreamingConfig() throws {
        let setup = try XCTUnwrap(Wire.setup("test")["setup"] as? [String:Any])
        let input = try XCTUnwrap(setup["realtimeInputConfig"] as? [String:Any])
        XCTAssertEqual(input["activityHandling"] as? String,"START_OF_ACTIVITY_INTERRUPTS")
        XCTAssertNotNil(setup["inputAudioTranscription"])
    }
}

extension StreamingTests {
    func testThrottledVideoNeverBlocksAudio() {
        var media = MediaQueue()
        media.enqueue(Data([1]),video:true)
        XCTAssertNil(media.take(allowVideo:false))
        for i in 2...100 {
            media.enqueue(Data([UInt8(i)]),video:true)
            media.enqueue(Data([0]),video:false)
            XCTAssertEqual(media.take(allowVideo:false)?.0,Data([0]))
        }
        XCTAssertEqual(media.take()?.0,Data([100]))
        XCTAssertNil(media.take())
    }
}
