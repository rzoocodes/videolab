// vl360 — GPU (Metal) reframing of Insta360 dual-fisheye video, the way Insta360 Studio does it:
// every output pixel computes its ray, rotates it by the camera of THAT frame and samples the lens
// image, so the camera can move on every frame at no extra cost (ffmpeg's v360 rebuilds a remap
// table per change instead).
//
//   ffmpeg … -f rawvideo -pix_fmt yuv420p - | vl360 --in 5760x2880 --out 3840x2160 --lens 193 \
//        --cam cam.txt [--blend 4] | ffmpeg -f rawvideo -pix_fmt yuv420p -s 3840x2160 -i - …
//
// Input: hstacked dual fisheye, rider lens left, road lens right (videolab.insta.stitch_input).
// cam.txt: one line per INPUT frame: "keep yaw pitch h_fov v_fov" (degrees; keep 0 = drop the frame).
// Geometry matches ffmpeg v360 input=dfisheye output=flat (calibrated, ~1.5/255 mean difference).
// --blend D feathers the two lenses over ±D degrees around the seam (0 = hard seam like v360).
import Foundation
import Metal

func fail(_ s: String) -> Never { FileHandle.standardError.write((s + "\n").data(using: .utf8)!); exit(1) }
func size(_ s: String) -> (Int, Int) {
    let p = s.split(separator: "x").compactMap { Int($0) }
    if p.count != 2 { fail("bad size \(s)") }
    return (p[0], p[1])
}

var args = [String: String]()
var it = CommandLine.arguments.dropFirst().makeIterator()
while let k = it.next() { if k.hasPrefix("--") { args[String(k.dropFirst(2))] = it.next() ?? "" } }
guard let inArg = args["in"], let outArg = args["out"] else { fail("--in WxH --out WxH needed") }
let (SW, SH) = size(inArg)
let (OW, OH) = size(outArg)
let lens = Float(args["lens"] ?? "193")!
let blend = Float(args["blend"] ?? "0")!
struct Cam { var keep: Bool; var yaw, pitch, hf, vf: Float }
guard let camPath = args["cam"], let camText = try? String(contentsOfFile: camPath, encoding: .utf8) else {
    fail("can't read cam file")
}
let cams: [Cam] = camText.split(separator: "\n").compactMap { line in
    let v = line.split(separator: " ").compactMap { Float($0) }
    return v.count >= 5 ? Cam(keep: v[0] != 0, yaw: v[1], pitch: v[2], hf: v[3], vf: v[4]) : nil
}
if cams.isEmpty { fail("empty cam file") }

let shader = """
#include <metal_stdlib>
using namespace metal;
struct P { float yaw, pitch, hf, vf; float lens, blend; uint ow, oh, pw, ph, sw, sh, scale; };
kernel void reframe(texture2d<float> src [[texture(0)]], device uchar* out [[buffer(0)]],
                    constant P& p [[buffer(1)]], uint2 g [[thread_position_in_grid]]) {
    if (g.x >= p.pw || g.y >= p.ph) return;
    // pixel centre in full-resolution output coordinates (chroma planes are half size)
    float fx = (float(g.x) + 0.5) * p.scale, fy = (float(g.y) + 0.5) * p.scale;
    float x = (fx / p.ow * 2.0 - 1.0) * tan(p.hf * 0.5), y = (fy / p.oh * 2.0 - 1.0) * tan(p.vf * 0.5);
    float3 d = normalize(float3(x, -y, 1.0));
    float cb = cos(-p.pitch), sb = sin(-p.pitch), ca = cos(p.yaw), sa = sin(p.yaw);
    d = float3(d.x, cb * d.y - sb * d.z, sb * d.y + cb * d.z);          // pitch (about x)
    d = float3(ca * d.x + sa * d.z, d.y, -sa * d.x + ca * d.z);         // yaw (about y)
    float R = float(p.sh) * 0.5, half_lens = p.lens * 0.5;
    float phi = atan2(d.y, d.x);
    float tf = acos(clamp(d.z, -1.0, 1.0));                            // angle from the road lens axis
    float tb = M_PI_F - tf;                                              // angle from the rider lens axis
    // road lens: right half; rider lens: left half, mirrored
    float rf = tf / half_lens * R, rb = tb / half_lens * R;
    float2 uf = float2(p.sw * 0.75 + rf * cos(phi), R - rf * sin(phi));
    float2 ub = float2(p.sw * 0.25 - rb * cos(phi), R - rb * sin(phi));
    float2 inv = float2(1.0 / float(p.sw), 1.0 / float(p.sh));
    constexpr sampler s(address::clamp_to_edge, filter::linear, coord::normalized);
    float w = tf < M_PI_F * 0.5 ? 1.0 : 0.0;                            // hard seam (v360)
    if (p.blend > 0.0) w = 1.0 - smoothstep(M_PI_F * 0.5 - p.blend, M_PI_F * 0.5 + p.blend, tf);
    float v = 0.0;
    if (w > 0.0) v += w * src.sample(s, uf * inv).r;
    if (w < 1.0) v += (1.0 - w) * src.sample(s, ub * inv).r;
    out[g.y * p.pw + g.x] = uchar(clamp(v * 255.0 + 0.5, 0.0, 255.0));
}
"""

