import XCTest
import LiveCore

final class WorkflowTests:XCTestCase {
    func testBrowserBoundaries() throws {
        for (text,host) in [("open Gmail","mail.google.com"),("Open Google Drive in Chrome","drive.google.com"),("search GitHub for C++ & Rust","github.com"),("search Wikipedia for Mars","en.wikipedia.org"),("search Reddit for space","www.reddit.com"),("Open YouTube","www.youtube.com")] {
            let u = try XCTUnwrap(WebCommand.target(text))
            XCTAssertTrue(WebCommand.allowed(u)); XCTAssertEqual(u.host,host)
        }
        XCTAssertTrue(WebCommand.target("search GitHub for C++")!.absoluteString.hasSuffix("q=C%2B%2B"))
        for s in ["http://www.youtube.com/","https://github.com.evil.org/","https://github.com/logout","https://user@github.com/","https://github.com:8080/","https://www.youtube.com/watch?v=a"] {
            XCTAssertFalse(WebCommand.allowed(URL(string:s)!))
        }
    }
    func testWorkflow() {
        XCTAssertEqual(Instruction("Could you bring up Calendar then search Wikipedia for Saturn then launch Notes",hasWork:false),.append(["Open Calendar","search Wikipedia for Saturn","launch Notes"]))
        XCTAssertEqual(Instruction("Play jazz then open Clock",hasWork:false),.append(["Play jazz","open Clock"]))
        XCTAssertEqual(Instruction("Open Chrome then search GitHub for Swift",hasWork:false),.append(["search GitHub for Swift"]))
        XCTAssertEqual(Instruction("Actually pull up Maps instead",hasWork:true),.replace(0,"Open Maps"))
        XCTAssertNil(PlayerCommand("don't pause video"))
        XCTAssertEqual(PlayerCommand("Pause the video"),.pause)
        XCTAssertEqual(PlayerCommand("Resume YouTube"),.resume)
    }
    func testPlayerEvidence() {
        let target = URL(string:"https://www.youtube.com/watch?v=0123456789_&autoplay=1")!
        let doc = URL(string:"https://www.youtube.com/watch?v=0123456789_")!
        XCTAssertTrue(PlaybackProof.confirmed(target,document:doc,earlier:3,later:4,pauseVisible:true))
        XCTAssertFalse(PlaybackProof.confirmed(target,document:doc,earlier:3,later:4,pauseVisible:false))
        for end in [Double.nan, .infinity, 0, 3, 90] { XCTAssertFalse(PlaybackProof.confirmed(target,document:doc,earlier:3,later:end,pauseVisible:true)) }
        for wrong in ["https://www.youtube.com/watch?v=0123456789a","https://www.youtube.com/watch?v=0123456789_&v=0123456789_","https://example.com/watch?v=0123456789_"] {
            XCTAssertFalse(PlaybackProof.confirmed(target,document:URL(string:wrong)!,earlier:3,later:4,pauseVisible:true))
        }
    }
}
