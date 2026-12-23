#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
# Local rebuilds always reuse the pinned identity. Release signing must be explicit.
if [[ -z "${SIGN_ID:-}" && "${ALLOW_ADHOC:-0}" != 1 ]]; then
  SIGN_ID=local
fi
if [[ "${SIGN_ID:-}" == "-" && "${ALLOW_ADHOC:-0}" != 1 ]]; then
  echo "Ad hoc signing requires explicit ALLOW_ADHOC=1." >&2
  exit 2
fi
build="${BUILD:-$PWD/.build/release-native}"
archive="${RTC_ARCHIVE:-$build/rtc.zip}"
mkdir -p "$build"
if [[ ! -f "$archive" ]]; then
  curl -fLS --retry 3 https://github.com/livekit/webrtc-xcframework/releases/download/150.7871.10/LiveKitWebRTC.xcframework.zip -o "$archive.part"
  mv "$archive.part" "$archive"
fi
echo "8a521ec9ce843b143310c92260077717d3ddb4df82c21f3d99da92c455b7dd60  $archive" | shasum -a 256 -c -
stage=$(mktemp -d "$build/stage.XXXXXX")
unzip -q "$archive" '*macos-*/*' -d "$stage"
sdk="$stage/LiveKitWebRTC.xcframework/macos-arm64_x86_64"
app="$stage/Bossmouse.app"
mkdir -p "$app/Contents/"{MacOS,Frameworks,Resources}
flags=(-parse-as-library -O -swift-version 5 -target arm64-apple-macos14.0 -j 2)
swiftc "${flags[@]}" -emit-module -emit-module-path "$stage/LiveCore.swiftmodule" -emit-object Sources/LiveCore/Session.swift -module-name LiveCore -o "$stage/Core.o"
swiftc "${flags[@]}" -I "$stage" -F "$sdk" -framework LiveKitWebRTC -Xlinker -rpath -Xlinker @executable_path/../Frameworks Sources/Skyfall/*.swift "$stage/Core.o" -o "$app/Contents/MacOS/Bossmouse"
cp Resources/Skyfall-Info.plist "$app/Contents/Info.plist"
cp -R Resources/AppIcon.icns Resources/Notices "$app/Contents/Resources/"
framework="$app/Contents/Frameworks/LiveKitWebRTC.framework"
ditto "$sdk/LiveKitWebRTC.framework" "$framework"
rm -rf "$framework/"{Headers,Modules,Versions/A/Headers,Versions/A/Modules}
if [[ "${SIGN_ID:-}" == local ]]; then
  bash scripts/local-signing.sh sign "$app" Resources/Skyfall.entitlements
else
  sign=(codesign -f -s "${SIGN_ID:--}")
  if [[ "${SIGN_ID:--}" != "-" ]]; then sign+=(--options runtime); fi
  "${sign[@]}" "$framework"
  "${sign[@]}" --entitlements Resources/Skyfall.entitlements "$app"
fi
codesign --verify --deep --strict "$app"
ditto -c -k --keepParent "$app" "$stage/Bossmouse-Native.zip"
ditto -x -k "$stage/Bossmouse-Native.zip" "$stage/test"
codesign --verify --deep --strict "$stage/test/Bossmouse.app"
cp "$stage/Bossmouse-Native.zip" "$build/"
echo "$stage/test/Bossmouse.app"
