// The Mac app icon: the blue folder with the silver F (the same artwork as Nobara / Windows) on a white Mac tile.
// Usage: swift tools/folder-icon.swift <folder.png> <out.iconset>
import AppKit
let art = NSImage(contentsOfFile: CommandLine.arguments[1])!, out = CommandLine.arguments[2]
try! FileManager.default.createDirectory(atPath: out, withIntermediateDirectories: true)
func make(_ px: Int, _ name: String) {
    let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: px, pixelsHigh: px, bitsPerSample: 8, samplesPerPixel: 4,
                               hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
    NSGraphicsContext.saveGraphicsState()
    let g = NSGraphicsContext(bitmapImageRep: rep)!
    NSGraphicsContext.current = g
    g.imageInterpolation = .high
    let k = CGFloat(px) / 1024
    let tile = NSRect(x: 100 * k, y: 100 * k, width: 824 * k, height: 824 * k)
    let shape = NSBezierPath(roundedRect: tile, xRadius: 185 * k, yRadius: 185 * k)
    NSGraphicsContext.saveGraphicsState()
    let s = NSShadow()
    s.shadowColor = NSColor.black.withAlphaComponent(0.25); s.shadowBlurRadius = 22 * k; s.shadowOffset = NSSize(width: 0, height: -10 * k)
    s.set()
    NSColor.white.setFill(); shape.fill()
    NSGraphicsContext.restoreGraphicsState()
    NSGradient(starting: NSColor(white: 0.93, alpha: 1), ending: .white)!.draw(in: shape, angle: 90)
    // the folder fills 32…467 × 38…474 of the 512 px picture: centre that part on the tile
    let side = 780 * k, u = side / 512
    art.draw(in: NSRect(x: 512 * k - 249.5 * u, y: 512 * k - (512 - 256) * u, width: side, height: side))
    NSGraphicsContext.restoreGraphicsState()
    try! rep.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: "\(out)/\(name).png"))
}
for p in [16, 32, 128, 256, 512] { make(p, "icon_\(p)x\(p)"); make(p * 2, "icon_\(p)x\(p)@2x") }
