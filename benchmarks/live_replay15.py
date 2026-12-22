"""Mac offline replay. Run with the app's bundled Python and installed Parakeet."""

import asyncio
import subprocess
import tempfile
import time
import wave
from pathlib import Path
from unittest.mock import AsyncMock
from skyfall.server.session import Session
from skyfall.config import Config


async def test(folder):
    s = Session(Config(stt="parakeet:v3", stt_language="en"))
    s.mode = "background"
    s.modes.add("background")
    s.owner = True
    s.emit = AsyncMock()

    async def command(text, **kw):
        routes.append((round(time.monotonic() - start, 3), text))

    s.start = command
    try:
        for i, v in enumerate(["Aman (English (India))", "Daniel", "Karen", "Samantha"]):
            aiff = folder / f"{i}.aiff"
            wav = folder / f"{i}.wav"
            subprocess.run(
                ["say", "-v", v, "-r", "170", "-o", aiff, "Open YouTube and then play the Dune three movie trailer"],
                check=True,
            )
            subprocess.run(["afconvert", "-f", "WAVE", "-d", "LEI16@24000", "-c", "1", aiff, wav], check=True)
            routes = []
            await s.live_start("local:stream")
            with wave.open(str(wav)) as f:
                duration = f.getnframes() / 24000
                data = f.readframes(f.getnframes()) + bytes(30000)
            start = time.monotonic()
            for pos in range(0, len(data), 960):
                s.live.feed_audio(data[pos : pos + 960])
                await asyncio.sleep(max(0, start + (pos + 960) / 48000 - time.monotonic()))
            if s.live.worker:
                await s.live.worker
            await s.live_stop()
            print(v, round(duration, 3), routes, flush=True)
            assert len(routes) == 2 and routes[0][1] == "Open YouTube" and routes[0][0] < duration
            assert "Dune 3" in routes[1][1]
    finally:
        await s.close()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        asyncio.run(test(Path(folder)))
