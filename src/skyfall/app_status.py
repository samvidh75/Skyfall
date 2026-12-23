"""What Bossmouse.app itself is missing, for `bossmouse doctor`.

`bossmouse doctor` runs in a terminal, and macOS gives that terminal its own
permissions. After an install done by an AI agent, the grants often end up
on the terminal while Bossmouse.app has none, and the app "does not take
input". The app records its own grants in
~/Library/Application Support/Skyfall/readiness.json (written by
SkyfallCore/InputReadiness.swift at launch and on each request: no keys, no
request text). This module reads that file and words the fixes for the app,
not for the terminal.
"""

from __future__ import annotations

import json
import time
from datetime import datetime
from pathlib import Path

STATUS_FILE = Path("Library/Application Support/Skyfall/readiness.json")
APP_PLACES = (Path("/Applications/Bossmouse.app"), Path("Applications/Bossmouse.app"))
SETTINGS = "System Settings > Privacy & Security"


def status_path(home: Path | None = None) -> Path:
    return (home or Path.home()) / STATUS_FILE


def installed_app(home: Path | None = None) -> Path | None:
    """Bossmouse.app in /Applications or ~/Applications, else None."""
    home = home or Path.home()
    for place in APP_PLACES:
        path = place if place.is_absolute() else home / place
        if path.is_dir():
            return path
    return None


def read_status(path: Path) -> dict | None:
    """The app's last check, or None when missing or not readable as one."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or data.get("version") != 1:
        return None
    needed = {"checked_at": str, "screen_recording": bool, "accessibility": bool, "microphone": str}
    if any(not isinstance(data.get(k), t) for k, t in needed.items()):
        return None
    return data


def _age(checked_at: str, now: float) -> str:
    try:
        then = datetime.fromisoformat(checked_at.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return "at an unknown time"
    s = max(0, int(now - then))
    if s < 90:
        return "just now"
    if s < 90 * 60:
        return f"{round(s / 60)} min ago"
    if s < 36 * 3600:
        return f"{round(s / 3600)} h ago"
    return f"{round(s / 86400)} days ago"


MIC_WORDS = {
    "allowed": "ok",
    "not-asked": "not asked yet (asked when you first hold the talk key)",
    "denied": "DENIED",
    "restricted": "restricted",
}


def report(status: dict | None, app: Path | None, now: float | None = None) -> tuple[list[str], list[str]]:
    """(lines to print, fixes) for Bossmouse.app's own permissions."""
    now = time.time() if now is None else now
    if status is None:
        if app is None:
            return ["Bossmouse.app: not found in /Applications or ~/Applications (CLI only)."], []
        return [f"Bossmouse.app at {app}: no check recorded yet."], [
            "Open Bossmouse.app once (open -a Bossmouse) so it records its own permissions, then run bossmouse doctor again. "
            "The permissions listed at the top belong to this terminal, not to Bossmouse.app."
        ]
    where = status.get("app_path") or (str(app) if app else "Bossmouse.app")
    lines = [f"Bossmouse.app's own permissions (recorded by the app {_age(status['checked_at'], now)}, {where}):"]
    lines.append(f"  {'Screen Recording':<17} {'ok' if status['screen_recording'] else 'MISSING'}")
    lines.append(f"  {'Accessibility':<17} {'ok' if status['accessibility'] else 'MISSING'}")
    lines.append(f"  {'Microphone':<17} {MIC_WORDS.get(status['microphone'], status['microphone'])}")
    talk = status.get("talk_shortcut_problem")
    lines.append(f"  {'Talk shortcut':<17} {'ok' if not talk else 'NOT WORKING: ' + str(talk)}")

    fixes = []
    tail = "turn on Bossmouse (not this terminal), then quit and reopen Bossmouse."
    if not status["screen_recording"]:
        fixes.append(
            "Bossmouse.app cannot see the screen: Screen Recording is off for Bossmouse. Open "
            f"{SETTINGS} > Screen & System Audio Recording, {tail}"
        )
    if not status["accessibility"]:
        fixes.append(
            "Bossmouse.app cannot read or use other apps, so no screen is sent and nothing is clicked or typed: "
            f"Accessibility is off for Bossmouse. Open {SETTINGS} > Accessibility (on macOS 27.3 and later: System & "
            f"App Protection Override), {tail} Already on? Remove Bossmouse with - and add this copy with +."
        )
    if status["microphone"] == "denied":
        fixes.append(
            f"Bossmouse.app cannot hear you: the microphone is off for Bossmouse. Open {SETTINGS} > Microphone and "
            "turn on Bossmouse, or type your request instead."
        )
    if talk:
        fixes.append(
            f"Bossmouse.app's talk shortcut does not work: {talk} Pick another in Bossmouse > Settings > Shortcuts."
        )
    return lines, fixes


def check(home: Path | None = None, now: float | None = None) -> tuple[list[str], list[str], bool]:
    """(lines, fixes, the app is installed or has recorded a check)."""
    app = installed_app(home)
    status = read_status(status_path(home))
    lines, fixes = report(status, app, now)
    return lines, fixes, app is not None or status is not None
