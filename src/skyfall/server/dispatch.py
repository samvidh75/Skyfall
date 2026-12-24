"""Per-run bridge from the streaming planner to an acknowledging client."""

import asyncio
import base64
import math
import re
import os
import uuid
import time
from contextlib import suppress
from io import BytesIO

from PIL import Image
from .. import draw, skills_local
from ..commands import quote
from ..act.quartz import DryRunBackend
from ..act.executor import Executor, ExecResult
from ..brain.loop import STOPPED_BEFORE_SEND, Brain
from ..clock import ActionTiming
from ..brain.board import NAMES
from ..commands import COORD_VERBS, ELEMENT_REF_VERBS, GUIDE_VERBS, MUTATING, Command, describe_command, parse_line
from ..elements import _clean_text
from ..open_links import carries_data
from ..platforms import resolve_platform
from ..act.keys import normalize_key
from ..safety import ordinary
from ..safety.gate import (
    DOCUMENT_APPS, MODIFIER_KEYS, TEXT_INPUT_ROLES, UNKNOWN_FOCUS, SafetyGate, Verdict, _unside, command_element, plain_line,
)
from ..tasks.routines import Recording
from .. import claims
from .tools import running_apps


def target(cmd, frame):
    if cmd.verb in ELEMENT_REF_VERBS:
        el = cmd.args["element"]
        return dict(x=el["x"] + el["w"] // 2, y=el["y"] + el["h"] // 2, display=frame.meta.get("display", 0))
    if cmd.verb not in COORD_VERBS:
        return None
    a = cmd.args
    return dict(
        x=a.get("x", a.get("x1")),
        y=a.get("y", a.get("y1")),
        display=frame.meta.get("display", 0),
    )


CLIPBOARD_NOTICE = "I copied a picture to your clipboard. It replaced what you had copied before."

# Windows Drive types one character per SendInput call with a 15 ms pause
# (keys.rs TYPE_GAP_MS, public #939, #1129): 1,000 characters take about 15 s,
# inside the 30 s the brain waits for a command. A longer line is refused here
# before it gets a command id, and the model is told to split it.
WINDOWS_DRIVE_TYPE_CHARS = 1_000


def type_too_long(cmd: Command, mode: str, platform: str | None) -> str | None:
    """The refusal for a Windows Drive `type` line over
    WINDOWS_DRIVE_TYPE_CHARS characters, else None."""
    if cmd.verb != "type" or mode != "drive" or resolve_platform(platform) != "windows":
        return None
    n = len(cmd.args.get("text", ""))
    if n <= WINDOWS_DRIVE_TYPE_CHARS:
        return None
    return (
        f"type of {n} characters refused: Windows Drive types at most {WINDOWS_DRIVE_TYPE_CHARS} "
        f"characters in one type line. Nothing was typed. Split the text into type lines of at most "
        f"{WINDOWS_DRIVE_TYPE_CHARS} characters each."
    )


def crop_png(frame, a):
    """`copy X Y W H`: that region of `frame` as a base64 PNG with its size,
    clipped to the frame, or None when nothing of it is inside."""
    try:
        img = Image.open(BytesIO(frame.jpeg))
        box = (max(0, a["x"]), max(0, a["y"]), min(img.width, a["x"] + a["w"]), min(img.height, a["y"] + a["h"]))
        if box[2] - box[0] < 2 or box[3] - box[1] < 2:
            return None
        crop = img.crop(box).convert("RGB")
        buf = BytesIO()
        crop.save(buf, "PNG")
    except Exception:
        return None
    return dict(png=base64.b64encode(buf.getvalue()).decode("ascii"), width=crop.width, height=crop.height)


# Coordinate lines that post no input and read the turn's own frame (the
# brain crops inspect's zoom from it before the client runs the line): a
# screen that changed since cannot make them act on the wrong thing.
READS_ITS_FRAME = frozenset({"inspect"})


def stale(cmd, frame, latest, now):
    if cmd.verb in ELEMENT_REF_VERBS:
        return False  # the client re-reads the element itself before acting
    if cmd.verb in READS_ITS_FRAME:
        return False  # posts no input; its zoom comes from the turn's own frame (public #938)
    point = target(cmd, frame)
    if not point or latest is frame or now - frame.t <= 1.5:
        return False
    if (frame.width, frame.height, frame.meta.get("display")) != (
        latest.width,
        latest.height,
        latest.meta.get("display"),
    ):
        return True
    if frame.jpeg == latest.jpeg:
        return False
    if latest.meta.get("changed_rect") is not None:
        # This client knows what changed in each picture since and checks the
        # target itself. Pixels alone would refuse every click on a video.
        return False
    x, y = point["x"], point["y"]
    u, v = cmd.args.get("x2", x), cmd.args.get("y2", y)
    box = (min(x, u) - 8, min(y, v) - 8, max(x, u) + 9, max(y, v) + 9)

    def pixels(f):
        with Image.open(BytesIO(f.jpeg)) as im:
            return im.crop(box).tobytes()

    return pixels(frame) != pixels(latest)


def _reported_name(name: str) -> str:
    """A client's held-key name as the gate names it: mouse_left -> mouse,
    ctrl -> control, alt -> option, win -> cmd, rightctrl -> control. A name
    normalize_key does not know stays as sent, lowercased."""
    k = name.strip().lower()
    if k.startswith("mouse"):
        return "mouse"
    return _unside(normalize_key(k) or k)


def planner_feedback(text: str) -> str:
    """A planner utterance is not a native Chrome receipt."""
    if re.search(
        r"^(?:(?:i|we)(?:['’]ve| have)?\s+)?(?:successfully\s+)?"
        r"(?:closed|switched to|selected|focused|opened)\b.{0,100}\btabs?\b"
        r"|^(?:the )?.{0,60}\btabs? (?:is |was |has been )?(?:closed|selected|focused)\b",
        text.strip(), re.I,
    ):
        return "I couldn’t verify that tab action."
    return text


ONLY_READS = "you asked only to read or explain, and this step does more"
LINK_DATA = "this link can carry data to a site you did not name"


class WireGate(SafetyGate):
    def __init__(self, session, decider):
        self.s = session
        cfg = session.cfg
        live = session.mode != "dry-run"
        super().__init__(
            decider,
            live=live,
            confirm=self.ask,
            threshold=cfg.risk_threshold,
            timeout_s=cfg.risk_timeout_s,
            # risk_check = "off" only applies to dry runs. In background and
            # drive mode, sends, deletes, purchases, payments and credentials
            # are always risk-checked, whatever the config file says; they ask
            # first unless the user allowed computer use (confirmations off).
            mode=cfg.risk_check if not live else "mutating",
            confirmations=getattr(session, "confirmations", True),
            platform=getattr(session, "platform", None),
            fast_path=cfg.risk_fast_path,
        )

        self.held = session.held
        self.line = session.typed_line
        # The request a model plans for (Session.start). None: the lines come
        # from the user's own words, so a link in them is the user's.
        self.planned_for: str | None = None
        # Keys go to the note or document app the last `open` line opened,
        # in front or (Background) behind the user's window.
        self.opened_document = False

    async def assess(self, cmd, *args, **kwargs):
        v = await super().assess(cmd, *args, **kwargs)
        if (v.action == "allow" and self.planned_for is not None and cmd.verb in ("open", "type", "el_type")
                and carries_data(cmd.args["text"], self.planned_for)):
            return Verdict("confirm", LINK_DATA, v.risk, v.decision_ms, v.backend)
        return v

    def offline_text(self, cmd, text, action, what, targets):
        """The user allowed ordinary computer use once, at setup. The words of
        the request only make a step ask when that step could carry them out."""
        if ordinary.opens_app(cmd) or ordinary.starts_or_formats(cmd):
            return action  # opening an app or a new note sends nothing
        if cmd.verb in ("type", "el_type") and plain_line(cmd.args["text"]):
            # What is written is text; Return or a button would send it.
            els = self._elements(cmd, targets)
            if els and all(el.get("role") in TEXT_INPUT_ROLES for el in els):
                return f"type into {what}"
            text = ordinary.typed_removed(text)
        return ordinary.without_dictation(text) if text != action else text

    def writes_in_document(self, cmd, v) -> bool:
        """One line typed in a note or document app in front. After a new note
        opens, no field is named yet, but its text is where keys go."""
        return (v.action == "confirm" and v.reason == UNKNOWN_FOCUS and cmd.verb == "type" and self.platform == "macos"
                and plain_line(cmd.args["text"])
                and (self.opened_document or str(self.s.state.get("frontmost_bundle") or "").lower() in DOCUMENT_APPS)
                and not self.held_keys() and not self.mouse_held())

    def ordered_verdict(self, cmd, v):
        """After the one approval at setup nothing asks. What the user never
        asked for is refused instead: a planned link that carries data to a
        site they did not name, and every deny rule."""
        s = self.s
        if self.confirmations or not getattr(s, "owner", False) or self.platform != "macos":
            return super().ordered_verdict(cmd, v)
        field = command_element(cmd) or (s.state.get("ax_focus") if cmd.verb == "type" else None)
        if cmd.verb in ("type", "el_type") and isinstance(field, dict) and field.get("role") == "AXSecureTextField":
            return Verdict("deny", "types into a password field", v.risk, v.decision_ms, v.backend)
        if v.action == "confirm" and v.reason == LINK_DATA:
            v = Verdict("deny", LINK_DATA, v.risk, v.decision_ms, v.backend)
        self.confirmations = True  # name what would have asked, then decide
        try:
            v = super().ordered_verdict(cmd, v)
        finally:
            self.confirmations = False
        if v.action == "confirm":
            if self.planned_for is not None and ordinary.only_reads(self.planned_for):
                return Verdict("deny", ONLY_READS, v.risk, v.decision_ms, v.backend)
            return Verdict("allow", v.reason + " (confirmations off)", v.risk, v.decision_ms, v.backend)
        return v

    def reported_held(self) -> set[str]:
        """Keys the client says are down (client.state `held`), named as the
        gate names them (mouse_left is the mouse). The Windows and Linux
        clients send ctrl, alt and win, the gate's rules say control, option
        and cmd, so each name goes through normalize_key and loses its side
        (rightctrl is control). A report the gate cannot read counts as every
        modifier held."""
        names = self.s.state.get("held") or []
        if not isinstance(names, list) or not all(isinstance(k, str) for k in names):
            return set(MODIFIER_KEYS)
        return {_reported_name(k) for k in names}

    # The gate's own held set holds only keys it approved; the client
    # reports what is really down. After a desync (a reconnect with cmd
    # still down, the set cleared on Paused or Listening) either can miss a
    # key, so a key either one holds counts: `press delete` under a reported
    # cmd asks like `press cmd+delete`.
    def held_keys(self, held=()):
        return super().held_keys(set(held) | self.reported_held())

    def mouse_held(self, held=()):
        return super().mouse_held(set(held) | self.reported_held())

    async def ask(self, cmd, verdict):
        s = self.s
        key = uuid.uuid4().hex
        await s.label("Waiting for you")
        # A floor on the target names what the line lands on: `press space
        # (button "Delete selected")`, `press #2 (button "OK" in dialog ...)`.
        target = (
            verdict.reason.removeprefix("target is ")
            if verdict.reason.startswith("target is ")
            else (verdict.reason if verdict.reason.startswith("the focused element") else "")
        )
        if verdict.reason == LINK_DATA:
            target = LINK_DATA
        what = f"{cmd.raw} ({target})" if target else describe_command(cmd)
        approved = await s.request(
            key,
            "confirm.request",
            60,
            confirm_id=key,
            cmd_id=s.cmd_id,
            summary=what + (" (held: " + ", ".join(sorted(self.held)) + ")" if self.held else ""),
            countdown_s=60,
        )
        await s.label("Working")
        return approved is True

    async def finalize(self, cmd, v):
        if self.writes_in_document(cmd, v):
            v = Verdict("allow", "text in a document", v.risk, v.decision_ms, v.backend)
        self.opened_document = (ordinary.opens_document(cmd) or
                                self.opened_document and (cmd.verb in ("type", "say", "wait", "note") or ordinary.starts_or_formats(cmd)))
        v = self.ordered_verdict(cmd, v)
        s = self.s
        await s.emit(
            "computer.safety.finished",
            cmd_id=s.cmd_id,
            outcome="block" if v.action == "deny" else v.action,
            risk=v.risk,
            reason=v.reason,
        )
        return await super().finalize(cmd, v)


class DryRunOnly(ValueError):
    """A scripted (fake:) planner asked to act outside dry-run."""

    MESSAGE = (
        "The Demo model is scripted and runs in dry-run only. "
        "Switch to Dry-run, or pick a real model for Background or Drive."
    )

    def __init__(self, message: str = MESSAGE):
        super().__init__(message)


# How the apps name each keyed vendor (Settings > Models).
VENDOR_NAMES = {
    "openrouter": "OpenRouter",
    "openai": "OpenAI",
    "anthropic": "Anthropic",
    "gemini": "Gemini",
    "deepseek": "DeepSeek",
    "groq": "Groq",
    "xai": "xAI",
    "vercel": "Vercel AI Gateway",
    "typesafe": "Typesafe",
}


class MissingKey(ValueError):
    """The chosen model needs an API key that is not set (code `missing_key`).

    The message leads with "No key for <provider>." so it survives the Mac
    overlay's 40 characters."""

    def __init__(self, vendor: str, env: str, platform: str | None = None):
        """`platform`: the client's, from session.create (the Mac app sends none)."""
        self.vendor, self.env = vendor, env
        name = VENDOR_NAMES.get(vendor, vendor)
        if os.environ.get("SKYFALL_APP_KEYS") is not None:
            # Bossmouse.app started this brain (cli.APP_KEYS_ENV) and strips
            # inherited keys from it: a variable would never reach it.
            super().__init__(f"No key for {name}. Paste it in Settings > Models.")
        elif platform == "windows":
            # The Windows client has no settings screen. The brain keeps the
            # user's environment, and setx keeps the key for every later start.
            super().__init__(f"No key for {name}. Run setx {env} <your key> in a terminal, then start Bossmouse again.")
        elif platform == "linux":
            super().__init__(f"No key for {name}. Run export {env}=<your key>, then start Bossmouse from that terminal.")
        else:
            super().__init__(f"No key for {name}. Add it in Settings > Models, or export {env}=<your key>.")


SCRIPTED_VENDORS = {"fake"}


def scripted(spec: str | None) -> bool:
    """True for providers that replay a fixed script instead of looking at the screen."""
    return (spec or "").partition(":")[0].strip().lower() in SCRIPTED_VENDORS


class WireSink(Executor):
    def __init__(self, session, scripted=False):
        super().__init__(DryRunBackend(), session.clock)
        self.s = session
        # Set when a scripted planner drives this sink: its lines never leave dry-run.
        self.chrome_status = None
        self.scripted = scripted
        self.clipboard_said = False
        # The brain's stop check (SessionBrain sets it): asked again after the
        # last await before a line is posted.
        self.stopping = lambda: False
        self.releasing = lambda: False

    async def execute(self, cmd, frame):
        s = self.s
        if self.scripted and not s.scripted_ok(s.mode):
            return ExecResult(cmd, error="dry_run_only")
        if s.mode == "guide" and cmd.verb not in GUIDE_VERBS:
            # The brain refuses these first; this holds even if a caller skips it.
            return ExecResult(cmd, error="guide_mode: Guide never acts")
        if cmd.verb == "say":
            await s.emit("say", text=planner_feedback(cmd.args["text"]))
        if cmd.verb == "task":
            await s.publish_tasks()
        if s.local:
            s.sent_cmd_id = s.cmd_id  # runs here, in the brain: not withdrawn
            res = await super().execute(cmd, frame)
            if cmd.verb == "scroll" and res.error is None:
                s.last_scroll = (s.clock.now(), cmd.args["dx"], cmd.args["dy"])
            return res
        s.validate_mode(s.mode)
        if stale(cmd, frame, s.ring.newest(), s.clock.now()):
            return ExecResult(cmd, error="stale_target")
        if cmd.verb == "inspect":
            await s.emit("ink.draw", shape="rect", params=cmd.args, color="#4285ff", ttl_ms=1200)
        item = dict(
            cmd_id=s.cmd_id,
            line=cmd.raw,
            seq=frame.seq,
            frame_seq=frame.seq,
            mode=s.mode,
        )
        if point := target(cmd, frame):
            item["target"] = point
        if cmd.verb == "copy":
            # The picture is cut from the frame the model looked at, so it is
            # exactly what it asked for and nothing the client did not send.
            image = crop_png(frame, cmd.args)
            if image is None:
                return ExecResult(cmd, error="bad_command: nothing to copy in that region")
            item["image"] = image
        if cmd.verb in ELEMENT_REF_VERBS:
            if cmd.args.get("table") is None:
                return ExecResult(cmd, error="no element table")
            # The client resolves #N in this table and re-reads the element.
            item["element"] = dict(table=cmd.args["table"], n=cmd.args["el"])
            if cmd.args.get("ax_only"):
                # The line took the gate's fast path: no click or keys at the
                # element's centre if AX focus fails (ax_focus_failed).
                item["ax_only"] = True
        decided = s.clock.now()
        await s.label("Working")
        if self.stopping():
            # A stop or interrupt landed while the label went out: post nothing.
            return ExecResult(cmd, error=STOPPED_BEFORE_SEND)
        if cmd.verb != "release" and not self.releasing() and s.frame_hold(frame) is not None:
            # A hold can arrive during the gate, confirmation or label. Even
            # after recovery this line still belongs to its pre-hold frame.
            return ExecResult(cmd, error=s.held_message())
        s.sent_cmd_id = s.cmd_id
        reply = await s.request(s.cmd_id, "computer.commands", 30, cmds=[item])
        if not reply or reply.get("ok") is not True:
            return ExecResult(cmd, error=(reply or {}).get("error") or "no acknowledgement")
        if cmd.verb in MUTATING:
            acked = s.clock.now()
            s.acted.append((acked, cmd.verb, cmd.raw))
            s.action_times.append(
                dict(
                    line=cmd.raw,
                    frame_t=frame.t,
                    decided_t=decided,
                    posted_t=client_to_session(reply.get("at"), s.ring.newest()),
                    acked_t=acked,
                )
            )
        if cmd.verb == "copy" and s.mode != "dry-run" and not self.clipboard_said:
            # The picture replaced whatever the user had copied: say so, once per task.
            self.clipboard_said = True
            await s.emit("say", text=CLIPBOARD_NOTICE)
        if cmd.verb == "scroll":  # "again" / "a little more" repeat it (instant.py)
            s.last_scroll = (s.clock.now(), cmd.args["dx"], cmd.args["dy"])
        at = reply.get("at")
        client_t = (
            float(at) if isinstance(at, (int, float)) and not isinstance(at, bool) and math.isfinite(at) else None
        )
        result = ExecResult(cmd, posted_t=s.clock.now(), posted_client_t=client_t)
        observed = reply.get("observed")
        seen = observed if isinstance(observed, dict) else {}
        result.how = " ".join(str(v)[:24] for v in (seen.get("via"), seen.get("role"), seen.get("shows")) if v)
        if cmd.verb == "open" and isinstance(observed, dict) and observed.get("open") in OPEN_KINDS:
            result.opened_kind = observed["open"]
            status = observed.get("chrome_status")
            self.chrome_status = status if result.opened_kind == "url" and status in ("selected","loading","finished") else None
        if cmd.verb == "open" and s.mode == "drive" and isinstance(observed, dict):
            display = observed.get("opened_app")
            if isinstance(display, str) and display.isprintable() and len(display) <= 256:
                result.opened_app = display
        return result


# Client refusals the planner can work around. Nothing was posted for any of
# them, so another turn is safe. A safety denial, a failed post or anything
# unknown still stops the task. In Drive mode, where the real pointer and
# keyboard are in play, only DRIVE_RECOVERABLE refusals do not.
# What a client's `observed.open` may say an `open` opened (docs/PROTOCOL.md).
OPEN_KINDS = frozenset({"app", "folder", "url", "draft"})

RECOVERY_HINTS = {
    "no_target_app": 'no app is receiving input yet. Write open "App name" for the app you need, or click '
    "inside one of its windows first; system-wide shortcuts such as Spotlight do not work here.",
    "open_not_found": "no app or folder has that name on this computer. Use the exact app name. If it is a "
    "website or online service, open its https address instead. Otherwise do the job in an app that is already open.",
    "off_target_app": "this session is limited to one app, so another app or a folder cannot be opened. Do the "
    "task inside the shared app, or tell the user with say what you need them to share.",
    "password_field": "that is a password field, and Bossmouse never types into one. Ask the user with say to type it "
    "themselves, then stop.",
    "option_not_chosen": "that menu does not show such an option. Use an option's exact name, or press the menu and pick from what it lists.",
    "mac_locked": "the Mac is locked, so nothing can be done or seen. Tell the user with say to unlock it, then stop.",
    "slider_not_set": "that slider takes no number. Drag its handle, or press it and use the arrow keys.",
    "element_disabled": "that element is disabled right now. Look at the screenshot for what must happen first.",
    "off_target_element": "that element is not in the app you are working in, or another window covers it. "
    "Use the elements listed this turn.",
    "ax_focus_failed": "that field did not take the keyboard. Click it by its position in the newest screenshot, then type.",
    "open_failed": "it did not open. Check the newest screenshot first. Open the app itself, then go to the page or file from inside it.",
    "open_invalid_url": "that is not a valid address. Use the full https address, or search for the site.",
    "no_frame_mapping": "the picture and the screen did not line up. Look at the newest screenshot and plan again from it.",
    "selection_unverified": "the text could not be selected that way. Click into the field, press cmd+a, then type.",
    "background_focus": "focusing that element would bring its app to the front, which Background mode never "
    "does. Click it by its position, or type into it with type #N; if it really needs focus, say so with say "
    "and ask the user to switch to Drive mode.",
}
# The client looks the name or the element up before it touches any input, and
# the rest of the turn is skipped, so nothing can land in the wrong app.
DRIVE_RECOVERABLE = frozenset({"open_not_found", "element_disabled", "password_field"})
# macOS drops the clicks and keys of an app without Accessibility: no other route helps.
INPUT_NOT_ALLOWED = (
    "macOS is not letting Bossmouse click or type. In System Settings > Privacy & Security > Accessibility, turn Bossmouse on "
    "(if it is already on, turn it off and on again), then ask again"
)
MAX_LONG_TYPES = 2  # the same for a text too long for Windows Drive
MAX_RECOVERIES = 4  # refusals in a row before the task stops
FOCUS_REPORT_LAG_S = 1.2  # a client.state this long after a focus move reflects it


def _cmd_serial(cmd_id) -> int:
    """c_000000000012 -> 12; 0 for anything else (no command run yet)."""
    if isinstance(cmd_id, str) and cmd_id.startswith("c_") and cmd_id[2:].isdigit() and len(cmd_id) <= 24:
        return int(cmd_id[2:])
    return 0


def recoverable(error, mode):
    """The planner hint for a client refusal it may recover from, else None."""
    if not isinstance(error, str):
        return None
    code = error.split(":")[0].strip()
    if mode not in ("background", "dry-run") and not (mode == "drive" and code in DRIVE_RECOVERABLE):
        return None
    return RECOVERY_HINTS.get(code)


def client_to_session(at, frame):
    """A client-clock time on the session clock, offset by the newest frame
    (its client timestamp vs when it reached the brain; on loopback the
    upload time, a few ms, is the error). None without both."""
    client_ts = frame.meta.get("client_ts") if frame is not None else None
    if not isinstance(at, (int, float)) or not isinstance(client_ts, (int, float)):
        return None
    return at + (frame.t - client_ts)


# Tools whose result the app itself checked, and those that only read.
PROVEN = {"tab", "app", "system", "video", "seek", "remind", "research", "watch", "self"}
READS = {"search", "help", "mac", "history"}
BROWSER_APPS = ("Google Chrome", "Safari", "Brave Browser", "Arc", "Microsoft Edge", "Firefox")
SCHEME = re.compile(r"(?:https?|mailto):", re.I)


class SessionBrain(Brain):
    _knows = ""
    tool_proof = tool_read = False
    recording: Recording | None = None
    _recoveries = 0
    tools = None  # server/tools.py, for the one brain
    unsure = False  # the words were picked up by an open microphone
    stops_on_refused_line = False  # _dispatch below stops or recovers on each line

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if isinstance(self.executor, WireSink):
            self.executor.stopping = self._stopping
            self.executor.releasing = lambda: self._releasing

    def frontmost_app(self):
        """The client's last report (client.state); None in Private mode when
        another app is in front, or before the first report."""
        name = self.executor.s.state.get("frontmost_app")
        return name if isinstance(name, str) else None

    def notes_app(self):
        """The target app when the session has one (input goes only there),
        else the app the client reports in front."""
        return self.executor.s.target_app or (self.tools and self.tools.where) or self.frontmost_app()

    async def _run_tool(self, cmd, timing):
        """Run a tool. What it gives is the model's to read next turn; a tool
        that failed stops the lines after it, which counted on it."""
        timing.dispatched_t = self.clock.now()
        self._turn_verbs.add("use")
        if self.tools is None or self.cfg.guide or self.cfg.dry_run or self._stopping():
            timing.extra["verdict"] = "deny"
            self.feedback.append(f"{cmd.raw} did not run: tools cannot be used here.")
            self._finish_timing(timing)
            return
        name = cmd.args["tool"]
        if name in NAMES:
            timing.extra["verdict"] = "allow"
            self._turn_verbs.discard("use")
            self._turn_verbs.add("note")
            if wrong := self.board.take(name, cmd.args["text"]):
                self.feedback.append(f"{cmd.raw[:80]}: {wrong}.")
            self._finish_timing(timing)
            return
        result = await self.tools.run(name, cmd.args["text"])
        timing.extra["verdict"] = "allow"
        self.confirmed.append(f"{cmd.as_written} ({'ok' if result.ok else 'failed'})")
        self.feedback.append(f"{cmd.as_written} -> {'' if result.ok else 'FAILED: '}{result.text}")
        self._log("tool", name=name, ok=result.ok)
        if trace := getattr(self, "visual_trace", None):
            trace(f"Tool {name}: {'ok' if result.ok else 'failed'}")
        self._finish_timing(timing)
        if result.ok:
            self._did.append(cmd.as_written)
            self.tool_proof = self.tool_proof or name in PROVEN
            self.tool_read = self.tool_read or name in READS
        else:
            self._done_summary = None
            self._refused_turn = True
            self.interrupt("command rejected")

    async def _follow_open(self, cmd):
        """See and work in what was just opened: it stays behind the user."""
        name = cmd.args["text"].strip()
        if name.lower().startswith("mailto:"):
            return
        if SCHEME.match(name):
            running = await running_apps()
            name = next((a for a in BROWSER_APPS if a in running), BROWSER_APPS[0])
        for _ in range(12):
            if self._stopping():
                return
            if (await self.tools.do_window(name)).ok:
                self.feedback.append(f"You now see and work in {name}.")
                return
            await asyncio.sleep(0.4)

    def _nothing_done(self):
        # Every line is the model's own judgement of a request it understood;
        # a tool that ran or an answer that was given is something done.
        if self.tools is not None and (self.tool_proof or self.tool_read or self.said or self._not_mine()):
            return False
        return super()._nothing_done()

    def _not_mine(self, summary=None):
        """The open microphone heard words that were not for Bossmouse."""
        return self.unsure and re.match(r"\W*not for me\b", summary or self._done_summary or "", re.I) is not None

    def _honest(self, summary):
        if self.tools is not None and not self._acted and (self.tool_proof or self._not_mine(summary)):
            return summary  # the app itself said that it was done
        return super()._honest(summary)

    async def _verify_done(self, summary):
        if self.tools is not None and not self._acted and (
                self.tool_proof or self._not_mine(summary) or self.said and not claims.lasting(self.task)):
            return 1.0  # the app confirmed it, or the answer itself was the result
        return await super()._verify_done(summary)

    def clicks_keep_app(self):
        """Keys go to the target's process whatever a click hits: Background
        mode with a target app, or Private capture (Drive posts keys to the
        target's pid there). In Drive with Screen capture, or without a
        target, keys follow the app in front or the app last pointed at, and a
        click on a covered part of a window moves them."""
        s = self.executor.s
        return bool(s.target_app) and (s.mode == "background" or bool(s.private_capture))

    async def front_bundle(self):
        """The bundle id the client reports for the app input goes to
        (client.state `frontmost_bundle`: in Private mode the target's, only
        while it is in front). Trusted only from a report whose focus was read
        after the last command this session sent finished (`after_cmd` is that
        command): an older one may name Notes while a scroll since sent keys
        to Slack (a move or scroll does not mark focus as moved). No report
        that fresh: None, and Return asks."""
        s = self.executor.s
        bundle = s.state.get("frontmost_bundle")
        if not isinstance(bundle, str) or len(bundle) > 255 or self.client_focus() is None:
            return None
        focus = s.state.get("ax_focus")
        if not isinstance(focus, dict) or _cmd_serial(focus.get("after_cmd")) != s.serial:
            return None
        return bundle

    def _note_focus_moved(self):
        # Kept on the session, not this brain: each task (and each Insert)
        # gets a new brain, and the client's report may predate any of them.
        super()._note_focus_moved()
        s = self.executor.s
        s.focus_moved_t = self._focus_moved_t
        s.focus_moved_serial = s.serial

    def client_focus(self):
        """The focused element of the target app (the frontmost app without
        one) from the client's last client.state `ax_focus`: {role, title,
        context?}, where context is the title and text of the dialog around
        it. Untrusted app text, read only by the safety gate.

        None when the report may predate the last line that moved focus.
        `after_cmd` names the last command the client had run when it started
        reading focus; a focus-moving line with a later id makes the report
        stale however recently it arrived (a slow read reports old focus).
        A report without `after_cmd` counts only before any line moved focus.
        Also, a report counts only once it arrived FOCUS_REPORT_LAG_S after
        that line ran."""
        s = self.executor.s
        if getattr(s, "state_t", 0.0) < getattr(s, "focus_moved_t", 0.0) + FOCUS_REPORT_LAG_S:
            return None
        f = s.state.get("ax_focus")
        if not isinstance(f, dict):
            return None
        after = _cmd_serial(f.get("after_cmd"))
        if after < getattr(s, "focus_moved_serial", 0) or after > s.serial:
            # Older than the last focus move, or naming a command this
            # session never sent (c_999999999999): not a report to trust.
            return None
        role, title, context = (_clean_text(f.get(k)) for k in ("role", "title", "context"))
        if not role:
            return None
        el = {"role": role[:64]}
        if title:
            el["title"] = title
        if context:
            el["dialog"] = context
        return el

    async def _dispatch(self, cmd, timing, frame, assessment=None, plan=None):
        if cmd.verb == "point" or self.refuses(cmd):
            # Not sent to the client: the pointer lane returns lines, and each
            # one comes back through this method (cmd id, gate, client ack).
            # Guide mode refuses acting lines before they get a command id.
            return await Brain._dispatch(self, cmd, timing, frame, assessment, plan)
        s = self.executor.s
        if (self.interrupted.is_set() or self.killswitch.stopped) and not self._releasing:
            self._not_run(cmd)
            if assessment:
                assessment.cancel()
            return
        if cmd.verb == "use":
            if assessment:
                assessment.cancel()
            return await self._run_tool(cmd, timing)
        if self.withholds(cmd):
            if assessment:
                assessment.cancel()
            return
        if getattr(self, "check_media", False) and cmd.verb in ("say", "done"):
            if skills_local.playback_report(cmd.args["text"], False) != cmd.args["text"]:
                await s.verify_player()
            observation = s.playback
            fresh = observation.confirmed and observation.last and 0 <= time.monotonic() - observation.last[-1] < 2
            message = skills_local.playback_report(cmd.args["text"], fresh, observation.title)
            if message != cmd.args["text"]:
                cmd = Command(cmd.verb, {"text": message}, cmd.verb + " " + quote(message), cmd.index)
        if self.refuses_draw(cmd, timing, assessment):
            return  # over a limit or not drawable on this client: no command id, the run goes on
        if self.skips_past_stroke_limit(cmd, timing, assessment):
            return  # past this turn's mouse-drawing limit: no command id, the run goes on next turn
        if self.refuses_long_type(cmd, timing, assessment):
            return  # too long for Windows Drive: no command id, the model splits it next turn
        if not s.local:
            self.executor.held.keys = list(s.state.get("held", []))
        s.serial += 1
        s.cmd_id = f"c_{s.serial:012d}"
        # Where the line will act, so the overlay can fly there while the gate
        # decides (feedback only: nothing is posted before the gate allows it,
        # and a denied or stopped line never reaches the client).
        preview = target(cmd, frame) if cmd.verb in MUTATING and cmd.verb != "copy" and s.mode != "guide" else None
        cmd_id = s.cmd_id
        if preview:
            await s.emit("computer.safety.started", cmd_id=cmd_id, target=preview, frame_seq=frame.seq)
        else:
            await s.emit("computer.safety.started", cmd_id=cmd_id)
        try:
            await super()._dispatch(cmd, timing, frame, assessment, plan)
        finally:
            if preview and s.sent_cmd_id != cmd_id:
                # It showed where it would act but never went out (blocked,
                # declined, stale target, repeat guard, stopped): the client
                # takes the overlay back instead of leaving it on that target.
                with suppress(Exception):
                    await s.emit("computer.safety.finished", cmd_id=cmd_id, withdrawn=True)
        timing.extra["cmd_id"] = s.cmd_id
        await self.report(timing)
        if timing.extra.get("repeat_skipped") or timing.extra.get("skipped"):
            # The repeat guard skipped it, or a stop landed while it was gated
            # and it was never sent: the stop or interrupt already in force
            # decides what happens next.
            return
        if timing.extra.get("closes_other"):
            # Nothing was sent. The rest of the turn, its `done` too, counted
            # on it; the next turn knows why (its feedback) and may go on.
            self._done_summary = None
            self._refused_turn = True
            self.interrupt("command rejected")
            return
        error = timing.extra.get("error")
        if error and (cmd.verb in draw.ALL_DRAW_VERBS or cmd.verb in READS_ITS_FRAME):
            # A drawing the client could not show (over a password field, too
            # many on screen, drawing paused), or an inspect the client failed:
            # the model gets the feedback line, nothing was acted on, the run
            # goes on. Interrupting here dropped the turn's `done` (public #938).
            return
        if error or timing.extra.get("verdict") == "deny":
            self._done_summary = None
            # A previous click may have succeeded. Its screen cannot verify the refused step.
            self._refused_turn = True
            self.interrupt("command rejected")
            if error == "stale_target":
                if not await s.ring.wait_for(lambda f: f.seq > frame.seq, 5):
                    self.killswitch.trigger("no fresh frame")
            elif (hint := recoverable(error, s.mode)) and self._recoveries < MAX_RECOVERIES:
                # The client refused the line and posted nothing: tell the
                # planner why and let it try another way on the next turn.
                self._recoveries += 1
                self.feedback.append(f"{cmd.raw} did not run ({error.split(':')[0]}): {hint}")
            elif isinstance(error, str) and error.startswith("input_not_allowed"):
                self.killswitch.trigger(INPUT_NOT_ALLOWED)
            elif recoverable(error, s.mode) and self._another_route(f"{cmd.verb} was refused again and again ({error.split(':')[0]})"):
                self._recoveries = 0
            else:
                self.killswitch.trigger("command failed or denied")
        elif cmd.verb == "note":
            await s.publish_tasks()
        elif cmd.verb in MUTATING:
            self._recoveries = 0
            if cmd.verb == "open" and self.tools is not None and s.mode == "background":
                await self._follow_open(cmd)
            if self.recording is not None and timing.extra.get("verdict") in ("allow", "confirm"):
                hit = None
                if cmd.verb in COORD_VERBS:
                    x, y = ("x1", "y1") if cmd.verb == "drag" else ("x", "y")
                    hit = self._hit(cmd.args[x], cmd.args[y])
                self.recording.acknowledge(cmd, hit)

    def refuses_long_type(self, cmd, timing, assessment) -> bool:
        """A Windows Drive `type` line over WINDOWS_DRIVE_TYPE_CHARS is refused
        before it gets a command id or reaches the gate. The rest of the turn
        is skipped (a Return after it must not submit half a text) and the
        model is told to split the line; refused too often in a row, the task
        stops, as for a client refusal."""
        s = self.executor.s
        why = type_too_long(cmd, s.mode, s.platform)
        if why is None:
            return False
        self._not_run(cmd)
        if assessment is not None:
            assessment.cancel()
        timing.dispatched_t = self.clock.now()
        timing.extra["verdict"] = "deny"
        timing.extra["type_too_long"] = True
        self.confirmed.append(f"type ({len(cmd.args['text'])} characters) (refused: too long for Windows Drive)")
        self.print(f"  REFUSED type of {len(cmd.args['text'])} characters: over {WINDOWS_DRIVE_TYPE_CHARS}")
        self._log("type_too_long", chars=len(cmd.args["text"]))
        self._finish_timing(timing)
        self._done_summary = None
        self._refused_turn = True
        self.interrupt("command rejected")
        if self._recoveries < MAX_LONG_TYPES:
            self._recoveries += 1
            self.feedback.append(why)
        else:
            self.killswitch.trigger("command failed or denied")
        return True

    async def report(self, timing):
        cmd_id = timing.extra.get("cmd_id")
        if cmd_id is None:
            # Refused in the brain before it got a command id (a system
            # shortcut in Background mode, guide mode, a drawing past its
            # limit): the client never ran it, so there is nothing to time.
            # Outside dry-run such a line still gets an app-response watcher,
            # and report_updates used to crash the task here (public #1226).
            return
        c = timing.clocks()
        await self.executor.s.emit(
            "clock.report",
            cmd_id=cmd_id,
            obs=c["observation"],
            net=c["transport"],
            inf=c["inference"],
            line=c["line"],
            disp=c["dispatch"],
            app=c["app_response"],
            fb=c["feedback"],
        )

    async def report_updates(self):
        """Re-send clocks that gained app response or feedback since."""
        for t in self.timings:
            if t.app_response_t is not None and t.extra.get("reported") != (
                t.app_response_t,
                t.feedback_t,
            ):
                await self.report(t)
                t.extra["reported"] = (t.app_response_t, t.feedback_t)

    async def _turn(self, turn):
        if self.tools is not None:
            self.hints = [h for h in self.hints if h is not self._knows]
            self.private_hints = [h for h in self.private_hints if h is not self._knows]
            if know := self.tools.knows(self.notes_app()):
                self._knows = know
                self.hints.append(know)
                self.private_hints.append(know)
        result = await super()._turn(turn)
        await self.report_updates()
        return result

    async def run(self, task):
        self.tool_proof = self.tool_read = False
        result = await super().run(task)
        await self.report_updates()
        return result

    async def raw(self, lines):
        frame = self.ring.newest()
        if not frame or not lines:
            raise ValueError("need a frame and at least one command")
        # The table read for this frame, as a planner turn waits for it
        # (BrainLoop._turn): the client sends it just after the frame.
        site = getattr(self, "named_site", False) and len(lines) <= 4 and all(line.startswith('open "') for line in lines)
        table = await self.elements.wait_for(frame.seq, frame.width, frame.height) if self.elements and not site else None
        commands = [parse_line(line, width=frame.width, height=frame.height, elements=table) for line in lines]
        if any(not isinstance(c, Command) or "\n" in line or "\r" in line for c, line in zip(commands, lines)):
            raise ValueError("invalid command batch")
        self.task = "Direct commands"
        # Keys an earlier act holds down turn these lines into chords, as in a turn.
        self._planned_held = set(self.gate.held)
        with self.acting():
            try:
                for i, cmd in enumerate(commands, 1):
                    if site and cmd.verb == "open":
                        self.table = None
                    elif self.elements:
                        # The gate names what a pixel click lands on from this
                        # table (`_plan`, then the name and dialog floors). A
                        # direct command has no task words for the offline
                        # decider to score, so without it a click on Send ran
                        # as an ordinary click (public #1573). Each line reads
                        # the table for the newest frame: an earlier line of
                        # the batch may have opened a dialog.
                        newest = self.ring.newest() or frame
                        self.table = await self.elements.wait_for(newest.seq, frame.width, frame.height)
                    t = self.clock.now()
                    await self._dispatch(cmd, ActionTiming(1, i, cmd.raw, frame.t, t, t, t, t), frame)
                    last = self.timings[-1].extra
                    if self.interrupted.is_set() or last["verdict"] == "deny" and not last.get("soft"):
                        break
            finally:
                # MCP act, Live act and Insert end here, and the caller then goes
                # back to Listening: never leave the mouse button down.
                await self._let_go_bounded("direct commands ended")
        return self.confirmed

    async def _release_after_stalled_move(self):
        """The move back stalled: send `release mouse` without waiting for
        its acknowledgement. The client runs lines in order, so the button
        goes up after the move, where it went down."""
        s = self.executor.s
        frame = self.ring.newest()
        if s.local or frame is None:
            return
        s.serial += 1
        s.cmd_id = f"c_{s.serial:012d}"
        item = dict(cmd_id=s.cmd_id, line="release mouse", seq=frame.seq, frame_seq=frame.seq, mode=s.mode)
        await s.emit("computer.commands", cmds=[item])
