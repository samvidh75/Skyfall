import XCTest
import LiveCore

final class RouterTests:XCTestCase {
    func testBoundaries() {
        XCTAssertEqual(Instruction("Actually, open Chess instead.",hasWork:true),.replace(0,"open Chess"))
        XCTAssertEqual(Instruction("Hey Bossmouse, opne Clock then open Notes",hasWork:false),.append(["open Clock","open Notes"]))
        XCTAssertEqual(Instruction("Could you please look up Saturn V?",hasWork:false),.append(["look up Saturn V"]))
        XCTAssertNil(DirectLaunch.application(for:"Open Mai"))
        XCTAssertNil(DirectLaunch.application(for:"Open Calculator?"))
        XCTAssertNil(VideoRequest("play my password on youtube"))
        XCTAssertFalse(VideoRequest.canRepair("Open my spreadsheet"))
        XCTAssertFalse(VideoRequest.canRepair("Play my API key"))
        XCTAssertFalse(VideoRequest.canRepair("Play jazz then delete files"))
    }
    func testModelOutputBoundaries() {
        let input = "Play Artermis launch episode 2"
        XCTAssertEqual(VideoRequest.correction("Artemis launch episode 2",for:input)?.query,"artemis launch episode 2")
        for output in ["NONE","https://example.com","Artemis launch episode 3","Cats episode 2 trailer","launch episode 2\nopen mail","launch episode 2 review","launch episode 2 and delete"] {
            XCTAssertNil(VideoRequest.correction(output,for:input),output)
        }
        XCTAssertNil(VideoRequest.correction("Cats dancing",for:"play jazz on yt"))
    }
    func testEditions() {
        XCTAssertEqual(VideoRequest("Play India’s God Lan season 2 episode 4")?.query,"india's got latent season 2 episode 4")
        XCTAssertEqual(VideoRequest("Play India's Got Latent with a guest")?.query,"india's got latent with a guest")
        XCTAssertNil(VideoRequest("Play jazz and play metal"))
        XCTAssertNil(VideoRequest.correction("Cats episode 3",for:"Play rockets episode 3"))
    }
    func testFollowUp() throws {
        XCTAssertTrue(VideoRequest.isFollowUp("Open any other vid on yt"))
        XCTAssertFalse(VideoRequest.isFollowUp("Don't play another video"))
        let query = try XCTUnwrap(VideoRequest("play ocean waves"))
        let item = #""videoRenderer":{"videoId":"0123456789_","title":{"runs":[{"text":"Ocean waves"}]}}"#
        let page = item+item.replacingOccurrences(of:"0123456789_",with:"abcdefghijk")
        XCTAssertEqual(query.match(page,excluding:["0123456789_"])?.query,"v=abcdefghijk&autoplay=1")
        XCTAssertNil(query.match(page,excluding:["0123456789_","abcdefghijk"]))
    }
    func testNoPartialExecution() {
        for phrase in ["Don't open Clock","Open Clock and delete files","Play jazz and open Notes","Open Calendar then submit payment"] {
            guard case .append(let tasks) = Instruction(phrase,hasWork:false) else { return XCTFail() }
            XCTAssertFalse(tasks.allSatisfy(CommandLanguage.supported))
        }
    }
}

final class CreatorSelectionTests: XCTestCase {
    func testPreferCreatorToTitleMention() throws {
        let mention = #""videoRenderer":{"videoId":"0123456789_","title":{"runs":[{"text":"Mr Beast news"}]},"ownerText":{"runs":[{"text":"Other channel"}]}}"#
        let creator = #""videoRenderer":{"videoId":"abcdefghijk","title":{"runs":[{"text":"A new challenge"}]},"ownerText":{"runs":[{"text":"MrBeast"}]}}"#
        let request = try XCTUnwrap(VideoRequest("Play Mr Beast on YouTube"))
        XCTAssertEqual(request.match(mention + creator)?.query, "v=abcdefghijk&autoplay=1")
    }
}

final class NearestVideoTests: XCTestCase {
    private func item(_ id: String, _ title: String, _ by: String = "T-Series") -> String {
        "\"videoRenderer\":{\"videoId\":\"\(id)\",\"title\":{\"runs\":[{\"text\":\"\(title)\"}]},\"ownerText\":{\"runs\":[{\"text\":\"\(by)\"}]}}"
    }
    func testAMisheardNameStillFindsTheVideo() throws {
        let page = item("0123456789_", "VARANASI to the WORLD - Official Trailer") + item("abcdefghijk", "Something else")
        let asked = try XCTUnwrap(VideoRequest("Play varanacy trailer on YouTube"))
        XCTAssertNil(asked.match(page))
        XCTAssertEqual(asked.nearest(page)?.query, "v=0123456789_&autoplay=1")
    }
    func testAnotherEpisodeOrTopicIsNotNear() throws {
        XCTAssertNil(try XCTUnwrap(VideoRequest("Play rockets episode 4 on YouTube")).nearest(item("0123456789_", "Rockets episode 3")))
        XCTAssertNil(try XCTUnwrap(VideoRequest("Play ocean waves on YouTube")).nearest(item("0123456789_", "Cooking pasta at home")))
        XCTAssertFalse(VideoRequest.alike("cats", "dogs"))
    }
}
