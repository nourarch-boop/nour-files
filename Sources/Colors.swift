import SwiftUI
import AppKit

// MARK: - Colour helpers

enum Hex {
    /// "#3A7BD5" → NSColor (sRGB)
    static func ns(_ hex: String) -> NSColor? {
        var s = hex.trimmingCharacters(in: .whitespacesAndNewlines).uppercased()
        if s.hasPrefix("#") { s.removeFirst() }
        guard s.count == 6, let v = UInt32(s, radix: 16) else { return nil }
        return NSColor(srgbRed: CGFloat((v >> 16) & 0xff) / 255, green: CGFloat((v >> 8) & 0xff) / 255,
                       blue: CGFloat(v & 0xff) / 255, alpha: 1)
    }

    static func color(_ hex: String) -> Color? { ns(hex).map { Color(nsColor: $0) } }

    static func string(_ c: NSColor) -> String {
        let s = c.usingColorSpace(.sRGB) ?? c
        let r = Int((s.redComponent * 255).rounded()), g = Int((s.greenComponent * 255).rounded()), b = Int((s.blueComponent * 255).rounded())
        return String(format: "#%02X%02X%02X", max(0, min(255, r)), max(0, min(255, g)), max(0, min(255, b)))
    }

    static func hsb(_ hex: String) -> (Double, Double, Double)? {
        guard let c = ns(hex)?.usingColorSpace(.deviceRGB) else { return nil }
        var h: CGFloat = 0, s: CGFloat = 0, b: CGFloat = 0, a: CGFloat = 0
        c.getHue(&h, saturation: &s, brightness: &b, alpha: &a)
        return (Double(h), Double(s), Double(b))
    }

    static func fromHSB(_ h: Double, _ s: Double, _ b: Double) -> String {
        string(NSColor(deviceHue: h, saturation: s, brightness: b, alpha: 1))
    }

    static func mix(_ hex: String, with other: NSColor, _ f: CGFloat) -> Color {
        guard let c = ns(hex)?.usingColorSpace(.sRGB), let o = other.usingColorSpace(.sRGB) else { return .gray }
        return Color(nsColor: c.blended(withFraction: f, of: o) ?? c)
    }
}

/// The Nour Standard palettes (nour-standard.json), shown in the Color Studio.
enum NourPalettes {
    static let all: [(String, [String])] = [
        ("Architectural", ["#E11D48", "#EA580C", "#D97706", "#CA8A04", "#16A34A", "#0D9488", "#0284C7", "#2563EB",
                           "#4F46E5", "#7C3AED", "#9F1239", "#78350F", "#1E293B", "#475569", "#94A3B8", "#FFFFFF"]),
        ("Copic Render", ["#F4E1D2", "#E6BE9A", "#C88A65", "#9E5A3C", "#D9E6D5", "#95B89C", "#4E7D63", "#2A4B3C",
                          "#D4E5F2", "#8BB8D9", "#427AA1", "#1E3F5A", "#E5E7EB", "#9CA3AF", "#4B5563", "#111827"]),
        ("Modern Vivid", ["#FF2E63", "#FF5722", "#FF9F1C", "#FFBF00", "#A3E635", "#10B981", "#06B6D4", "#3B82F6",
                          "#6366F1", "#8B5CF6", "#D946EF", "#EC4899", "#F43F5E", "#14B8A6", "#FACC15", "#18181B"]),
        ("Earth · Studio", ["#333D36", "#567866", "#A1AF85", "#CBB57B", "#D49C89", "#819AA7", "#A297B2", "#C1857E",
                            "#F0E8D5", "#D6AD56", "#B45D48", "#794D67", "#355E72", "#417B70", "#858344", "#FFFFFF"]),
        ("Ink · Mono", ["#000000", "#14171A", "#24292E", "#374151", "#4B5563", "#6B7280", "#9CA3AF", "#D1D5DB",
                        "#E5E7EB", "#F3F4F6", "#FFFFFF", "#2C2523", "#4A3F3B", "#7D6E68", "#B8ABA3", "#EFECE6"]),
    ]
}

// MARK: - Model: folder colours

extension AppModel {
    func folderColorHex(_ url: URL) -> String? { folderColors[url.standardizedFileURL.path] }

    func folderColor(_ url: URL) -> Color? { folderColorHex(url).flatMap(Hex.color) }

    /// Colours the folders (nil = back to normal). Kept by Nour Files; nothing is written into the folders.
    func setFolderColor(_ hex: String?, for urls: [URL]) {
        let folders = urls.filter(isDirectory)
        guard !folders.isEmpty else { status = "Colours are for folders · select a folder"; return }
        for u in folders {
            let key = u.standardizedFileURL.path
            if let hex { folderColors[key] = hex } else { folderColors.removeValue(forKey: key) }
        }
        store.saveColors(folderColors)
        if let hex {
            var recent = settings.recentColors.filter { $0 != hex }
            recent.insert(hex, at: 0)
            settings.recentColors = Array(recent.prefix(12))
            status = folders.count == 1 ? "Colored “\(folders[0].lastPathComponent)” \(hex)" : "Colored \(folders.count) folders \(hex)"
        } else {
            status = folders.count == 1 ? "“\(folders[0].lastPathComponent)” is back to its normal color" : "\(folders.count) folders back to normal"
        }
    }

