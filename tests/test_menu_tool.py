"""`use menu`: an app's menu bar is read and pressed by name, and nothing final goes through it."""

import asyncio

import brain_host
import pytest
from sim_mac import CHROME, Mac, Simulation

MENUS = {"": "File (opens a menu) | View (opens a menu)", "File": "Export As… | Delete Album", "File > Export As": "“Export As” is there and can be pressed",
         "File > Delete Album": "“Delete Album” is there and can be pressed"}


@pytest.fixture(autouse=True)
def on_a_mac(monkeypatch):
    brain_host.as_brain_host(monkeypatch, "macos")


class MenuMac(Mac):
    CAPABILITIES = (*Mac.CAPABILITIES, "app.menu")
    pressed: list

    async def handle_menu(self, d):
        text, press = MENUS.get(d["path"]), d["press"] == "yes"
        if press:
            self.pressed.append(d["path"])
        await self.send("native.result", id=d["id"], ok=text is not None, text=text or "there is no single entry")


def run(replies, mac_class=MenuMac):
    async def go():
        async with Simulation() as sim:
            sim.cfg.one_brain, prompts = True, []

            def plan(p, images):
                prompts.append(p)
                return replies[min(len(prompts), len(replies)) - 1]
            sim.google.plan, sim.google.look = plan, lambda text: "DONE"
            async with sim.client(CHROME, make=lambda ws: mac_class(ws, sim.google, sim.heard)) as mac:
                mac.pressed = []
                await sim.say(mac, "save this as a picture", timeout=20)
                return prompts, mac.pressed
    return asyncio.run(go())


def test_menus_are_read_and_one_entry_is_pressed():
    prompts, pressed = run(['use menu "Photos:"', 'use menu "Photos: File"', 'use menu "Photos: File > Export As"', 'done "The export window is open."'])
    assert "use menu" in prompts[0] and "View (opens a menu)" in prompts[1] and "Export As…" in prompts[2]
    assert pressed == ["File > Export As"]


def test_what_cannot_be_taken_back_is_never_pressed_there():
    prompts, pressed = run(['use menu "Photos: File > Delete Album"', 'done "I left the album alone."'])
    assert pressed == [] and "never pressed from the menu bar" in prompts[1]


def test_an_older_app_is_not_told_about_menus():
    prompts, _ = run(['done "ok"'], Mac)
    assert "use menu" not in prompts[0]
