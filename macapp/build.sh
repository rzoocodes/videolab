#!/bin/bash
# Builds VideoLab.app (menu-bar utility) and installs it into /Applications.
# The first launch installs the background upload-page service (launch agent local.videolab).
set -euo pipefail
cd "$(dirname "$0")"
B=build/VideoLab.app
rm -rf build && mkdir -p "$B/Contents/MacOS" "$B/Contents/Resources" build/icon.iconset
swiftc -O -o "$B/Contents/MacOS/VideoLab" VideoLab.swift
PY=${ICON_PY:-../.venv/bin/python}
"$PY" make_icon.py build/icon_1024.png
for s in 16 32 128 256 512; do
  sips -z $s $s build/icon_1024.png --out build/icon.iconset/icon_${s}x${s}.png >/dev/null
  sips -z $((s*2)) $((s*2)) build/icon_1024.png --out build/icon.iconset/icon_${s}x${s}@2x.png >/dev/null
done
iconutil -c icns build/icon.iconset -o "$B/Contents/Resources/AppIcon.icns"
cat > "$B/Contents/Info.plist" <<PL
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>VideoLab</string>
  <key>CFBundleDisplayName</key><string>VideoLab</string>
  <key>CFBundleIdentifier</key><string>local.videolab.app</string>
  <key>CFBundleExecutable</key><string>VideoLab</string>
  <key>CFBundleIconFile</key><string>AppIcon</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>1.0</string>
  <key>CFBundleVersion</key><string>1</string>
  <key>LSMinimumSystemVersion</key><string>13.0</string>
  <key>LSUIElement</key><true/>
  <key>NSPhotoLibraryUsageDescription</key><string>VideoLab shows your photos and videos in Library → Media so you can import them into a channel.</string>
  <key>LSApplicationCategoryType</key><string>public.app-category.utilities</string>
  <key>NSHighResolutionCapable</key><true/>
  <key>CFBundleDocumentTypes</key><array><dict>
    <key>CFBundleTypeName</key><string>Video</string>
    <key>CFBundleTypeRole</key><string>Editor</string>
    <key>LSHandlerRank</key><string>Alternate</string>
    <key>LSItemContentTypes</key><array><string>public.movie</string><string>public.mpeg-4</string><string>com.apple.quicktime-movie</string></array>
  </dict><dict>
    <key>CFBundleTypeName</key><string>Insta360 video</string>
    <key>CFBundleTypeRole</key><string>Editor</string>
    <key>LSHandlerRank</key><string>Alternate</string>
    <key>CFBundleTypeExtensions</key><array><string>insv</string><string>lrv</string></array>
  </dict></array>
</dict></plist>
PL
codesign --force --deep -s - "$B"
pkill -x VideoLab 2>/dev/null || true
rm -rf /Applications/VideoLab.app
cp -R "$B" /Applications/
/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister -f /Applications/VideoLab.app
mdimport /Applications/VideoLab.app 2>/dev/null || true
open /Applications/VideoLab.app
rm -rf build  # keep only the /Applications copy (no duplicate in Spotlight)
echo "installed /Applications/VideoLab.app"