    /// Colours follow a folder when it is renamed or moved.
    func followColors(_ from: URL, _ to: URL) {
        let old = from.standardizedFileURL.path, new = to.standardizedFileURL.path
        var changed = false
        for (k, v) in folderColors where k == old || k.hasPrefix(old + "/") {
            folderColors.removeValue(forKey: k)
            folderColors[new + k.dropFirst(old.count)] = v
            changed = true
        }
        if changed { store.saveColors(folderColors) }
    }
}

// MARK: - A folder drawn in any colour

/// A folder icon in the chosen colour: darker back with its tab, lighter front.
struct FolderGlyph: View {
    let hex: String
    var body: some View {
        GeometryReader { g in
            let fw = min(g.size.width, g.size.height * 1.28)
            let fh = fw / 1.28
            ZStack(alignment: .top) {
                FolderBackShape()
                    .fill(LinearGradient(colors: [Hex.mix(hex, with: .black, 0.12), Hex.mix(hex, with: .black, 0.28)],
                                         startPoint: .top, endPoint: .bottom))
                RoundedRectangle(cornerRadius: fh * 0.09, style: .continuous)
                    .fill(LinearGradient(colors: [Hex.mix(hex, with: .white, 0.22), Hex.mix(hex, with: .black, 0.04)],
                                         startPoint: .top, endPoint: .bottom))
                    .overlay(
                        RoundedRectangle(cornerRadius: fh * 0.09, style: .continuous)
                            .strokeBorder(Color.white.opacity(0.35), lineWidth: max(0.5, fh * 0.012))
                    )
                    .frame(height: fh * 0.76)
                    .offset(y: fh * 0.24)
            }
            .frame(width: fw, height: fh)
            .shadow(color: .black.opacity(0.12), radius: fh * 0.03, y: fh * 0.02)
            .position(x: g.size.width / 2, y: g.size.height / 2)
        }
    }
}

struct FolderBackShape: Shape {
    func path(in r: CGRect) -> Path {
        let w = r.width, h = r.height
        let rad = h * 0.09
        let tabW = w * 0.4, tabH = h * 0.13
        var p = Path()
        p.move(to: CGPoint(x: 0, y: h - rad))
        p.addLine(to: CGPoint(x: 0, y: rad))
        p.addQuadCurve(to: CGPoint(x: rad, y: 0), control: .zero)
        p.addLine(to: CGPoint(x: tabW - rad, y: 0))
        p.addQuadCurve(to: CGPoint(x: tabW + rad * 0.6, y: tabH), control: CGPoint(x: tabW, y: 0))
        p.addLine(to: CGPoint(x: w - rad, y: tabH))
        p.addQuadCurve(to: CGPoint(x: w, y: tabH + rad), control: CGPoint(x: w, y: tabH))
        p.addLine(to: CGPoint(x: w, y: h - rad))
        p.addQuadCurve(to: CGPoint(x: w - rad, y: h), control: CGPoint(x: w, y: h))
        p.addLine(to: CGPoint(x: rad, y: h))
        p.addQuadCurve(to: CGPoint(x: 0, y: h - rad), control: CGPoint(x: 0, y: h))
        p.closeSubpath()
        return p
    }
}

/// The icon for any item: a coloured folder when the folder has a colour, otherwise the normal picture.
struct ItemIcon: View {
    @EnvironmentObject var m: AppModel
    let url: URL
    let size: CGFloat
    var height: CGFloat? = nil
    var body: some View {
        if let hex = m.folderColorHex(url) {
            FolderGlyph(hex: hex)
                .padding((height ?? size) * 0.1)
                .frame(width: size, height: height ?? size)
        } else {
            ThumbView(url: url, size: size, height: height)
        }
    }
}

// MARK: - Color Studio (inside the colour dialog)

struct ColorStudio: View {
    @EnvironmentObject var m: AppModel
    @Binding var hex: String
    @State private var palette = NourPalettes.all[0].0
    @State private var h: Double = 0.58
    @State private var s: Double = 0.55
    @State private var b: Double = 0.75
    @State private var hexText = ""

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            // palette switch
            HStack(spacing: 6) {
                ForEach(NourPalettes.all, id: \.0) { p in
                    Chip(title: p.0, on: palette == p.0) { palette = p.0 }
                }
            }
            swatches(NourPalettes.all.first { $0.0 == palette }?.1 ?? [])

