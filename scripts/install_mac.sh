#!/bin/bash
# Build this checkout and make it the only Bossmouse on this Mac:
#   bash scripts/install_mac.sh
# Every other copy goes to the Trash, after one question. Your key, memory and
# learned apps stay. An update of the same signed app keeps its permissions;
# otherwise the setup page is shown again.
set -euo pipefail

id=ai.skyfall.desktop
earlier=ai.skyfall.app  # the identifier of older builds
# The app was called Skyfall until December 2026. Its identifier stays, so that
# permissions, settings, the key and memory carry over.
apps=${SKYFALL_APPLICATIONS:-/Applications}  # another folder in the tests
target=$apps/Bossmouse.app

running() { pgrep -f '(Bossmouse|Skyfall)[^/]*\.app/Contents/MacOS/(Bossmouse|Skyfall)' || true; }
bundle_id() { plutil -extract CFBundleIdentifier raw "$1/Contents/Info.plist" 2>/dev/null || true; }

# What macOS ties permissions to: the same text means they still hold.
signature() { codesign -d -r- "$1" 2>/dev/null | sed -n 's/^#* *designated => //p' || true; }

copies() {  # every app with one of Bossmouse's identifiers, wherever it is, except this build
  {
    mdfind "kMDItemCFBundleIdentifier == '$id' || kMDItemCFBundleIdentifier == '$earlier'" 2>/dev/null || true
    find "$apps" "$HOME/Applications" "$HOME/Downloads" "$HOME/Desktop" \
      "$HOME/Library/Application Support/Skyfall" -maxdepth 3 \( -name 'Bossmouse*.app' -o -name 'Skyfall*.app' \) -prune 2>/dev/null || true
    find "$HOME" -maxdepth 4 -path "$HOME/Library" -prune -o \( -path '*/.fusion/Bossmouse.app' -o -path '*/.fusion/Skyfall.app' \) -print -prune 2>/dev/null || true
  } | sort -u | while IFS= read -r app; do
    case "$app" in "$built" | "$HOME/.Trash/"* | /Volumes/*) continue ;; esac
    [[ -d "$app" ]] || continue
    case "$(bundle_id "$app")" in "$id" | "$earlier") printf '%s\n' "$app" ;; esac
  done
}

main() {
  [[ "$(uname -s)" == Darwin && "$(uname -m)" == arm64 ]] || { echo "This needs an Apple silicon Mac." >&2; exit 1; }
  cd "$(dirname "$0")/.."
  local built old pid i keep=
  built="$(pwd -P)/.fusion/Bossmouse.app"

  # Build first. If that fails, nothing on this Mac has changed.
  if [[ ! -e "$HOME/Library/Keychains/skyfall-local-signing.keychain-db" ]]; then
    bash Native/scripts/local-signing.sh init
  fi
  PY=${PY:-python3.13} bash build-fusion.sh
  codesign --verify --deep --strict "$built"
  [[ "$(bundle_id "$built")" == "$id" ]] || { echo "The build is not Bossmouse. Nothing was changed." >&2; exit 1; }

  old=$(copies)
  if [[ ( "$old" == "$target" || "$old" == "$apps/Skyfall.app" ) && -n "$(signature "$built")" && "$(signature "$old")" == "$(signature "$built")" ]]; then
    keep=1
  fi
  if [[ -n "$old" ]]; then
    printf '\nThese copies of Bossmouse will move to the Trash:\n%s\n' "$old"
    read -r -p "Continue? [y/N] " answer
    [[ "$answer" == [yY]* ]] || { echo "Nothing was removed or installed."; exit 1; }
  fi

  # An old copy that is still running makes a new one close at once.
  if [[ -n "$(running)" ]]; then
    for name in "$id" "$earlier"; do osascript -e "tell application id \"$name\" to quit" >/dev/null 2>&1 || true; done
    for ((i = 0; i < 10; i++)); do [[ -z "$(running)" ]] && break; sleep 1; done
    for pid in $(running); do kill "$pid" 2>/dev/null || true; done
    sleep 1
    [[ -z "$(running)" ]] || { echo "Bossmouse is still running. Quit it from the menu bar, then run this again." >&2; exit 1; }
  fi

  if [[ -n "$old" ]]; then
    while IFS= read -r app; do
      osascript - "$app" >/dev/null <<'TRASH' || true
on run argv
  tell application "Finder" to delete (POSIX file (item 1 of argv) as alias)
end run
TRASH
      [[ ! -e "$app" ]] || { echo "Could not move $app to the Trash. Move it there in Finder, then run this again." >&2; exit 1; }
    done <<<"$old"
  fi

  ditto "$built" "$target"
  codesign --verify --deep --strict "$target"
  if [[ "$keep" && "$(defaults read "$id" confirmRisky 2>/dev/null)" != 0 ]]; then
    # Permissions hold, but the one approval for computer use was not given yet.
    defaults write "$id" onboarded -bool false
    defaults delete "$id" onboardingStep >/dev/null 2>&1 || true
    # A "Don't Allow" for Chrome is never asked again: let the setup ask afresh.
    tccutil reset AppleEvents "$id" >/dev/null 2>&1 || true
  fi
  if [[ -z "$keep" ]]; then
    # All copies share these settings, so a new one skips the setup an old one finished.
    defaults write "$id" onboarded -bool false
    defaults delete "$id" onboardingStep >/dev/null 2>&1 || true
    # macOS ties permissions to a copy's signature; stale ones look granted and do nothing.
    for service in Accessibility ScreenCapture Microphone AppleEvents; do tccutil reset "$service" "$id" >/dev/null 2>&1 || true; done
  fi

  open "$target"
  for ((i = 0; i < 15; i++)); do [[ -n "$(running)" ]] && break; sleep 1; done
  if pgrep -f "^$target/Contents/MacOS/Bossmouse" >/dev/null; then
    printf '\nInstalled and running: %s\nVersion from GitHub: %s\n' "$target" "$(git rev-parse --short HEAD)"
    [[ -z "$keep" ]] || echo "Your macOS permissions were kept."
  else
    echo "Installed in $target, but it is not running. Open it from Applications." >&2
    exit 1
  fi
}

main "$@"
