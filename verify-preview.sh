#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
w="${BUILD:-$PWD/.fusion}"
a="$w/Bossmouse.app"
codesign --verify --deep --strict "$a"
test -f "$a/Contents/Resources/Notices/Freefall-MIT.txt"
cmp LICENSE "$a/Contents/Resources/Notices/Freefall-MIT.txt"
out=$(mktemp -d "$w/test.XXXXXX")
ditto -c -k --keepParent "$a" "$out/Bossmouse.zip"
ditto -x -k "$out/Bossmouse.zip" "$out/extracted"
copy="$out/extracted/Bossmouse.app"
codesign --verify --deep --strict "$copy"
probe=$(uuidgen)
"$copy/Contents/MacOS/Bossmouse" --credential-probe "$probe" seed | grep -Fx 'credential-probe-seed-ok'
"$copy/Contents/MacOS/Bossmouse" --credential-probe "$probe" check | grep -Fx 'credential-probe-check-ok'
echo "Two-launch local dummy credential check passed"
"$copy/Contents/MacOS/Bossmouse" --self-test "$out/demo"
"$copy/Contents/Resources/brain/python/bin/python3" -I -B - "$out/demo/result.json" <<'PY'
import json,sys,importlib.util
from pathlib import Path
r=json.loads(Path(sys.argv[1]).read_text())
assert r['ok'] and r['brain_bundled'] and r['disclosure_gate_held'] and r['planned_steps'] > 0
assert not importlib.util.find_spec('freefall')
for name in ('brain.prompt','brain.loop','decide.local','audio.early','capture.gate','tasks','live.agent','act.executor','safety.gate','server.session'):
    assert importlib.util.find_spec('skyfall.'+name),name
# Exercise imported bytecode, including the macOS client with no explicit platform.
import asyncio
from unittest.mock import AsyncMock, patch
from skyfall.config import Config
from skyfall.server.session import Session
from skyfall import instant

async def check_pair():
    session = Session(Config(stt="parakeet:v3"))
    session.emit = AsyncMock()
    session.modes.add("background")
    session.mode = "background"
    with patch.object(session, "start_instant") as route:
        await session.listen(b"", transcript="Open clock and dictionary in the background.")
        route.assert_called_once()
        assert instant.plan(route.call_args.args[1], 100, 100) == ['open "Clock"', 'open "Dictionary"']
        session.owner = True
        await session.live_start("local:stream")
        assert session.live
        await session.listen(b"", transcript="Open YouTube")
        assert instant.plan(route.call_args.args[1], 100, 100) == ['open "https://www.youtube.com/"']
        await session.live_stop()
        await session.start("audit example.com 3000 URLs",user=True)
        assert route.call_args.args[1].kind == "site_audit"
    await session.close()

asyncio.run(check_pair())
print('Bundled components, background launch routing and demo OK')
PY
mv "$out/Bossmouse.zip" "$w/Bossmouse-1.0.0-local.zip"
