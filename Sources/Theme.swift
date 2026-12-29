import SwiftUI
import AppKit
import UniformTypeIdentifiers

// Nour Standard V6.0 tokens (soft grey) and the optional Photoshop Style.
// Every colour in the app comes from here: no new greys, no new accent.

extension Color {
    init(hex: UInt32, alpha: Double = 1) {
        self.init(.sRGB,
                  red: Double((hex >> 16) & 0xff) / 255,
                  green: Double((hex >> 8) & 0xff) / 255,
                  blue: Double(hex & 0xff) / 255,
                  opacity: alpha)
    }
}

struct Palette {
    var bg: Color
    var surface: Color
    var surfaceAlt: Color
    var inset: Color
    var border: Color
    var borderStrong: Color
    var text: Color
    var muted: Color
    var accent: Color
    var accentLight: Color
    var accentHover: Color
    var accentPressed: Color
    var accentBorder: Color
    var accentText: Color
    var accentSoft: Color
    var canvas: Color
    var selectedBorder: Color
    var dark: Bool
    var corner: CGFloat          // 1 = Nour Standard corners, smaller = Photoshop Style
    var nsBackground: NSColor

    var nsCanvas: NSColor {
        dark ? NSColor(srgbRed: 0x1e / 255, green: 0x1e / 255, blue: 0x1e / 255, alpha: 1)
             : NSColor(srgbRed: 0xe4 / 255, green: 0xe6 / 255, blue: 0xe8 / 255, alpha: 1)
    }

    /// Problems, and the Properties item of the menus.
    var danger: Color { dark ? Color(hex: 0xFF6B5A) : Color(hex: 0xC0392B) }

    func r(_ value: CGFloat) -> CGFloat { dark ? max(3, min(6, value * corner)) : value }

    static let standard = Palette(
        bg: Color(hex: 0xf1f3f5), surface: .white, surfaceAlt: Color(hex: 0xf7f8f9),
        inset: Color(hex: 0xe8ebee), border: Color(hex: 0xd3d8dd), borderStrong: Color(hex: 0xb7bdc3),
        text: Color(hex: 0x2a2f35), muted: Color(hex: 0x6b727a),
        accent: Color(hex: 0x8f959b), accentLight: Color(hex: 0x999fa5), accentHover: Color(hex: 0x9aa0a6),
        accentPressed: Color(hex: 0x82888e), accentBorder: Color(hex: 0x868c92), accentText: .white,
        accentSoft: Color(hex: 0xe3e6e9), canvas: Color(hex: 0xe4e6e8), selectedBorder: Color(hex: 0x868c92),
        dark: false, corner: 1,
        nsBackground: NSColor(srgbRed: 0xf1 / 255, green: 0xf3 / 255, blue: 0xf5 / 255, alpha: 1))

    static let photoshop = Palette(
        bg: Color(hex: 0x262626), surface: Color(hex: 0x323232), surfaceAlt: Color(hex: 0x383838),
        inset: Color(hex: 0x2a2a2a), border: Color(hex: 0x4b4b4b), borderStrong: Color(hex: 0x5e5e5e),
        text: Color(hex: 0xe1e1e1), muted: Color(hex: 0xa6a6a6),
        accent: Color(hex: 0x378ef0), accentLight: Color(hex: 0x4b9cf5), accentHover: Color(hex: 0x4b9cf5),
        accentPressed: Color(hex: 0x2680eb), accentBorder: Color(hex: 0x2680eb), accentText: .white,
        accentSoft: Color(hex: 0x2b4c75), canvas: Color(hex: 0x1e1e1e), selectedBorder: Color(hex: 0x378ef0),
        dark: true, corner: 0.3,
        nsBackground: NSColor(srgbRed: 0x26 / 255, green: 0x26 / 255, blue: 0x26 / 255, alpha: 1))
}

enum NFont {
    private static let hasInter = NSFont(name: "Inter", size: 13) != nil   // looked up once, not for every text

    static func ui(_ size: CGFloat = 13, _ weight: Font.Weight = .regular) -> Font {
        if hasInter {
            return Font.custom("Inter", size: size).weight(weight)
        }
        return .system(size: size, weight: weight)
    }
    static func headline(_ size: CGFloat) -> Font { Font.custom("Georgia", size: size) }
}

// MARK: - Small building blocks

/// Spaced capitals in muted grey: section labels and eyebrows.
struct SectionLabel: View {
    @EnvironmentObject var m: AppModel
    let text: String
    var eyebrow = false
    var body: some View {
        Text(text.uppercased())
            .font(NFont.ui(11, eyebrow ? .semibold : .bold))
            .tracking(eyebrow ? 2.6 : 2.0)
            .foregroundStyle(m.p.muted)
            .lineLimit(1)
    }
}

