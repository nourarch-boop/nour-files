#!/bin/zsh
# Builds "Nour Files.app" into ~/Applications and signs it for this Mac.
# Signing with the Apple Development certificate (when present) keeps macOS folder
# permissions across rebuilds; without it the app is signed ad-hoc.
set -e
cd "$(dirname "$0")"
APP="$HOME/Applications/Nour Files.app"
VERSION="1.0"

mkdir -p build
# App icon: design B "Nour Grey" from tools/globe-icons.swift (chosen by Nour, 2026-11-28).
ICON_DESIGN="B"
if [[ ! -f build/AppIcon.icns || tools/globe-icons.swift -nt build/AppIcon.icns || "$(cat build/icon-design.txt 2>/dev/null)" != "$ICON_DESIGN" ]]; then
  rm -rf build/AppIcon.iconset
  swift tools/globe-icons.swift iconset "$ICON_DESIGN" build/AppIcon.iconset
  iconutil -c icns build/AppIcon.iconset -o build/AppIcon.icns
  echo "$ICON_DESIGN" > build/icon-design.txt
fi

swiftc -O -swift-version 5 -target arm64-apple-macos14 \
  -framework AppKit -framework SwiftUI -framework Quartz -framework QuickLookThumbnailing \
  -framework AVFoundation -framework UniformTypeIdentifiers \
  -o build/NourFiles Sources/*.swift

rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp build/NourFiles "$APP/Contents/MacOS/NourFiles"
cp build/AppIcon.icns "$APP/Contents/Resources/AppIcon.icns"
cat > "$APP/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key><string>Nour Files</string>
  <key>CFBundleDisplayName</key><string>Nour Files</string>
  <key>CFBundleIdentifier</key><string>com.richmind.nour-files</string>
  <key>CFBundleExecutable</key><string>NourFiles</string>
  <key>CFBundleIconFile</key><string>AppIcon</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>$VERSION</string>
  <key>CFBundleVersion</key><string>1</string>
  <key>LSMinimumSystemVersion</key><string>14.0</string>
  <key>LSApplicationCategoryType</key><string>public.app-category.productivity</string>
  <key>NSHighResolutionCapable</key><true/>
  <key>NSDesktopFolderUsageDescription</key><string>Nour Files shows and previews the files on your Desktop.</string>
  <key>NSDocumentsFolderUsageDescription</key><string>Nour Files shows and previews the files in your Documents.</string>
  <key>NSDownloadsFolderUsageDescription</key><string>Nour Files shows and previews the files in your Downloads.</string>
  <key>NSRemovableVolumesUsageDescription</key><string>Nour Files shows the files on your external drives.</string>
  <key>NSNetworkVolumesUsageDescription</key><string>Nour Files shows the files on network drives.</string>
  <key>NSHumanReadableCopyright</key><string>Richmind</string>
  <key>UTExportedTypeDeclarations</key>
  <array>
    <dict>
      <key>UTTypeIdentifier</key><string>com.richmind.nour-files.favorite</string>
      <key>UTTypeDescription</key><string>Nour Files favorite</string>
      <key>UTTypeConformsTo</key><array><string>public.data</string></array>
    </dict>
  </array>
</dict>
</plist>
PLIST

# Never sign with a revoked certificate: macOS treats that as malware and moves the app to the Trash.
IDENTITY=$(security find-identity -v -p codesigning 2>/dev/null | grep "Apple Development" | grep -v -i "revoked" | head -1 | awk '{print $2}')
if [[ -n "$IDENTITY" ]]; then
  codesign --force --sign "$IDENTITY" --identifier com.richmind.nour-files "$APP"
else
  codesign --force --sign - "$APP"
fi
codesign --verify --strict "$APP"
# let Finder and the Dock pick up a changed icon
touch "$APP"
/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister -f "$APP" >/dev/null 2>&1 || true
echo "Built: $APP"
