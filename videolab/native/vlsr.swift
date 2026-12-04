// vlsr — Apple's built-in AI super-resolution (VideoToolbox VTSuperResolutionScaler, macOS 26) for stills.
//
//   vlsr --status            ready | download-required | downloading | unsupported
//   vlsr --download          download the system model once (managed by macOS)
//   vlsr in.png out.png      4x upscale (input up to 1920x1920)
//
// Used by videolab/thumbnail.py so zoomed thumbnails/covers get real detail instead of stretched pixels.
import CoreImage
import CoreVideo
import Foundation
import ImageIO
import UniformTypeIdentifiers
import VideoToolbox

func fail(_ msg: String, _ code: Int32 = 1) -> Never {
    FileHandle.standardError.write((msg + "\n").data(using: .utf8)!)
    exit(code)
}

func config(_ w: Int, _ h: Int) -> VTSuperResolutionScalerConfiguration? {
    VTSuperResolutionScalerConfiguration(frameWidth: w, frameHeight: h, scaleFactor: 4, inputType: .image,
                                         usePrecomputedFlow: false, qualityPrioritization: .normal,
                                         revision: VTSuperResolutionScalerConfiguration.defaultRevision)
}

func statusName(_ c: VTSuperResolutionScalerConfiguration) -> String {
    switch c.configurationModelStatus {
    case .ready: return "ready"
    case .downloading: return "downloading"
    default: return "download-required"
    }
}

func pixelBuffer(_ attrs: [String: Any], _ w: Int, _ h: Int) -> CVPixelBuffer {
    var a = attrs
    a[kCVPixelBufferWidthKey as String] = w
    a[kCVPixelBufferHeightKey as String] = h
    if a[kCVPixelBufferIOSurfacePropertiesKey as String] == nil { a[kCVPixelBufferIOSurfacePropertiesKey as String] = [String: Any]() }
    var pb: CVPixelBuffer?
    let fmt = (a[kCVPixelBufferPixelFormatTypeKey as String] as? NSNumber)?.uint32Value
        ?? (a[kCVPixelBufferPixelFormatTypeKey as String] as? [NSNumber])?.first?.uint32Value
        ?? kCVPixelFormatType_32BGRA
    a[kCVPixelBufferPixelFormatTypeKey as String] = fmt
    guard CVPixelBufferCreate(nil, w, h, fmt, a as CFDictionary, &pb) == kCVReturnSuccess, let out = pb else {
        fail("could not create a \(w)x\(h) pixel buffer")
    }
    return out
}

let args = CommandLine.arguments
guard VTSuperResolutionScalerConfiguration.isSupported else { print("unsupported"); exit(args.count > 2 ? 3 : 0) }

if args.count == 2 && (args[1] == "--status" || args[1] == "--download") {
    guard let c = config(1920, 1080) else { print("unsupported"); exit(0) }
    if args[1] == "--status" || c.configurationModelStatus == .ready { print(statusName(c)); exit(0) }
    let done = DispatchSemaphore(value: 0)
    var err: Error?
    c.downloadConfigurationModel { e in err = e; done.signal() }
    while done.wait(timeout: .now() + 2) == .timedOut {
        FileHandle.standardError.write(String(format: "downloading %.0f%%\n", c.configurationModelPercentageAvailable * 100).data(using: .utf8)!)
    }
    if let e = err { fail("download failed: \(e.localizedDescription)") }
    print(statusName(c))
    exit(0)
}
guard args.count == 3 else { fail("usage: vlsr in.png out.png | --status | --download", 2) }

guard let src = CGImageSourceCreateWithURL(URL(fileURLWithPath: args[1]) as CFURL, nil),
      let cg = CGImageSourceCreateImageAtIndex(src, 0, nil) else { fail("cannot read \(args[1])") }
let w = cg.width, h = cg.height
guard let c = config(w, h) else { fail("size \(w)x\(h) not supported (max 1920 per side)", 3) }
guard c.configurationModelStatus == .ready else { fail("model not ready: \(statusName(c)) (run vlsr --download)", 4) }

let ctx = CIContext(options: [.workingColorSpace: CGColorSpace(name: CGColorSpace.sRGB)!])
let input = pixelBuffer(c.sourcePixelBufferAttributes, w, h)
ctx.render(CIImage(cgImage: cg), to: input, bounds: CGRect(x: 0, y: 0, width: w, height: h),
           colorSpace: CGColorSpace(name: CGColorSpace.sRGB)!)
let output = pixelBuffer(c.destinationPixelBufferAttributes, w * 4, h * 4)

let proc = VTFrameProcessor()
do { try proc.startSession(configuration: c) } catch { fail("start session: \(error.localizedDescription)") }
guard let sf = VTFrameProcessorFrame(buffer: input, presentationTimeStamp: .zero),
      let df = VTFrameProcessorFrame(buffer: output, presentationTimeStamp: .zero),
      let params = VTSuperResolutionScalerParameters(sourceFrame: sf, previousFrame: nil, previousOutputFrame: nil,
                                                     opticalFlow: nil, submissionMode: .random, destinationFrame: df)
else { fail("could not set up frames") }
let done = DispatchSemaphore(value: 0)
var perr: Error?
proc.process(parameters: params) { _, e in perr = e; done.signal() }
done.wait()
proc.endSession()
if let e = perr { fail("process: \(e.localizedDescription)") }

let outImg = CIImage(cvPixelBuffer: output)
do {
    try ctx.writePNGRepresentation(of: outImg, to: URL(fileURLWithPath: args[2]), format: .RGBA8,
                                   colorSpace: CGColorSpace(name: CGColorSpace.sRGB)!)
} catch { fail("write: \(error.localizedDescription)") }