struct Pill: View {
    @EnvironmentObject var m: AppModel
    let text: String
    var body: some View {
        Text(text.uppercased())
            .font(NFont.ui(10.5, .bold))
            .tracking(1.6)
            .foregroundStyle(m.p.text.opacity(0.85))
            .padding(.horizontal, 10).frame(height: 24)
            .background(RoundedRectangle(cornerRadius: m.p.r(8)).fill(m.p.inset))
    }
}

/// White rounded panel with a hairline border.
struct PanelBackground: ViewModifier {
    @EnvironmentObject var m: AppModel
    var radius: CGFloat = 20
    func body(content: Content) -> some View {
        content
            .background(RoundedRectangle(cornerRadius: m.p.r(radius), style: .continuous).fill(m.p.surface))
            .clipShape(RoundedRectangle(cornerRadius: m.p.r(radius), style: .continuous))
            .overlay(RoundedRectangle(cornerRadius: m.p.r(radius), style: .continuous)
                .strokeBorder(m.p.border, lineWidth: 1))
    }
}

extension View {
    func nourPanel(_ radius: CGFloat = 20) -> some View { modifier(PanelBackground(radius: radius)) }
}

/// Quiet button: white with a 1.2px border on bars and panels, inset grey inside dialogs.
struct QuietButton: View {
    @EnvironmentObject var m: AppModel
    let title: String
    var icon: String? = nil
    var inset = false
    var on = false
    var compact = false
    var enabled = true
    let action: () -> Void
    @State private var hover = false

    var body: some View {
        Button(action: action) {
            HStack(spacing: 6) {
                if let icon { Image(systemName: icon).font(.system(size: compact ? 11 : 12, weight: .semibold)) }
                if !title.isEmpty { Text(title).font(NFont.ui(compact ? 12 : 13, .semibold)).lineLimit(1) }
            }
            .foregroundStyle(m.p.text.opacity(enabled ? 1 : 0.35))
            .padding(.horizontal, title.isEmpty ? 0 : (compact ? 10 : 14))
            .frame(minWidth: title.isEmpty ? (compact ? 28 : 32) : nil)
            .frame(height: compact ? 28 : 32)
            .background(RoundedRectangle(cornerRadius: m.p.r(compact ? 9 : 12), style: .continuous).fill(fill))
            .overlay(RoundedRectangle(cornerRadius: m.p.r(compact ? 9 : 12), style: .continuous)
                .strokeBorder(stroke, lineWidth: on ? 1.5 : (inset ? 0 : 1.2)))
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .disabled(!enabled)
        .onHover { hover = $0 }
    }

    private var fill: Color {
        if on { return m.p.accentSoft }
        if inset { return hover && enabled ? m.p.accentSoft : m.p.inset }
        return hover && enabled ? m.p.surfaceAlt : m.p.surface
    }
    private var stroke: Color {
        if on { return m.p.accentBorder }
        if inset { return .clear }
        return hover && enabled ? m.p.borderStrong : m.p.border
    }
}

/// The one main action of a window: soft grey card, white text, white circle icon on the left.
struct CardButton: View {
    @EnvironmentObject var m: AppModel
    let title: String
    let icon: String
    var enabled = true
    let action: () -> Void
    @State private var hover = false
    @State private var pressed = false

    var body: some View {
        Button(action: action) {
            HStack(spacing: 10) {
                ZStack {
                    Circle().fill(m.p.dark ? Color.white.opacity(0.95) : .white)
                    Image(systemName: icon).font(.system(size: 11, weight: .bold)).foregroundStyle(m.p.accent)
                }
                .frame(width: 22, height: 22)
                Text(title).font(NFont.ui(13, .semibold)).foregroundStyle(m.p.accentText).lineLimit(1)
            }
            .padding(.leading, 9).padding(.trailing, 16)
            .frame(height: 38)
            .background(
                RoundedRectangle(cornerRadius: m.p.r(14), style: .continuous)
                    .fill(LinearGradient(colors: hover ? [m.p.accentHover, m.p.accentHover] : [m.p.accentLight, m.p.accent],
                                         startPoint: .top, endPoint: .bottom))
            )
            .overlay(RoundedRectangle(cornerRadius: m.p.r(14), style: .continuous).strokeBorder(m.p.accentBorder, lineWidth: 1))
            .opacity(enabled ? 1 : 0.5)
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .disabled(!enabled)
        .onHover { hover = $0 }
    }
}

/// Segmented switch on an inset grey track; the active part is filled with the card grey.
struct SegmentedSwitch<T: Hashable>: View {
    @EnvironmentObject var m: AppModel
    let options: [(T, String, String?)]   // value, title, SF symbol
    let selected: T
    var height: CGFloat = 36
    var iconOnly = false
    let pick: (T) -> Void