guard let dev = MTLCreateSystemDefaultDevice(), let queue = dev.makeCommandQueue() else { fail("no Metal GPU") }
let lib: MTLLibrary
do { lib = try dev.makeLibrary(source: shader, options: nil) } catch { fail("shader: \(error)") }
let pso = try! dev.makeComputePipelineState(function: lib.makeFunction(name: "reframe")!)

struct P { var yaw, pitch, hf, vf, lens, blend: Float; var ow, oh, pw, ph, sw, sh, scale: UInt32 }
let inSize = SW * SH * 3 / 2, outSize = OW * OH * 3 / 2
let planesIn = [(0, SW, SH), (SW * SH, SW / 2, SH / 2), (SW * SH + SW * SH / 4, SW / 2, SH / 2)]
let planesOut = [(0, OW, OH, 1), (OW * OH, OW / 2, OH / 2, 2), (OW * OH + OW * OH / 4, OW / 2, OH / 2, 2)]
let align = dev.minimumLinearTextureAlignment(for: .r8Unorm)
for (off, w, _) in planesIn where off % align != 0 || w % align != 0 { fail("input size not aligned to \(align)") }

struct Slot { let inBuf: MTLBuffer; let outBuf: MTLBuffer; let tex: [MTLTexture]; var cmd: MTLCommandBuffer? }
func makeSlot() -> Slot {
    let ib = dev.makeBuffer(length: inSize, options: .storageModeShared)!
    let ob = dev.makeBuffer(length: outSize, options: .storageModeShared)!
    let tex = planesIn.map { (off, w, h) -> MTLTexture in
        let td = MTLTextureDescriptor.texture2DDescriptor(pixelFormat: .r8Unorm, width: w, height: h, mipmapped: false)
        td.storageMode = .shared; td.usage = .shaderRead
        return ib.makeTexture(descriptor: td, offset: off, bytesPerRow: w)!
    }
    return Slot(inBuf: ib, outBuf: ob, tex: tex, cmd: nil)
}
var slots = [makeSlot(), makeSlot(), makeSlot()]

func readFull(_ p: UnsafeMutableRawPointer, _ n: Int) -> Bool {
    var got = 0
    while got < n {
        let r = read(0, p + got, n - got)
        if r <= 0 { return false }
        got += r
    }
    return true
}
func writeFull(_ p: UnsafeRawPointer, _ n: Int) {
    var done = 0
    while done < n {
        let r = write(1, p + done, n - done)
        if r <= 0 { fail("output closed") }
        done += r
    }
}

let deg = Float.pi / 180
var frame = 0, written = 0
var pending: [Int] = []   // slots submitted to the GPU, oldest first
var k = 0
while true {
    var slot = slots[k]
    if !readFull(slot.inBuf.contents(), inSize) { break }
    let c = cams[min(frame, cams.count - 1)]
    frame += 1
    if !c.keep { continue }
    let cmd = queue.makeCommandBuffer()!
    let enc = cmd.makeComputeCommandEncoder()!
    enc.setComputePipelineState(pso)
    for (i, (off, pw, ph, scale)) in planesOut.enumerated() {
        let yaw: Float = c.yaw * deg, pitch: Float = c.pitch * deg
        let hf: Float = c.hf * deg, vf: Float = c.vf * deg
        let ln: Float = lens * deg, bl: Float = blend * deg
        let ow = UInt32(OW), oh = UInt32(OH), uw = UInt32(pw), uh = UInt32(ph)
        let sw = UInt32(SW), sh = UInt32(SH), sc = UInt32(scale)
        var prm = P(yaw: yaw, pitch: pitch, hf: hf, vf: vf, lens: ln, blend: bl,
                    ow: ow, oh: oh, pw: uw, ph: uh, sw: sw, sh: sh, scale: sc)
        enc.setTexture(slot.tex[i], index: 0)
        enc.setBuffer(slot.outBuf, offset: off, index: 0)
        enc.setBytes(&prm, length: MemoryLayout<P>.stride, index: 1)
        let tg = MTLSize(width: 16, height: 16, depth: 1)
        enc.dispatchThreadgroups(MTLSize(width: (pw + 15) / 16, height: (ph + 15) / 16, depth: 1), threadsPerThreadgroup: tg)
    }
    enc.endEncoding()
    cmd.commit()
    slot.cmd = cmd
    slots[k] = slot
    pending.append(k)
    if pending.count >= 2 {   // keep the GPU busy while the next frame is read
        let j = pending.removeFirst()
        slots[j].cmd!.waitUntilCompleted()
        writeFull(slots[j].outBuf.contents(), outSize)
        written += 1
    }
    k = (k + 1) % slots.count
}
for j in pending {
    slots[j].cmd!.waitUntilCompleted()
    writeFull(slots[j].outBuf.contents(), outSize)
    written += 1
}
FileHandle.standardError.write("vl360: \(frame) frames in, \(written) out\n".data(using: .utf8)!)
