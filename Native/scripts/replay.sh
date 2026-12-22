#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
sdk="${1:?Pass the directory containing LiveKitWebRTC.framework}"
swiftc -parse-as-library -emit-module -emit-module-path "$tmp/LiveCore.swiftmodule" -module-name LiveCore -emit-object Sources/LiveCore/Session.swift -o "$tmp/core.o"
swiftc -parse-as-library -I "$tmp" -F "$sdk" -framework LiveKitWebRTC -Xlinker -rpath -Xlinker "$sdk" -D REPLAY Sources/Skyfall/{Audio,Desktop,Screen,Service}.swift Checks/Replay.swift "$tmp/core.o" -o "$tmp/replay"
"$tmp/replay"
