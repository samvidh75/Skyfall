import XCTest
import LiveCore
final class InstructionTests:XCTestCase {
    func testNormalRequestAppends() {
        XCTAssertEqual(Instruction("Open Notes",hasWork:true),.append(["Open Notes"]))
        XCTAssertEqual(Instruction("Open Calculator, then open Calendar",hasWork:false),.append(["Open Calculator","open Calendar"]))
        XCTAssertEqual(Instruction("Open Notes\nOpen Clock",hasWork:true),.append(["Open Notes","Open Clock"]))
    }
    func testExplicitChangeAndStop() {
        XCTAssertEqual(Instruction("Actually, open Notes",hasWork:true),.replace(0,"open Notes"))
        XCTAssertEqual(Instruction("Instead open Notes",hasWork:true),.replace(0,"open Notes"))
        XCTAssertEqual(Instruction("Change next to Open Notes",hasWork:true),.replace(1,"Open Notes"))
        XCTAssertEqual(Instruction("stop",hasWork:true),.cancel)
    }
    func testNoAccidentalSplit() {
        let request = "Type Open Calendar then Open Notes"
        XCTAssertEqual(Instruction(request,hasWork:true),.append([request]))
        XCTAssertEqual(Instruction("What app is visible?",hasWork:false),.question("What app is visible?"))
    }
}

extension InstructionTests {
    func testTwoAppsWithSharedVerb() {
        XCTAssertEqual(Instruction("Open Clock and Dictionary",hasWork:false),.append(["Open Clock","Open Dictionary"]))
        XCTAssertEqual(Instruction("Open Clock and then open Dictionary",hasWork:false),.append(["Open Clock","open Dictionary"]))
        for line in ["Open Clock and delete files","Type Clock and Dictionary","Open Clock and do not open Dictionary"] {
            XCTAssertEqual(Instruction(line,hasWork:false),.append([line]))
        }
    }
}

extension InstructionTests {
    func testYouTubeCommand() throws {
        let request = try XCTUnwrap(VideoRequest("Open YouTube in Chrome and play a summer and India's Got Latent. Video."))
        XCTAssertEqual(request.query,"samay raina india's got latent")
        XCTAssertEqual(request.search.host,"www.youtube.com")
        XCTAssertNil(VideoRequest("Don't play India's Got Latent"))
        XCTAssertNil(VideoRequest("Play nothing on YouTube then open Notes"))
        XCTAssertNil(VideoRequest("Open Chrome"))
        XCTAssertEqual(VideoRequest("Can you open Samra of India’s God Lan")?.displayTitle,"India’s Got Latent")
        XCTAssertEqual(VideoRequest("Play India’s God Laden on YouTube")?.query,"samay raina india's got latent")
        XCTAssertNil(VideoRequest("Don't play India’s God Laden"))
        XCTAssertTrue(VideoRequest.canRepair("Could you pley the nasa artemis launch"))
        XCTAssertFalse(VideoRequest.canRepair("Could you not play that video"))
        XCTAssertEqual(VideoRequest("Could you open the Artemis II launch video on YT?")?.query,"artemis ii launch")
        XCTAssertEqual(VideoRequest("Play Never Gonna Give You Up")?.query,"never gonna give you up")
        XCTAssertEqual(VideoRequest("Open Chrome then play Artemis II launch on YouTube")?.query,"artemis ii launch")
        XCTAssertNil(VideoRequest("Don't open Artemis II on YouTube"))
        XCTAssertNil(VideoRequest("Open YouTube in Chrome"))
        let sample = #""videoRenderer":{"videoId":"0123456789_","title":{"runs":[{"text":"India’s Got Latent"}]},"ownerText":{"runs":[{"text":"Samay Raina"}]}}"#
        XCTAssertEqual(request.match(sample)?.absoluteString,"https://www.youtube.com/watch?v=0123456789_&autoplay=1")
        XCTAssertNil(request.match(sample.replacingOccurrences(of:"Samay Raina",with:"Elsewhere")))
        XCTAssertNil(request.match(sample.replacingOccurrences(of:"0123456789_",with:"https://bad")))
        XCTAssertNil(request.match("consent"))
    }
}
extension InstructionTests {
    func testSearchCommands() {
        XCTAssertEqual(WebCommand.target("Search YouTube for jazz")?.absoluteString,"https://www.youtube.com/results?search_query=jazz")
        XCTAssertEqual(WebCommand.target("Google dogs & cats")?.absoluteString,"https://www.google.com/search?q=dogs%20%26%20cats")
        XCTAssertNil(WebCommand.target("Do not open YouTube"))
        XCTAssertNil(WebCommand.target("open https://example.com"))
        XCTAssertEqual(DirectLaunch.application(for:"open Chrome"),"Google Chrome")
        XCTAssertEqual(Instruction("Open Chrome and Notes",hasWork:false),.append(["Open Chrome","Open Notes"]))
    }
}
