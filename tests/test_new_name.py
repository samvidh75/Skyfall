"""The app was renamed from Skyfall to Bossmouse. Both names must work where
people say them, and the safety rules must know both."""

import plistlib
from pathlib import Path

import pytest

from skyfall import instant, self_settings, spoken, workflows
from skyfall.audio import refine
from skyfall.safety import gate, ordinary

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("name", ["bossmouse", "skyfall"])
def test_an_agent_cannot_start_another_one_without_checks(name):
    assert gate._agent_launch(f"{name} run --live --yes-live 'x'")[0] == "deny"
    assert gate._agent_launch(f"python3 -m {name} run --text hi")[0] == "confirm"


@pytest.mark.parametrize("name", ["Bossmouse", "Boss mouse", "Hey Bossmouse", "Hey boss mouse", "Skyfall", "Hey Skyfall"])
def test_the_name_said_first_is_not_part_of_the_request(name):
    assert instant._POLITE.sub("", f"{name}, open Netflix") == "open Netflix"
    assert refine.FILLER.sub("", f"{name}, open Netflix") == "open Netflix"
    assert spoken._LEAD.sub("", f"{name}, open netflix".lower()) == "open netflix"
    assert ordinary._READS.match(f"{name}, read this page")
    assert self_settings.request(f"{name}, turn your voice on") == "unmute"
    assert workflows.clean(f"{name.removeprefix('Hey ')}, open Netflix") == "open Netflix"


def test_the_app_shows_the_new_name_and_keeps_its_identifier():
    info = plistlib.loads((ROOT / "Native/Resources/Skyfall-Info.plist").read_bytes())
    assert info["CFBundleName"] == info["CFBundleDisplayName"] == info["CFBundleExecutable"] == "Bossmouse"
    # macOS ties permissions, settings and saved data to this. Changing it loses them.
    assert info["CFBundleIdentifier"] == "ai.skyfall.desktop"


def test_names_saved_on_the_mac_are_unchanged():
    """The key's Keychain records and the signing identity were stored under the
    old name. Renamed here, the app could not find them."""
    keys = (ROOT / "app/Sources/SkyfallClient/KeychainWrite.swift").read_text()
    assert '"Skyfall Live v2"' in keys and '"Skyfall Gemini"' in keys
    assert '"Skyfall Live v2"' in (ROOT / "Native/Sources/Skyfall/Service.swift").read_text()
    changed = [p.name for p in ROOT.rglob("*.swift") if "Bossmouse Live v2" in p.read_text() or '"Bossmouse Gemini"' in p.read_text()]
    assert not [n for n in changed if ".fusion" not in n], changed