    var body: some View {
        HStack(spacing: 3) {
            ForEach(Array(options.enumerated()), id: \.offset) { _, opt in
                let isOn = opt.0 == selected
                Button { pick(opt.0) } label: {
                    HStack(spacing: 6) {
                        if let icon = opt.2 { Image(systemName: icon).font(.system(size: 12, weight: .semibold)) }
                        if !iconOnly { Text(opt.1).font(NFont.ui(13, .semibold)) }
                    }
                    .foregroundStyle(isOn ? m.p.accentText : m.p.text.opacity(0.8))
                    .padding(.horizontal, iconOnly ? 10 : 16)
                    .frame(height: height - 6)
                    .background(RoundedRectangle(cornerRadius: m.p.r(10), style: .continuous)
                        .fill(isOn ? AnyShapeStyle(LinearGradient(colors: [m.p.accentLight, m.p.accent], startPoint: .top, endPoint: .bottom)) : AnyShapeStyle(Color.clear)))
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .help(opt.1)
            }
        }
        .padding(3)
        .background(RoundedRectangle(cornerRadius: m.p.r(13), style: .continuous).fill(m.p.inset))
        .overlay(RoundedRectangle(cornerRadius: m.p.r(13), style: .continuous).strokeBorder(m.p.border.opacity(0.6), lineWidth: 1))
    }
}

/// Filter chip (kind filter, search scope).
struct Chip: View {
    @EnvironmentObject var m: AppModel
    let title: String
    var count: Int? = nil
    var icon: String? = nil
    let on: Bool
    let action: () -> Void
    @State private var hover = false
    var body: some View {
        Button(action: action) {
            HStack(spacing: 5) {
                if let icon { Image(systemName: icon).font(.system(size: 10.5, weight: .semibold)) }
                Text(title).font(NFont.ui(12, .semibold))
                if let count { Text("\(count)").font(NFont.ui(11, .medium)).foregroundStyle(on ? m.p.accentText.opacity(0.85) : m.p.muted) }
            }
            .foregroundStyle(on ? m.p.accentText : m.p.text.opacity(0.85))
            .padding(.horizontal, 11).frame(height: 26)
            .background(RoundedRectangle(cornerRadius: m.p.r(10), style: .continuous)
                .fill(on ? m.p.accent : (hover ? m.p.accentSoft : m.p.inset)))
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .onHover { hover = $0 }
    }
}

/// Hairline divider.
struct Hairline: View {
    @EnvironmentObject var m: AppModel
    var vertical = false
    var body: some View {
        Rectangle().fill(m.p.border).frame(width: vertical ? 1 : nil, height: vertical ? nil : 1)
    }
}

/// Wraps its children onto as many lines as needed (used by the bottom selection strip).
struct FlowLayout: Layout {
    var spacing: CGFloat = 6
    var lineSpacing: CGFloat = 6

    func sizeThatFits(proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize {
        let width = proposal.width ?? 10_000
        var x: CGFloat = 0, y: CGFloat = 0, lineH: CGFloat = 0, maxX: CGFloat = 0
        for v in subviews {
            let s = v.sizeThatFits(.unspecified)
            if x > 0 && x + s.width > width { x = 0; y += lineH + lineSpacing; lineH = 0 }
            x += s.width + spacing
            maxX = max(maxX, x - spacing)
            lineH = max(lineH, s.height)
        }
        return CGSize(width: min(maxX, width), height: y + lineH)
    }

    func placeSubviews(in bounds: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        var x = bounds.minX, y = bounds.minY, lineH: CGFloat = 0
        for v in subviews {
            let s = v.sizeThatFits(.unspecified)
            if x > bounds.minX && x + s.width > bounds.maxX { x = bounds.minX; y += lineH + lineSpacing; lineH = 0 }
            v.place(at: CGPoint(x: x, y: y), proposal: ProposedViewSize(s))
            x += s.width + spacing
            lineH = max(lineH, s.height)
        }
    }
}

/// Makes a folder accept dropped files: highlights while a drag hovers over it,
/// says in the status line what will happen, and moves (⌥ copies) the files in.
struct FolderDropTarget: ViewModifier {
    @EnvironmentObject var m: AppModel
    let folder: URL?
    var radius: CGFloat = 9
    @State private var on = false

    func body(content: Content) -> some View {
        if let folder {
            content
                .overlay(
                    RoundedRectangle(cornerRadius: m.p.r(radius), style: .continuous)
                        .fill(m.p.accentSoft.opacity(on ? 0.55 : 0))
                        .overlay(RoundedRectangle(cornerRadius: m.p.r(radius), style: .continuous)
                            .strokeBorder(m.p.accentBorder, lineWidth: on ? 2 : 0))
                        .allowsHitTesting(false)
                )
                .onDrop(of: [UTType.fileURL], isTargeted: $on) { providers in
                    DropKit.urls(providers) { m.dropFiles($0, into: folder) }
                    return true
                }
                .onChange(of: on) { _, now in
                    if now { m.status = "Release to move into “\(folder.lastPathComponent)” · hold ⌥ Option to copy" }
                }
        } else {
            content
        }
    }
}

extension View {
    func folderDrop(_ folder: URL?, radius: CGFloat = 9) -> some View { modifier(FolderDropTarget(folder: folder, radius: radius)) }
}
