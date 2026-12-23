#!/bin/bash
# Developer ID distribution is separate from the local update channel.
set -euo pipefail
cd "$(dirname "$0")/../.."
id="${SKYFALL_SIGN_ID:-}"
[[ "$id" == "Developer ID Application: "* ]] && security find-identity -v -p codesigning | grep -Fq "\"$id\"" || {
  echo "Missing valid Developer ID Application identity. Local installation untouched." >&2
  exit 2
}
: "${SKYFALL_NOTARY_PROFILE:?Provide an existing notarytool profile}"
xcrun --find notarytool >/dev/null
xcrun --find stapler >/dev/null
export BUILD="${BUILD:-$PWD/.fusion-release}"
mkdir -p "$BUILD"
RELINK_ONLY=0 SKYFALL_RELEASE_STAGE=1 bash build-fusion.sh
a="$BUILD/Bossmouse.app"
if plutil -extract SkyfallLocalGemini raw "$a/Contents/Info.plist" >/dev/null 2>&1; then
  echo "Refusing to distribute a local credential build." >&2
  exit 1
fi
codesign --force --options runtime --timestamp --sign "$id" "$a/Contents/Frameworks/LiveKitWebRTC.framework"
"${PY:-python3}" scripts/dmg_brain.py sign --app "$a" --identity "$id" --work "$BUILD"
codesign --verify --deep --strict "$a"
ditto -c -k --keepParent "$a" "$BUILD/submission.zip"
xcrun notarytool submit "$BUILD/submission.zip" --keychain-profile "$SKYFALL_NOTARY_PROFILE" --wait
xcrun stapler staple "$a"
xcrun stapler validate "$a"
spctl -a -t exec -vv "$a"
ditto -c -k --keepParent "$a" "$BUILD/Bossmouse-DeveloperID.zip"
