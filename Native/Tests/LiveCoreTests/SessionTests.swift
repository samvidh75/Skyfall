import XCTest
import LiveCore

final class SessionTests:XCTestCase {
    func testCorrectionWhileRunning() throws {
        var p = Plan()
        XCTAssertTrue(p.add(["Clock","Calendar"]))
        let first = try XCTUnwrap(p.current)
        let second = p.jobs[1]
        XCTAssertTrue(p.replace(0,"Notes",at:p.revision))
        XCTAssertFalse(p.complete(first.id))
        XCTAssertEqual(p.current?.text,"Notes")
        XCTAssertTrue(p.complete(try XCTUnwrap(p.current).id))
        XCTAssertEqual(p.current,second)
    }
    func testStaleDraftAndDuplicateNames() {
        var p = Plan()
        p.add(["one","one"])
        XCTAssertNotEqual(p.jobs[0].id,p.jobs[1].id)
        let rev = p.revision, first = p.jobs[0]
        p.add(["three"])
        XCTAssertFalse(p.replace(1,"wrong",at:rev))
        XCTAssertTrue(p.replace(1,"new",at:p.revision))
        XCTAssertEqual(p.current,first)
        p.clear()
        XCTAssertFalse(p.complete(first.id))
    }
    func testAtomicLimits() {
        var p = Plan()
        XCTAssertFalse(p.add(["one"," "]))
        XCTAssertFalse(p.add(Array(repeating:"a",count:13)))
        XCTAssertNil(p.current)
    }
    func testBoundedStream() {
        var q = MediaQueue()
        for i in 0...15 { q.enqueue(Data([UInt8(i)]),video:false) }
        q.enqueue(Data([30]),video:true)
        q.enqueue(Data([31]),video:true)
        for i in 6...9 { XCTAssertEqual(q.take()?.0,Data([UInt8(i)])) }
        XCTAssertEqual(q.take()?.0,Data([31]))
        for i in 10...15 { XCTAssertEqual(q.take()?.0,Data([UInt8(i)])) }
        XCTAssertNil(q.take())
    }
    func testInterruptAndReplay() {
        var t = Turn()
        let id = t.id
        t.requested()
        XCTAssertTrue(t.accept("click"))
        t.interrupt()
        XCTAssertNotEqual(t.id,id)
        XCTAssertFalse(t.audible)
        XCTAssertFalse(t.accept("click"))
    }
    func testWire() throws {
        let setup = try JSONSerialization.data(withJSONObject:Wire.setup("test"))
        XCTAssertEqual(String(decoding:setup,as:UTF8.self).components(separatedBy:"voiceName").count,2)
        for video in [false,true] {
            let msg = Wire.media(Data([0]),video:video)["realtimeInput"] as? [String:[String:String]]
            XCTAssertEqual(msg?[video ? "video":"audio"]?["mimeType"],video ? "image/jpeg":"audio/pcm;rate=16000")
        }
    }
}

extension SessionTests {
    func testSpeechEditCannotOverwriteTypedCorrection() {
        var p = Plan(), speech = SpeechEdit()
        p.add(["clock","calendar"])
        speech.begin(p)
        p.replace(0,"notes",at:p.revision)
        XCTAssertFalse(speech.apply("replace",tasks:[],text:"late",to:&p))
        XCTAssertEqual(p.current?.text,"notes")
        speech.begin(p)
        XCTAssertTrue(speech.apply("next",tasks:[],text:"chess",to:&p))
        XCTAssertFalse(speech.apply("enqueue",tasks:["duplicate"],text:"",to:&p))
        XCTAssertEqual(p.jobs.map(\.text),["notes","chess"])
    }
}

extension SessionTests {
    func testLongBackpressure() {
        var q = MediaQueue()
        for n in 0..<100_000 {
            let packet = Data([UInt8(truncatingIfNeeded:n)])
            q.enqueue(packet,video:false)
            q.enqueue(packet,video:true)
        }
        var packets = [Data](), frames = [Data]()
        while let (bytes,video) = q.take() {
            if video { frames.append(bytes) } else { packets.append(bytes) }
        }
        XCTAssertEqual(packets,(99990..<100000).map { Data([UInt8(truncatingIfNeeded:$0)]) })
        XCTAssertEqual(frames,[Data([UInt8(truncatingIfNeeded:99999)])])
    }
}

extension SessionTests {
    func testDirectLaunchOnlyForExactLocalCommands() {
        XCTAssertEqual(DirectLaunch.application(for:" OPEN Calculator."),"Calculator")
        for s in ["never open Calendar","open Calculator and delete","open /tmp/Fake","Open Terminal","open Calculator?"] {
            XCTAssertNil(DirectLaunch.application(for:s))
        }
    }
}
