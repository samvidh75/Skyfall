#!/bin/bash
set -euo pipefail
[[ $# == 2 ]] || { echo "Pass two distinct locally signed Bossmouse.app bundles." >&2; exit 2; }
pin=$(cat "$HOME/Library/Application Support/Skyfall/LocalSigning/fingerprint")
[[ "$pin" =~ ^[0-9A-Fa-f]{40}$ ]]
rule() { codesign -dr - "$1" 2>&1 | sed -n 's/^designated => //p'; }
hash() { codesign -dv --verbose=4 "$1" 2>&1 | sed -n 's/^CDHash=//p'; }
for app in "$@"; do
  codesign --verify --deep --strict -R="identifier \"ai.skyfall.desktop\" and certificate leaf = H\"$pin\"" "$app"
  [[ -n "$(hash "$app")" && -n "$(rule "$app")" ]]
  echo "Version $(plutil -extract CFBundleShortVersionString raw "$app/Contents/Info.plist") CDHash $(hash "$app")"
done
[[ "$(hash "$1")" != "$(hash "$2")" ]] || { echo "Both builds have identical hashes"; exit 1; }
[[ "$(rule "$1")" == "$(rule "$2")" ]]
codesign --verify --strict -R="$(rule "$1")" "$2"
codesign --verify --strict -R="$(rule "$2")" "$1"
echo "Mutually compatible signing requirements verified"
