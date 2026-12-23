"""Questions about this Mac that it can answer by itself, in a moment."""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path


def _run(*args: str) -> str:
    return subprocess.run(args, capture_output=True, text=True, timeout=4, check=False).stdout


def _app(command: str) -> str:
    """"Google Chrome" for any of its helper processes."""
    if m := re.search(r"/([^/]+)\.app/", command):
        return m[1]
    return Path(command.strip()).name


def busiest(ps: str, column: int, top: int = 3) -> list[tuple[str, float]]:
    """The apps that use the most of one `ps` column, helpers added up."""
    total: dict[str, float] = {}
    for line in ps.splitlines():
        parts = line.split(None, 2)
        try:
            total[_app(parts[2])] = total.get(_app(parts[2]), 0) + float(parts[column])
        except (IndexError, ValueError):
            continue
    return sorted(total.items(), key=lambda x: -x[1])[:top]


def storage() -> str:
    use = shutil.disk_usage("/System/Volumes/Data" if Path("/System/Volumes/Data").exists() else "/")
    free, total = use.free / 1e9, use.total / 1e9
    return f"{free:.0f} GB of {total:.0f} GB is free." + (" That is low: macOS slows down below about 10%." if free < total * .1 else "")


def battery() -> str:
    raw = _run("/usr/bin/pmset", "-g", "batt")
    m = re.search(r"(\d+)%; ([\w ]+);(?: (\d+:\d+) remaining)?", raw)
    if not m:
        return "This Mac reports no battery."
    state = {"charging": "charging", "discharging": "on battery", "charged": "full", "finishing charge": "nearly full"}.get(m[2], "plugged in")
    left = f", about {m[3].lstrip('0:') and m[3]} {'to full' if state == 'charging' else 'left'}" if m[3] and m[3] != "0:00" else ""
    users = busiest(_run("/bin/ps", "-Aceo", "pcpu=,pmem=,comm=") and _run("/bin/ps", "-Ao", "pcpu=,pmem=,comm="), 0)
    names = [f"{n} ({round(v)}%)" for n, v in users if v >= 5]
    return f"The battery is at {m[1]}%, {state}{left}." + (" Working hardest now: " + ", ".join(names) + " of one processor core." if names else "")


def slow() -> str:
    ps = _run("/bin/ps", "-Ao", "pcpu=,pmem=,comm=")
    cpu = [f"{n} ({round(v)}%)" for n, v in busiest(ps, 0) if v >= 20]
    memory = [f"{n} ({round(v)}%)" for n, v in busiest(ps, 1) if v >= 4]
    said = ["The most processor time goes to " + ", ".join(cpu) + "." if cpu else "No app is keeping the processor busy right now."]
    if memory:
        said.append("The most memory goes to " + ", ".join(memory) + ".")
    return " ".join([*said, storage()])


def tell(kind: str) -> str:
    return {"storage": storage, "battery": battery, "slow": slow}[kind]()
