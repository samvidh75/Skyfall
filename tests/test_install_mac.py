"""scripts/install_mac.sh on a pretend Mac: it replaces every old copy, and
touches nothing when the build fails or the user says no."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
pytestmark = pytest.mark.skipif(os.name == "nt", reason="a bash script")

TOOLS = {
    "uname": 'case "$1" in -m) echo arm64;; *) echo Darwin;; esac',
    "plutil": 'cat "${@: -1}"',
    "mdfind": 'cat "$HOME/spotlight"',
    "codesign": 'if [ "$1" = -d ]; then echo "designated => $(cat "$3/signed" 2>/dev/null)"; fi',
    "ditto": 'cp -R "$1" "$2"',
    "sleep": "exit 0",
    "git": "echo abc1234",
    "kill": "exit 0",
    "open": 'echo "$1/Contents/MacOS/Bossmouse" > "$HOME/process"',
    "pgrep": 'grep -E -- "$2" "$HOME/process"',
    "defaults": 'if [ "$1" = read ]; then echo "${ASKS:-0}"; exit; fi; echo "defaults $*" >> "$HOME/log"',
    "tccutil": 'echo "tccutil $*" >> "$HOME/log"',
    # quit, or move the app given as the last argument to the Trash
    "osascript": 'if [ "$1" = -e ]; then : > "$HOME/process"; else cat >/dev/null; mv "$2" "$HOME/.Trash/$RANDOM.app"; fi',
}


def app(path, name="ai.skyfall.desktop", version="old"):
    (path / "Contents").mkdir(parents=True)
    (path / "Contents/Info.plist").write_text(name)
    (path / "version").write_text(version)
    return path


@pytest.fixture
def mac(tmp_path):
    home, repo, tools = tmp_path / "home", tmp_path / "home/skyfall-test", tmp_path / "bin"
    for folder in (home / ".Trash", home / "Library/Keychains", home / "Downloads", repo / "scripts", tools, tmp_path / "Applications"):
        folder.mkdir(parents=True)
    (home / "Library/Keychains/skyfall-local-signing.keychain-db").touch()
    shutil.copy(ROOT / "scripts/install_mac.sh", repo / "scripts")
    app(repo / ".fusion/Bossmouse.app", version="new")
    (repo / "build-fusion.sh").write_text('exit "${BUILD_FAILS:-0}"\n')
    for name, body in TOOLS.items():
        (tools / name).write_text("#!/bin/bash\n" + body + "\n")
        (tools / name).chmod(0o755)
    old = [app(tmp_path / "Applications/Bossmouse.app"), app(home / "Downloads/Bossmouse 2.app", "ai.skyfall.app"), app(home / "older/.fusion/Bossmouse.app")]
    elsewhere = app(tmp_path / "odd place/Renamed.app")
    (home / "spotlight").write_text(f"{elsewhere}\n{old[0]}\n")
    (home / "process").write_text(f"{old[0]}/Contents/MacOS/Bossmouse\n")
    other = app(tmp_path / "Applications/Bossmouse Notes.app", "com.example.notes")

    def run(answer, **env):
        env = {**os.environ, "HOME": str(home), "PATH": f"{tools}:{os.environ['PATH']}", "SKYFALL_APPLICATIONS": str(tmp_path / "Applications"), **env}
        return subprocess.run(["bash", str(repo / "scripts/install_mac.sh")], input=answer, capture_output=True, text=True, env=env, timeout=60)

    return home, [*old, elsewhere], other, run


def test_the_new_copy_is_the_only_one(mac):
    home, old, other, run = mac
    r = run("y\n")
    assert r.returncode == 0, r.stderr
    assert (old[0] / "version").read_text() == "new"
    assert not any(p.exists() for p in old[1:]) and len(list((home / ".Trash").iterdir())) == 4
    assert other.exists()  # a different app with a similar name
    assert "Installed and running" in r.stdout and "abc1234" in r.stdout
    log = (home / "log").read_text()
    assert "defaults write ai.skyfall.desktop onboarded -bool false" in log and "tccutil reset Accessibility ai.skyfall.desktop" in log


@pytest.mark.parametrize("answer, env", [("n\n", {}), ("\n", {}), ("y\n", {"BUILD_FAILS": "1"})])
def test_nothing_changes_without_a_yes_and_a_build(mac, answer, env):
    home, old, other, run = mac
    assert run(answer, **env).returncode != 0
    assert all((p / "version").read_text() == "old" for p in old) and other.exists()
    assert not list((home / ".Trash").iterdir()) and not (home / "log").exists()


@pytest.mark.parametrize("before, kept", [("same", True), ("another", False)])
def test_an_update_signed_the_same_keeps_the_permissions(mac, before, kept):
    home, old, other, run = mac
    for path in old[1:]:
        shutil.rmtree(path)
    (home / "spotlight").write_text(f"{old[0]}\n")
    (old[0] / "signed").write_text(before)
    (home / "skyfall-test/.fusion/Bossmouse.app/signed").write_text("same")
    r = run("y\n")
    assert r.returncode == 0, r.stderr
    assert (old[0] / "version").read_text() == "new"
    assert ("macOS permissions were kept" in r.stdout) == kept
    assert (home / "log").exists() != kept


def test_an_update_shows_setup_once_when_computer_use_was_never_approved(mac):
    home, old, other, run = mac
    for path in old[1:]:
        shutil.rmtree(path)
    (home / "spotlight").write_text(f"{old[0]}\n")
    for path in (old[0], home / "skyfall-test/.fusion/Bossmouse.app"):
        (path / "signed").write_text("same")
    assert run("y\n", ASKS="1").returncode == 0
    log = (home / "log").read_text()
    assert "onboarded -bool false" in log and "reset AppleEvents" in log and "reset Accessibility" not in log


def test_the_renamed_app_replaces_skyfall_and_keeps_its_permissions(mac):
    """The app was called Skyfall. The same signed app under its old name is an update."""
    home, old, other, run = mac
    for path in old:
        shutil.rmtree(path)
    before = app(old[0].parent / "Skyfall.app")
    (home / "spotlight").write_text(f"{before}\n")
    (home / "process").write_text(f"{before}/Contents/MacOS/Skyfall\n")
    for path in (before, home / "skyfall-test/.fusion/Bossmouse.app"):
        (path / "signed").write_text("same")
    r = run("y\n")
    assert r.returncode == 0, r.stderr
    assert not before.exists() and (old[0] / "version").read_text() == "new"
    assert "macOS permissions were kept" in r.stdout and not (home / "log").exists()