            if !m.settings.recentColors.isEmpty {
                SectionLabel(text: "Recent")
                swatches(m.settings.recentColors)
            }

            SectionLabel(text: "Any color").padding(.top, 2)
            HStack(alignment: .top, spacing: 14) {
                SBField(h: h, s: $s, b: $b) { apply() }
                    .frame(width: 210, height: 120)
                VStack(alignment: .leading, spacing: 10) {
                    HueSlider(h: $h) { apply() }.frame(height: 18)
                    HStack(spacing: 8) {
                        Text("Hex").font(NFont.ui(12)).foregroundStyle(m.p.muted)
                        TextField("#3A7BD5", text: $hexText)
                            .textFieldStyle(.plain).font(NFont.ui(13).monospaced())
                            .padding(.horizontal, 10).frame(height: 32)
                            .background(RoundedRectangle(cornerRadius: m.p.r(10)).fill(m.p.surface))
                            .overlay(RoundedRectangle(cornerRadius: m.p.r(10)).strokeBorder(m.p.border, lineWidth: 1.2))
                            .onSubmit { useHexText() }
                            .frame(width: 120)
                    }
                    Text("Type a code and press Return, or pick in the field.")
                        .font(NFont.ui(11)).foregroundStyle(m.p.muted).fixedSize(horizontal: false, vertical: true)
                }
            }
        }
        .onAppear { syncFrom(hex) }
        .onChange(of: hex) { _, v in if v != Hex.fromHSB(h, s, b) { syncFrom(v) } }
    }

    private func swatches(_ list: [String]) -> some View {
        HStack(spacing: 7) {
            ForEach(list, id: \.self) { c in
                Button { hex = c } label: {
                    Circle().fill(Hex.color(c) ?? .gray)
                        .overlay(Circle().strokeBorder(m.p.border, lineWidth: 1))
                        .overlay(Circle().strokeBorder(m.p.text, lineWidth: hex == c ? 2.5 : 0).padding(-3))
                        .frame(width: 22, height: 22)
                }
                .buttonStyle(.plain)
                .help(c)
            }
        }
    }

    private func apply() {
        hex = Hex.fromHSB(h, s, b)
        hexText = hex
    }

    private func useHexText() {
        var t = hexText.trimmingCharacters(in: .whitespaces).uppercased()
        if !t.hasPrefix("#") { t = "#" + t }
        if Hex.ns(t) != nil { hex = t }
    }

    private func syncFrom(_ v: String) {
        hexText = v
        if let (hh, ss, bb) = Hex.hsb(v) {
            if ss > 0.02 { h = hh }
            s = ss
            b = bb
        }
    }
}

/// Saturation (left → right) and brightness (bottom → top) for the current hue.
struct SBField: View {
    let h: Double
    @Binding var s: Double
    @Binding var b: Double
    let changed: () -> Void
    var body: some View {
        GeometryReader { g in
            ZStack {
                Color(nsColor: NSColor(deviceHue: h, saturation: 1, brightness: 1, alpha: 1))
                LinearGradient(colors: [.white, .white.opacity(0)], startPoint: .leading, endPoint: .trailing)
                LinearGradient(colors: [.black.opacity(0), .black], startPoint: .top, endPoint: .bottom)
                Circle().strokeBorder(.white, lineWidth: 2.5)
                    .background(Circle().strokeBorder(.black.opacity(0.35), lineWidth: 1).padding(-1))
                    .frame(width: 16, height: 16)
                    .position(x: s * g.size.width, y: (1 - b) * g.size.height)
            }
            .clipShape(RoundedRectangle(cornerRadius: 10, style: .continuous))
            .contentShape(Rectangle())
            .gesture(DragGesture(minimumDistance: 0).onChanged { v in
                s = min(1, max(0, v.location.x / g.size.width))
                b = min(1, max(0, 1 - v.location.y / g.size.height))
                changed()
            })
        }
    }
}

struct HueSlider: View {
    @Binding var h: Double
    let changed: () -> Void
    var body: some View {
        GeometryReader { g in
            ZStack(alignment: .leading) {
                LinearGradient(colors: stride(from: 0.0, through: 1.0, by: 1.0 / 12).map {
                    Color(nsColor: NSColor(deviceHue: $0, saturation: 1, brightness: 1, alpha: 1))
                }, startPoint: .leading, endPoint: .trailing)
                .clipShape(Capsule())
                Circle().fill(.white).shadow(color: .black.opacity(0.3), radius: 1.5)
                    .frame(width: g.size.height + 2, height: g.size.height + 2)
                    .offset(x: h * (g.size.width - g.size.height))
            }
            .contentShape(Rectangle())
            .gesture(DragGesture(minimumDistance: 0).onChanged { v in
                h = min(1, max(0, v.location.x / g.size.width))
                changed()
            })
        }
    }
}
