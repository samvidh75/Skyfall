#!/bin/bash
# Local machine only. Never use this Keychain or its files in a release pipeline.
set -euo pipefail
set +x
umask 077
dir="$HOME/Library/Application Support/Skyfall/LocalSigning"
kc="$HOME/Library/Keychains/skyfall-local-signing.keychain-db"
name="Skyfall Local Development"  # the certificate already in the keychain
die() { echo "$*" >&2; exit 1; }
[[ "$kc" != *'"'* && "$kc" != *$'\n'* ]] || die "Unsupported keychain path."
[[ ! -L "$dir" && ! -L "$kc" ]] || die "Unexpected symlink."
mkdir -p "$dir"
chmod 700 "$dir"
# Use stdin for secret parameters rather than exposing them in process arguments.
private_cmd() {
  printf '%s\n' "$1" | /usr/bin/security -i >/dev/null 2>&1
}
fingerprint() {
  /usr/bin/security find-certificate -c "$name" -Z "$kc" | awk '/SHA-1 hash:/{print $3}'
}
if [[ "${1:-}" == init ]]; then
  [[ ! -e "$kc" && ! -e "$dir/unlock" && ! -e "$dir/fingerprint" ]] || die "Existing identity or partial setup found. Refusing to replace it."
  temp=$(mktemp -d "$dir/tmp.XXXXXXXX")
  trap 'rm -rf "$temp"' EXIT
  cat > "$temp/cert.cnf" <<CONF
[req]
prompt=no
distinguished_name=dn
x509_extensions=ext
[dn]
CN=$name
[ext]
basicConstraints=critical,CA:false
keyUsage=critical,digitalSignature
extendedKeyUsage=critical,codeSigning
CONF
  openssl rand -hex 32 > "$dir/unlock"
  openssl rand -hex 32 > "$temp/p12pass"
  openssl rand -hex 32 > "$temp/pempass"
  openssl req -newkey rsa:3072 -x509 -days 3650 -config "$temp/cert.cnf" -keyout "$temp/key" -passout file:"$temp/pempass" -out "$temp/cert" 2>"$temp/log"
  legacy=()
  if [[ "$(openssl version)" == OpenSSL\ 3* ]]; then legacy=(-legacy); fi
  openssl pkcs12 -export ${legacy[@]+"${legacy[@]}"} -name "$name" -inkey "$temp/key" -in "$temp/cert" -passin file:"$temp/pempass" -passout file:"$temp/p12pass" -out "$temp/id.p12"
  pass=$(cat "$dir/unlock")
  private_cmd "create-keychain -p $pass \"$kc\""
  [[ -f "$kc" ]] || die "Could not create dedicated keychain."
  chmod 600 "$kc"
  private_cmd "unlock-keychain -p $pass \"$kc\""
  security set-keychain-settings -lut 180 "$kc"
  private_cmd "import \"$temp/id.p12\" -x -k \"$kc\" -P $(cat "$temp/p12pass") -T /usr/bin/codesign"
  private_cmd "set-key-partition-list -S apple-tool:,apple: -s -k $pass \"$kc\""
  expected=$(openssl x509 -in "$temp/cert" -noout -fingerprint -sha1 | cut -d= -f2 | tr -d :)
  [[ "$(fingerprint)" == "$expected" ]] || die "Certificate import failed."
  printf '%s\n' "$expected" > "$dir/fingerprint"
  security lock-keychain "$kc"
  echo "Created dedicated signing certificate $expected"
  exit 0
fi
[[ "${1:-}" == sign && $# == 3 ]] || die "Usage: local-signing.sh init | sign APP ENTITLEMENTS"
[[ -f "$kc" && -f "$dir/unlock" && -f "$dir/fingerprint" ]] || die "Missing persistent local identity. Run scripts/local-signing.sh init only for first setup."
[[ $(stat -f %Lp "$dir/unlock") == 600 ]] || die "Signing password must be owner-only."
app=$2
[[ $(plutil -extract CFBundleIdentifier raw "$app/Contents/Info.plist") == ai.skyfall.desktop ]] || die "Unexpected app identifier."
pass=$(cat "$dir/unlock")
[[ "$pass" =~ ^[0-9a-f]{64}$ ]] || die "Invalid keychain unlock file."
private_cmd "unlock-keychain -p $pass \"$kc\""
trap 'security lock-keychain "$kc"' EXIT
id=$(fingerprint)
[[ "$id" =~ ^[0-9A-Fa-f]{40}$ && "$id" == "$(cat "$dir/fingerprint")" ]] || die "Unexpected signing identity."
sign=(/usr/bin/codesign --force --keychain "$kc" --timestamp=none --sign "$id")
"${PY:-python3}" - "$app" "${sign[@]}" <<'SIGN'
import sys, subprocess
from pathlib import Path
from scripts.dmg_brain import macho_files
libs, exes = macho_files(Path(sys.argv[1]) / "Contents/Resources/brain")
assert libs and exes
for files in (libs, exes):
    for i in range(0,len(files),48):
        subprocess.run(sys.argv[2:]+files[i:i+48], check=True)
SIGN
"${sign[@]}" "$app/Contents/Frameworks/LiveKitWebRTC.framework"
req="identifier \"ai.skyfall.desktop\" and certificate leaf = H\"$id\""
"${sign[@]}" -r="designated => $req" --entitlements "$3" "$app"
codesign --verify --strict --deep -R="$req" "$app"
