#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
W=${BUILD:-"$PWD/.fusion"}
PY=${PY:-python3}
mkdir -p "$W"
app="$W/Bossmouse.app"
rm -rf "$W/Skyfall.app"  # a build from before the app was renamed
if [[ "${RELINK_ONLY:-0}" != 1 ]]; then
  "$PY" scripts/dmg_brain.py stage --app "$app" --cache "$W/cache"
fi
"$PY" - "$app" <<'CHECK'
import sys
from pathlib import Path
src = Path("src/skyfall")
dst, = Path(sys.argv[1]).glob("Contents/Resources/brain/python/lib/python*/site-packages/skyfall")
def sources(base):
    return {p.relative_to(base): p.read_bytes() for p in base.rglob("*.py")}
if sources(src) != sources(dst):
    sys.exit("Bundled planner differs from source. Rebuild with RELINK_ONLY=0.")
CHECK
# The staged runtime uses unchecked hash caches. Source equality alone
# cannot guarantee a relink runs this version of the app modules.
runtime="$app/Contents/Resources/brain/python"
"$runtime/bin/python3" -I -B -m compileall -q -f --invalidation-mode checked-hash \
  -s "$runtime" -p / "$runtime"/lib/python*/site-packages/skyfall
swift build --package-path app --scratch-path "$W/swift" -j 4 -c release --product SkyfallApp
lib="$W/swift/release"
rtc=${RTC_ARCHIVE:-"$W/rtc.zip"}
if [[ ! -f "$rtc" ]]; then
 curl -fLS --retry 3 https://github.com/livekit/webrtc-xcframework/releases/download/150.7871.10/LiveKitWebRTC.xcframework.zip -o "$rtc"
fi
echo "8a521ec9ce843b143310c92260077717d3ddb4df82c21f3d99da92c455b7dd60  $rtc" | shasum -a 256 -c -
unzip -oq "$rtc" '*macos-*/*' -d "$W"
sdk="$W/LiveKitWebRTC.xcframework/macos-arm64_x86_64"
mkdir -p "$app/Contents/"{MacOS,Frameworks,Resources}
flags=(-parse-as-library -O -swift-version 5 -target arm64-apple-macos14.0 -j 2)
swiftc "${flags[@]}" -emit-module -emit-module-path "$W/LiveCore.swiftmodule" -emit-object Native/Sources/LiveCore/Session.swift -module-name LiveCore -o "$W/Core.o"
swiftc "${flags[@]}" -I "$W" -I "$lib/Modules" -F "$sdk" -framework LiveKitWebRTC -Xlinker -rpath -Xlinker @executable_path/../Frameworks Native/Sources/Skyfall/*.swift "$W/Core.o" "$lib/libSkyfallApp.a" -o "$app/Contents/MacOS/Bossmouse"
cp Native/Resources/Skyfall-Info.plist "$app/Contents/Info.plist"
if [[ "${SKYFALL_RELEASE_STAGE:-0}" != 1 ]]; then
  plutil -insert SkyfallLocalGemini -bool YES "$app/Contents/Info.plist"
fi
res="$app/Contents/Resources"
cp -R Native/Resources/AppIcon.icns Native/Resources/Notices src/skyfall/model_picks.json "$res/"
cp LICENSE "$res/Notices/Freefall-MIT.txt"
framework="$app/Contents/Frameworks/LiveKitWebRTC.framework"
ditto "$sdk/LiveKitWebRTC.framework" "$framework"
rm -rf "$framework/"{Headers,Modules,Versions/A/Headers,Versions/A/Modules}
if [[ "${SKYFALL_RELEASE_STAGE:-0}" != 1 ]]; then
  PY="$PY" bash Native/scripts/local-signing.sh sign "$app" app/Resources/Skyfall.entitlements
  codesign --verify --deep --strict "$app"
  test "$(plutil -extract SkyfallLocalGemini raw "$app/Contents/Info.plist")" = true
fi
