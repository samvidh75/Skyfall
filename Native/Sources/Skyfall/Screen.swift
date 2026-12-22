import ScreenCaptureKit
import LiveCore
import LiveKitWebRTC
import Metal
import CoreImage
import VideoToolbox

final class ScreenStream: NSObject, SCStreamOutput, SCStreamDelegate {
    private var stream: SCStream?
    private var deliver: ((Data?)->Void)?
    private var failure: (()->Void)?
    private let queue = DispatchQueue(label:"ai.skyfall.desktop.video",qos:.userInitiated)
    private let context = MTLCreateSystemDefaultDevice().map { CIContext(mtlDevice:$0) }
    private var frames = LatestVideo<CVPixelBuffer>()
    private var blocked = false
    private var signature = [UInt8]()
    private var last = -100.0

    func start(_ onFrame:@escaping(Data?)->Void, failed:@escaping()->Void) async throws {
        let content = try await SCShareableContent.excludingDesktopWindows(false,onScreenWindowsOnly:true)
        guard let display = content.displays.first(where: { $0.displayID == CGMainDisplayID() }),
              let own = content.applications.first(where: { $0.processID == ProcessInfo.processInfo.processIdentifier })
        else { throw Failure("Display unavailable") }
        let filter = SCContentFilter(display:display,excludingApplications:[own],exceptingWindows:[])
        let c = SCStreamConfiguration()
        let factor = min(1,1440/Double(display.width),900/Double(display.height))
        c.width = Int(Double(display.width)*factor)/2*2
        c.height = Int(Double(display.height)*factor)/2*2
        c.queueDepth = 3
        c.minimumFrameInterval = CMTime(value:1,timescale:10)
        c.showsCursor = false
        c.capturesAudio = false
        c.pixelFormat = kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange
        deliver = onFrame; failure = failed
        let s = SCStream(filter:filter,configuration:c,delegate:self)
        try s.addStreamOutput(self,type:.screen,sampleHandlerQueue:queue)
        stream = s
        try await s.startCapture()
    }
    func stop() {
        stream?.stopCapture(completionHandler:nil)
        queue.async { [weak self] in
            self?.frames.discard()
            self?.deliver = nil
        }
    }
    private func block() {
        frames.discard()
        signature = []
        if !blocked { deliver?(nil) }
        blocked = true
    }
    func stream(_ stream:SCStream,didStopWithError error: Error) { failure?() }
    func stream(_ stream:SCStream,didOutputSampleBuffer sample:CMSampleBuffer,of type:SCStreamOutputType) {
        guard type == .screen, sample.isValid,
              let info = (CMSampleBufferGetSampleAttachmentsArray(sample,createIfNecessary:false) as? [[SCStreamFrameInfo:Any]])?.first,
              let raw = info[.status] as? Int, SCFrameStatus(rawValue:raw) == .complete,
              let pb = sample.imageBuffer else { return }
        guard Desktop.sharingAllowed() else { block(); return }
        blocked = false
        guard let delay = frames.offer(pb,now:ProcessInfo.processInfo.systemUptime) else { return }
        queue.asyncAfter(deadline:.now() + delay) { [weak self] in
            guard let self, let current = self.frames.drain(), self.deliver != nil else { return }
            guard Desktop.sharingAllowed() else { self.block(); return }
            self.encode(current)
        }
    }
    #if REPLAY
    func synthetic(_ buffer:CVPixelBuffer, callback:@escaping(Data?)->Void) {
        deliver = callback
        encode(buffer)
    }
    #endif
    private func encode(_ pb:CVPixelBuffer) {
        let now = ProcessInfo.processInfo.systemUptime
        let planar = LKRTCCVPixelBuffer(pixelBuffer:pb).toI420()
        var grid = [UInt8]()
        for y in stride(from:0,to:Int(planar.height),by:6) {
            for x in stride(from:0,to:Int(planar.width),by:6) {
                grid.append(planar.dataY[y*Int(planar.strideY)+x])
            }
        }
        guard grid != signature || now-last >= 5 else { return }
        let image: CIImage
        if context != nil { image = CIImage(cvPixelBuffer:pb) }
        else {
            var cg: CGImage?
            guard VTCreateCGImageFromCVPixelBuffer(pb,options:nil,imageOut:&cg) == noErr, let cg else { failure?(); return }
            image = CIImage(cgImage:cg)
        }
        guard let bytes = (context ?? CIContext()).jpegRepresentation(of:image,colorSpace:CGColorSpaceCreateDeviceRGB(),options:[.init(rawValue:kCGImageDestinationLossyCompressionQuality as String):0.74]) else { failure?(); return }
        signature = grid; last = now
        frames.sent(now:ProcessInfo.processInfo.systemUptime)
        deliver?(bytes)
    }
}
