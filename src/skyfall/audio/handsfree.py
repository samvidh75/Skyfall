"""Opt-in local endpointing. Only a fixed homepage may open on partial speech."""

import asyncio
from contextvars import ContextVar
import re
import time
from collections import deque
from .vad import rms_dbfs
from .refine import UnclearSpeech, NEGATIVE, LITERAL, refine
from .utterance import clean_transcript, is_stop
from .. import self_settings, adaptive, spoken
from types import SimpleNamespace
from .local_speech import is_local, display_partial
from .stt import hosted_ready
from ..skills_local import local_jobs, media_reference
from .. import manual, public_lookup, recent_files, research, site_audit, workflows

panel_reads = ContextVar("panel_reads", default=None)

SITE = re.compile(r"^(?:please )?open you\s*tube[,.!]?\s*(?:and |then |$)", re.I)
PLAY = re.compile(r"^(?:please )?open you\s*tube[,.!]?\s+(?:and )?(?:then )?play\s+(.+)", re.I)


COMMAND = re.compile(r"^(?:please |(?:skyfall|boss ?mouse)[, ]+)?(?:in (?:adobe photoshop|photoshop|canva|gmail|outlook|keynote|excel|powerpoint|google sheets)|brainstorm|outline|evaluate|rank|prioritize|recommend|reconcile|summarise|rewrite|estimate|propose|organize|organise|plan|code|generate|build|implement|debug|fix|review|refactor|optimize|optimise|program|convert|translate|autofill|enter|draft|compose|write|prepare|create|design|edit|resize|remove the background|post|publish|schedule|make|export|format|reply|use|start|set|remind|open|play|search|google|run a google search|do a google search|next tab|previous tab|last tab|focus|bring up|find|show|launch|switch|calculate|stop|actually|instead|cancel|scroll|check|audit|analyze|analyse|what|how|define|differentiate|teach me|elaborate|simplify|give me an example|tell me more|read|summarize|tell|look|list|close|dismiss|shut|quit|exit|pause|describe|where|when|why|which|who|is there|do you see|can you see|see|explain|compare|watch|go to|navigate|switch|type|press|click|select|copy|paste|resume|inspect|validate|zoom|crop|rotate|align|duplicate|group|ungroup|undo|redo|drag|move|draw|insert|highlight|sort|filter|format|arrange|center|fit|rename|change|adjust|increase|decrease|hide|reveal|bring|switch|expand|collapse|describe|outline|break down|walk me through|read back|rephrase|continue|clarify|go back|go forward|refresh|reload|pin|unpin|mute|unmute)\b", re.I)


# Speech meant for Bossmouse that starts with no command word. The reasoning
# step works out what to do with it (reason.py).
ADDRESSED = re.compile(
    r"^(?:(?:hey[, ]+)?(?:skyfall|boss ?mouse)\b|please\b|(?:can|could|would|will) you\b|i (?:want|need|would like|wish)\b|i['’]d like\b|"
    r"(?:let['’]?s|let us|help me|give me|get me|take me|bring me|remind me|put|turn|add|remove|delete|send|call|book|order|buy|"
    r"message|text|email|download|upload|install|save|pick|choose|skip|mark|sign|log|join|start|answer|solve|finish|"
    r"complete|fill|connect|disconnect|share|record|capture|take|empty|clean|maximi[sz]e|minimi[sz]e|pull up|"
    r"is|are|does|do|did|should|has|have)\b)", re.I)
# "Close the current tap": recognizers hear tab as these.
_HEARD_TAB = re.compile(r"\b(?:tap|tub|table|tack|tabs|tablet|cab)(?=[ .!?]*$)", re.I)


def heard_tab(text):
    """Repair only a sentence that then closes the current tab and nothing else."""
    fixed = _HEARD_TAB.sub("tab", text)
    if fixed != text and re.search(r"\b(?:this|current|active|selected)\b", text, re.I) and workflows.foreground_close(fixed) == "frontTab":
        return fixed
    return text


def focus_math(text):
    """Only a named tab selection plus independently validated local arithmetic."""
    if len(text) > 260 or NEGATIVE.search(text) or LITERAL.search(text):
        return None
    parts = re.split(r"[,;]? +and (?:also )?(?=calculate )", text, flags=re.I)
    if not 2 <= len(parts) <= 4:
        return None
    first = workflows.spoken_browser(parts[0])
    op = workflows.tab_operation(first)
    if not op or op[0] != "focusTab":
        return None
    from .refine import refine
    reads = [refine(part) for part in parts[1:]]
    if all(local_jobs(part) for part in reads):
        return " and ".join([first, *reads])
    return None


def spoken_request(text):
    # People pause around a wake word. Only strip a request prefix at the start.
    candidate = re.sub(r"^(?:(?:(?:hey[, ]+)?(?:skyfall|boss ?mouse)|please|can you|could you|would you|uh+|um+|erm+)[, .!?]+)+",
                       "", text.strip(), flags=re.I)
    direct = re.sub(r"^i (?:want|would like|need) you to +", "", candidate, flags=re.I)
    if COMMAND.match(direct) or public_lookup.readback(direct):
        candidate = direct
    candidate = re.sub(r"^help me +(?=(?:calculate|draft|open|close|list|start project|show project|resume project) )",
                       "", candidate, flags=re.I)
    # Repair common stutters only in a complete, reversible focus command.
    focus = re.sub(r"^(?:switch[, ]+)+to (?:uh+[, ]+|um+[, ]+)?", "switch to ", candidate, flags=re.I)
    if focus != candidate and (op := workflows.tab_operation(focus)) and op[0] == "focusTab":
        candidate = focus
    if combined := focus_math(candidate):
        return combined
    candidate = continuation(candidate)
    if not NEGATIVE.search(candidate) and not LITERAL.search(candidate):
        # Only repair a complete, recognized editor instruction.
        from .refine import number
        match = re.fullmatch(
            r"((?:in |on )?(?:adobe )?(?:canvas?|photo ?shop)[, ]+(?:set|change|prepare|configure) (?:the |custom |canvas |document |design |image |size |dimensions |to |blank )*)"
            r"([a-z0-9 -]+?) (?:by|times|x|×) ([a-z0-9 -]+?)(?: pixels| px)?[.!?]*",
            candidate, re.I)
        if match:
            prefix = re.sub("photo shop", "Photoshop", match[1], flags=re.I)
            prefix = re.sub(r"^(in |on )?canvas(?=[, ])", r"\1Canva", prefix, flags=re.I)
            proposed = f"{prefix}{number(match[2])} by {number(match[3])} pixels"
            if workflows.canvas_size(proposed):
                return proposed
    from ..public_lookup import alphabet_share_symbol
    if symbol := alphabet_share_symbol(candidate):
        return "Stock price of " + symbol
    if is_stop(candidate):
        return candidate
    # Preserve explicitly named tabs before the generic site-launch rewrite.
    candidate = workflows.spoken_browser(candidate)
    if workflows.tab_operation(candidate):
        return candidate
    if workflows.independent_site(candidate):
        candidate = re.sub(r"^(?:open up|take me to|bring up|show me|pull up|visit|switch to|navigate to) ", "Open ", candidate, flags=re.I)
    # A quick sequence can be returned as a single transcript. Split only
    # independent read-only requests, never a correction or dictated content.
    if (len(candidate) <= 450 and not NEGATIVE.search(candidate) and not LITERAL.search(candidate)
            and not re.search(r'["“”`]|\b(?:instead|actually|cancel|stop|using|previous|that result|it|then use)\b', candidate, re.I)):
        parts = re.split(r"(?:[.?!;,]+\s*|\s+)(?:(?:and )?then |and )?(?=(?:calculate|explain|define|what is|why does|how does) )",
                         candidate, maxsplit=4, flags=re.I)
        if 1 < len(parts) <= 4 and all(re.match(r"^(?:calculate|explain|define|what is|why does|how does) ", p, re.I) for p in parts):
            joined = " and ".join(refine(p) if p.lower().startswith("calculate ") else p for p in parts)
            batch = workflows.drafts(joined)
            if local_jobs(joined) or (len(batch)==len(parts) and all(k in {"local","answer"} for k,_ in batch)):
                return joined
    return workflows.refine_batch(candidate, refine)


def continuation(text):
    clean = re.sub(r"^(?:and then|then|and)[, ]+", "", text, flags=re.I)
    if clean != text and not NEGATIVE.search(clean) and not LITERAL.search(clean):
        if COMMAND.match(clean) or media_reference(clean):
            return clean
    return text


_LATE = re.compile(r",? (?:actually|instead)[.!?]*$", re.I)  # "open Netflix actually": it replaces the last request


def replacement(text):
    match = re.fullmatch(
        r"(?:(?:actually[, ]+)?(?:don't do that|do not do that|scratch that|cancel that|forget that|stop that|never mind|no wait|no|actually|instead|change that to))"
        r"[,!. ]+(?:(?:and|then|instead|please) )*(.+)", text.strip().replace("’","'"), re.I)
    if match:
        command = re.sub(r"\s+instead[.!?]*$", "", match[1], flags=re.I).strip()
        if (COMMAND.match(command) or media_reference(command)) and not NEGATIVE.search(command) and not LITERAL.search(command):
            return command
    return None


def allowed(s):
    return s.owner and (is_local(s.cfg.stt) or hosted_ready(s.cfg)) and s.mode == "background" and not s.target_app and not s.guard_tripped()


utterance_timing = ContextVar("utterance_timing",default=None)


# Silence that ends a request, in 20 ms frames.
QUICK = 18  # 0.36 s: the words are a complete everyday command
PATIENT = 65  # 1.3 s: anything else, a breath in a long request included
SETTLED = 100  # 2 s: after six seconds of speech people stop longer to think
WAITING = 130  # 2.6 s: the sentence is plainly not finished
LONGEST = 6000  # two minutes of one request
SHOWN = 1500  # the words appear while speaking for the first 30 s; all are decoded at the end
UNFINISHED = re.compile(
    r"(?:^|\b)(?:and|then|or|but|so|because|if|when|while|that|which|to|the|a|an|my|your|this is|of|in|on|at|for|with|from|into|about|"
    r"can you|could you|would you|will you|please|i want|i want you|i want you to|i need|i need you|let's|use|using|make|also|"
    r"first|after that|next|uh|um|like|is|are)[,.… ]*$|[,…]$|\.\.\.$", re.I)


# Words that go on with what was just said and are no request of their own:
# "open YouTube" ... "in Safari", "draft an email" ... "I mean a message".
CARRY = 4.0  # seconds after the last word in which they belong to it
CARRIES_ON = re.compile(
    r"^(?:(?:and|but) )?(?:in|on|at|for|with|from|to|of|about|into|by|using|called|named|which|who|whose|where|because|so that|"
    r"the (?:one|first|second|third|last|other)|not the|but not|only the|as well|too|"
    r"(?:no |sorry |wait |oh )*(?:i mean|i meant|sorry|rather|or rather|make (?:that|it)))\b", re.I)
# Doing these a second time would do harm or do it twice.
ONCE = re.compile(r"\b(?:close|quit|delete|remove|send|post|submit|publish|buy|pay|order|book|type|write|paste|reply|undo|redo|next|previous|skip|"
                  r"duplicate|add|empty|discard|save|upload|download|call|text|message)\b", re.I)


class HandsFree:
    backend = SimpleNamespace(name="local:stream")

    def __init__(self, s):
        self.unsure_t = -1e9
        self.times = {}  # when each finished turn began and ended
        self.said = None  # (words, when they ended): what may still go on after a pause
        self.missed = None  # (time, words) that were heard and not understood
        self.s = s
        self.reply_active = False
        self.buffer = bytearray()
        self.pre = deque(maxlen=16)
        self.worker = None
        self.overflow = False
        self.levels = deque(maxlen=35)
        self.floor = -60.0
        self.recent = 0
        self.pending = deque()
        self.asides = set()  # requests said during a task, being understood
        self.dispatcher = None
        self.panel_pending = deque()
        self.panel_worker = None
        self.panel_running = ""
        self.queue = deque()
        self.preview = None
        self.reset()

    @property
    def reply_active(self):
        return self._reply_active

    @reply_active.setter
    def reply_active(self, active):
        if getattr(self, "_reply_active", False) and not active:
            if self.overlap and self.interrupted:
                # Keep the tail quarantined until silence. "Stop the timer"
                # must not be split into "stop" and an unrelated new turn.
                self._reply_active = False
                return
            # Don't attach speaker audio to the next command during the silence window.
            if self.parts and not self.overlap and self.voiced >= 7:
                # The user finished just before playback, still awaiting endpoint silence.
                self.submit(True)
            elif self.overlap and self.voiced >= 7:
                self.submit(True)  # overlap can only interrupt, never execute
            self.reset()
            self.buffer.clear()
            self.levels.clear()
            self.overflow = False
            self.floor = -60.0
        self._reply_active = active

    def reset(self):
        self.overlap = False
        self.parts = []
        self.peak = -120.0
        self.quiet = self.voiced = 0
        self.turn = object()
        self.fast_focus = None
        self.previewed = None
        self.early = False
        self.interrupted = False
        self.last_partial = ""
        self.next_decode = 55
        self.pre.clear()

    def cancel_tools(self):
        self.reset()
        self.queue.clear()
        self.preview = None
        self.buffer.clear()
        self.overflow = False
        self.levels.clear()
        self.recent = 0
        self.pending.clear()
        self.panel_pending.clear()
        self.panel_running = ""
        cancelled = []
        for task in (self.worker, self.dispatcher, self.panel_worker, *self.asides):
            if task and task is not asyncio.current_task() and not task.done():
                task.cancel()
                cancelled.append(task)
        return cancelled

    async def publish_panel_queue(self, note=""):
        if self.s.live is self:
            await self.s.emit("live.queue", running=self.panel_running,
                              pending=list(self.panel_pending), note=note)

    async def edit_panel_queue(self, op, *, text="", items=None, expected=None):
        if not allowed(self.s) or self.s.stopping:
            raise ValueError("Start Live before editing its queue.")
        if op == "stop":
            await self.s.stop()
            await self.publish_panel_queue("Stopped")
            return
        if op == "replace_next":
            if not self.panel_pending or self.panel_pending[0] != expected:
                raise ValueError("The next task changed. Review the queue and try again.")
            if not isinstance(text, str) or not text.strip() or len(text) > 2000:
                raise ValueError("Enter a task of at most 2000 characters.")
            self.panel_pending[0] = text.strip()
        elif op == "queue":
            if (not isinstance(items, list) or not 1 <= len(items) <= 12
                    or any(not isinstance(item, str) or not item.strip() or len(item) > 2000 for item in items)):
                raise ValueError("Enter up to 12 tasks of at most 2000 characters each.")
            if len(self.panel_pending) + len(items) > 12:
                raise ValueError("The queue holds up to 12 waiting tasks.")
            self.panel_pending.extend(item.strip() for item in items)
            if self.panel_worker is None or self.panel_worker.done():
                self.start_panel_worker()
        await self.publish_panel_queue()

    def start_panel_worker(self):
        self.panel_worker = asyncio.create_task(self.run_panel_queue())
        self.panel_worker.add_done_callback(self.panel_finished)

    def panel_finished(self, worker):
        # A submission can arrive during the final status write. It saw a
        # running worker, but the worker had already exited its drain loop.
        if (self.panel_worker is worker and self.panel_pending and self.s.live is self
                and allowed(self.s) and not self.s.stopping):
            self.start_panel_worker()

    async def run_panel_queue(self):
        s = self.s
        note = ""
        try:
            while self.panel_pending and s.live is self and allowed(s) and not s.stopping:
                if s.turn_busy() or self.pending or self.parts or (self.worker and not self.worker.done()):
                    await asyncio.sleep(.1)
                    continue
                self.panel_running = self.panel_pending.popleft()
                await self.publish_panel_queue()
                if s.live is not self or not allowed(s) or s.stopping:
                    break
                previous_job = s.job
                # Only wait for reads spawned by this submission. A voice
                # request may enqueue unrelated work while start is suspended.
                reads = []
                token = panel_reads.set(reads)
                try:
                    result = await s.start(self.panel_running, user=True)
                finally:
                    panel_reads.reset(token)
                failed = result is False
                results = [result]
                while reads:
                    batch, reads[:] = list(reads), []
                    outcomes = await asyncio.gather(*batch)
                    results.extend(outcomes)
                    failed |= any(value is False for value in outcomes)
                if failed:
                    note = "Queue stopped · Task failed"
                    break
                if s.job is not None and s.job is not previous_job:
                    await s.job
                # A routing read can delegate to the desktop planner.
                for result in results:
                    if not isinstance(result, dict) or result.get("task_id") is None:
                        continue
                    outcome = s.describe_mcp(s.tasks.get(result["task_id"])).get("outcome")
                    if outcome != "completed":
                        self.panel_pending.clear()
                        note = "Queue stopped · " + (outcome or "Task unfinished").replace("_", " ")
                        return
                self.panel_running = ""
            if not note and self.panel_running == "" and not self.panel_pending:
                note = "Queue finished processing"
        except asyncio.CancelledError:
            raise
        except Exception:
            self.panel_pending.clear()
            note = "Queue stopped · Couldn’t finish the task"
        finally:
            self.panel_running = ""
            self.panel_pending.clear()
            await self.publish_panel_queue(note)

    async def close(self):
        await asyncio.gather(*self.cancel_tools(), return_exceptions=True)

    def feed_audio(self, pcm):
        if not allowed(self.s):
            return
        self.buffer.extend(pcm)
        while len(self.buffer) >= 960:
            frame = bytes(self.buffer[:960])
            del self.buffer[:960]
            db = rms_dbfs(frame)
            self.levels.append(db)
            self.peak = max(db, self.peak)
            # A steady fan can sit above a fixed silence threshold indefinitely.
            # Learn only stable ambient levels, never the peak of a spoken word.
            if len(self.levels) == self.levels.maxlen and max(self.levels) - min(self.levels) < 6:
                ambient = max(self.levels)
                if ambient < -38 or ambient < self.peak - 9 or self.overflow:
                    self.floor = max(-65.0, min(-28.0, ambient))
            elif not self.parts and db < self.floor:
                self.floor = max(-65.0, self.floor * .9 + db * .1)
            elif self.parts and len(self.levels)==self.levels.maxlen:
                # A varying noise floor can keep several phrases in a single
                # recording. Count a sustained drop relative to the phrase.
                if self.peak > -35 and max(self.levels) < self.peak - 16:
                    self.floor = max(self.floor, min(-33.0, sorted(self.levels)[24]))
            sound = db > max(-54.0, self.floor + 7)
            if db < -65 and not self.parts:
                self.floor = -60.0
            if self.overflow:
                self.quiet = 0 if sound else self.quiet + 1
                if self.quiet >= 22:
                    self.overflow = False
                    self.reset()
                continue
            if not self.parts:
                self.pre.append(frame)
                if not sound:
                    continue
                self.parts = list(self.pre)
                self.s.speech_began()
            else:
                self.parts.append(frame)
            if sound and self.reply_active:
                if not self.overlap:
                    self.next_decode = self.voiced + 14
                self.overlap = True
            self.voiced += int(sound)
            self.quiet = 0 if sound else self.quiet + 1
            if len(self.parts) >= LONGEST:
                # Never throw a long request away: do what was said so far.
                if self.voiced >= 7:
                    self.submit(True)
                self.reset()
                self.overflow = True
                self.notice("That was two minutes. I’m working on what you said so far.")
            # Decode during the endpoint pause. Only a final frame with no
            # intervening speech can consume that result.
            elif (self.first_look() <= self.quiet < self.pause() and self.voiced >= 7 and not self.overlap
                  and self.previewed != (self.turn, self.voiced)
                  and not self.queue and (not self.worker or self.worker.done())):
                self.previewed = (self.turn, self.voiced)
                self.submit(False, preview=True)
            elif self.quiet >= self.pause() or (self.quiet >= 12 and not self.overlap
                  and self.fast_focus == (self.turn, self.voiced)):
                if self.voiced >= 7:
                    self.submit(True)
                self.reset()
            # Re-decode a bounded growing window locally. Skip missed ticks
            # instead of queueing old snapshots ahead of a completed turn.
            # Only on this Mac: a hosted service hears whole requests.
            elif (not self.interrupted and not self.quiet and (self.overlap or is_local(self.s.cfg.stt))
                  and len(self.parts) <= SHOWN and self.voiced >= self.next_decode and not self.queue
                  and (not self.worker or self.worker.done())):
                self.next_decode = self.voiced + (12 if self.overlap else min(60, 25 + self.voiced // 10))
                self.submit(False)

    def pause(self):
        """Silent frames (20 ms) that end the request. People stop to think in
        the middle of a sentence, so only a request that is already complete
        ends quickly, and one that stops at "and" or "can you" waits longer."""
        if self.overlap:
            return QUICK
        patient = SETTLED if self.voiced >= 300 else PATIENT
        if not self.preview or self.preview[:2] != (self.turn, self.voiced):
            return patient
        text = self.preview[2]
        if UNFINISHED.search(text):
            return WAITING
        if is_stop(text) or getattr(self.s, "expects", lambda _: False)(text):
            return QUICK
        wordings = getattr(self.s, "wordings", None)
        if spoken.understand(clean_transcript(text), wordings) or workflows.tab_operation(workflows.spoken_browser(text)):
            return QUICK
        return patient

    def first_look(self):
        """Quiet frames before the words so far are read. A hosted service is
        asked less often: every ask sends the whole request again."""
        if is_local(self.s.cfg.stt):
            return 6
        return 12 if self.voiced < 300 else 30

    def notice(self, message):
        async def report():
            if self.s.live is self:
                await self.s.emit("error", code="audio", message=message)
        asyncio.create_task(report())

    def submit(self, final, preview=False):
        if final:
            self.queue = deque(item for item in self.queue if item[2])
            now = time.monotonic()
            while len(self.times) > 8:
                self.times.pop(next(iter(self.times)))
            self.times[self.turn] = (now - len(self.parts) * 0.02, now - self.quiet * 0.02)
        if len(self.queue) >= 8:
            if final:
                self.notice("Live is catching up. Repeat the last command.")
            return
        self.queue.append((self.turn, b"".join(self.parts), final, self.overlap, self.voiced, preview, self.interrupted, time.monotonic()))
        if not self.worker or self.worker.done():
            self.worker = asyncio.create_task(self.run())

    async def deliver(self, text, submitted):
        token=utterance_timing.set([submitted,time.monotonic(),False])
        try:
            await self.s.listen(b"",transcript=text)
        finally:
            utterance_timing.reset(token)

    async def to_the_mind(self, raw, text, submitted):
        """The words as they were heard. What they mean, whether they change
        the running task and whether they were for Bossmouse at all is judged
        by the one brain, not by their wording."""
        s = self.s
        addressed = bool(ADDRESSED.match(clean_transcript(raw)))
        if len(text.split()) < 2 and not (addressed or s.awaits_reply() or s.instant_control(text)):
            self.missed = (time.monotonic(), raw)
            return
        s.overheard = not (addressed or s.awaits_reply())
        await s.emit("live.transcript", role="user", text=text[:2000], final=True)
        text = re.sub(r"^(?:skyfall|boss ?mouse)[, ]+", "", text, flags=re.I)
        if s.turn_busy() and getattr(s.planning, "tools", None) is None and not s.instant_control(text):
            await self.after_this(text, submitted)
            return
        token = utterance_timing.set([submitted, time.monotonic(), False])
        try:
            await s.start(text, user=True)
        finally:
            utterance_timing.reset(token)

    async def drain(self):
        """Keep transcription free for corrections while the desktop is busy."""
        s = self.s
        while self.pending and s.live is self and allowed(s):
            text, submitted = self.pending[0]
            if s.turn_busy():
                if s.job and not s.job.done():
                    await asyncio.wait([s.job], timeout=.2)
                else:
                    await asyncio.sleep(.1)
                continue
            self.pending.popleft()
            try:
                await self.deliver(text, submitted)
            except Exception:
                await s.emit("error", code="audio", message="Couldn’t start the waiting request. Please repeat it.")

    async def after_this(self, text, submitted):
        """Keep the request until the running task is done. Nothing that was
        said is dropped because the task took long."""
        s = self.s
        if len(self.pending) >= 8:
            self.notice("Eight requests are waiting. Please repeat the last one later.")
            return
        self.pending.append((text, submitted))
        await s.emit("answer.preview", text="Next: " + text[:80])
        if not self.dispatcher or self.dispatcher.done():
            self.dispatcher = asyncio.create_task(self.drain())

    def going_on(self, text, began):
        """The whole request when `text`, begun at `began`, goes on with the
        one before: people stop in the middle of a sentence for longer than
        any pause that ends it. None when it is a request of its own, or when
        what was asked first has been done and must not happen twice."""
        if not self.said or not -0.5 <= began - self.said[1] <= CARRY:
            return None
        before = self.said[0]
        if is_stop(before) or is_stop(text) or not (CARRIES_ON.match(text) or UNFINISHED.search(before)):
            return None
        if ONCE.search(before) and not UNFINISHED.search(before):
            brain = getattr(self.s, "planning", None)
            if not self.s.turn_busy() or getattr(brain, "_acted", True):
                return None
        before = before.rstrip(" .,!?…")
        if re.match(r"I\b", text):
            return before + ", " + text
        return before + " " + text[:1].lower() + text[1:]

    async def aside(self, text, submitted):
        """Words said while a task runs: a change to it, something that can be
        done alongside, or the next task."""
        try:
            if not await self.s.while_busy(text):
                await self.after_this(text, submitted)
        except asyncio.CancelledError:
            raise
        except Exception:
            await self.after_this(text, submitted)

    async def run(self):
        s = self.s
        while self.queue and s.live is self and allowed(s):
            turn, pcm, final, overlap, voiced, preview, already_cut, submitted = self.queue.popleft()
            if not final and (turn != self.turn or overlap != self.overlap):
                continue
            try:
                if final and self.preview and self.preview[:2] == (turn, voiced) and not overlap:
                    text = self.preview[2]
                else:
                    # Endpoint previews may become final. Only disposable, non-actionable
                    # partials skip acoustic review. Keep overlap and early-open guarded.
                    token = display_partial.set(not (final or preview or overlap))
                    try:
                        async with asyncio.timeout(20 if final else (4 if preview or overlap else 1)):
                            text = (await s.transcribe(pcm)).strip().strip(" .!?")
                    finally:
                        display_partial.reset(token)
                if preview:
                    if text and s.live is self:
                        self.preview = (turn, voiced, text)
                        # Only a complete reversible tab selection may use 240ms
                        # of silence. Any resumed speech invalidates this preview.
                        if (turn == self.turn and not NEGATIVE.search(text) and not LITERAL.search(text)
                                and (op := workflows.tab_operation(workflows.spoken_browser(text)))
                                and op[0] == "focusTab"):
                            self.fast_focus = (turn, voiced)
                    continue
                if final:
                    self.preview = None
                if s.live is not self or not allowed(s) or not text:
                    continue
                if not final and (turn != self.turn or overlap != self.overlap):
                    continue
                # Never turn speaker leakage into a desktop action.
                if overlap:
                    cue = re.sub(r"^(?:hey[, ]+)?sky *fall[, ]+", "", text, flags=re.I)
                    stop = is_stop(cue) or bool(re.fullmatch(
                        r"(?:please )?(?:stop (?:speaking|talking|reading|the voice)|be quiet|quiet please|pause speaking)", cue, re.I))
                    # This channel receives overlap only with client echo cancellation.
                    # Cut playback on speech, even without an imperative. Never
                    # dispatch a desktop action from the mixed audio segment.
                    if (self.reply_active and not already_cut and not self.interrupted
                            and any(c.isalnum() for c in cue)):
                        self.interrupted = True
                        await s.emit("speech.interrupt")
                    if final and not stop and (COMMAND.match(cue) or replacement(cue)):
                        self.notice("I paused. Please repeat the command after the pause.")
                    if final and is_stop(cue):
                        self.pending.clear()
                        await s.emit("speech.cancel")
                        await s.stop()
                    continue
                if not final:
                    if text != self.last_partial:
                        self.last_partial = text
                        await s.emit("live.transcript", role="user", text=text[:2000], final=False)
                    if (
                        not self.early and not self.overlap and s.live is self and allowed(s)
                        and turn == self.turn
                        and not s.turn_busy()
                        and not getattr(s, "one_mind", lambda _: False)(text)
                        and (
                            PLAY.match(text)
                            or re.fullmatch(r"open you\s*tube[,.]? (?:and then|and play|then play)", text, re.I)
                        )
                        and not re.search(r"\b(no|wait|cancel|actually|stop|instead|don't)\b", text, re.I)
                    ):
                        await s.start("Open YouTube", user=True)
                        self.early = True
                        self.opened = turn
                        self.recent = time.monotonic() + 30
                    continue
                raw = s.spoken_words = text
                s.overheard = False
                text = clean_transcript(text)
                if not text:
                    continue
                began, ended = self.times.pop(turn, (submitted, submitted))
                if whole := self.going_on(text, began):
                    raw = s.spoken_words = text = whole
                    if s.turn_busy():
                        await s.stop(notify=False)
                    self.pending.clear()
                self.said = (text, ended)
                if getattr(s, "one_mind", lambda _: False)(text) and not is_stop(text):
                    await self.to_the_mind(raw, text, submitted)
                    continue
                # An everyday command in any wording is for Bossmouse.
                wrong = getattr(s, "called_wrong", lambda _: False)(text)
                everyday = None if manual.learn_request(text) or replacement(text) or _LATE.search(text) or PLAY.match(text) else spoken.understand(text, getattr(s, "wordings", None))
                text = everyday.text if everyday else heard_tab(spoken_request(text))
                if not text:
                    continue
                if everyday and hasattr(s, "used_wording"):
                    s.used_wording(raw)
                if everyday and self.missed:
                    # Said again in other words: the first wording meant this.
                    # Twice the same way, and it is remembered (never guessed).
                    (at, first), self.missed = self.missed, None
                    if time.monotonic() - at < 15 and (learn := getattr(s, "learn_wording", None)):
                        await learn(first, everyday.text, s.learning_epoch, 2)
                # A trailing correction belongs to the command, never the app name.
                if re.fullmatch(r"(?:close|shut|dismiss) .+ (?:table|tap|tub)[.!?]?",text,re.I):
                    self.notice("I heard “"+text[:100]+"”. To close a browser tab, say ‘Close the tab named’ followed by its title.")
                    continue
                if not NEGATIVE.search(text) and not LITERAL.search(text) and re.fullmatch(r"(?:open|launch) [\w .-]+,? (?:actually|instead)", text, re.I):
                    text = "Actually, " + re.sub(r",? (?:actually|instead)$", "", text, flags=re.I)
                if re.match(r"^(?:(?:actually|instead)[, ]+)?(?:open|launch|go to) ", text, re.I) and not re.search(r"you\s*tube", text, re.I):
                    self.recent = 0
                opened = getattr(self, "opened", None) == turn
                # Only disambiguate the film title in a trailer request, never dates.
                if re.match(r"^(?:open you\s*tube|play|then play|and play)\b", text, re.I):
                    text = re.sub(r"\bJune (3|three)(?= (?:movie |official )?trailer\b)", r"Dune \1", text, flags=re.I)
                match = PLAY.match(text)
                deadline = getattr(s, "awaiting_movie", None)
                movie = workflows.movie_request(text, deadline is not None and s.clock.now() < deadline,
                    any(q.startswith("Netflix title: ") for q,_ in s.recall()))
                if movie and movie[0] in {"title","repeat","cancel","ask","open"}:
                    self.recent = 0
                elif (public_lookup.readback(text) or workflows.canvas_size(text)
                      or (workflows.FOLLOWUP.match(text) and s.recall())):
                    pass
                elif media_reference(text):
                    pass
                elif match and opened:
                    text = "Play " + match[1] + " on YouTube in the existing tab and verify playback"
                elif SITE.fullmatch(text):
                    if opened:
                        continue
                    self.recent = time.monotonic() + 30
                elif (
                    time.monotonic() < self.recent
                    and re.match(r"^(?:and |then )?play ", text, re.I)
                    and not re.search(r"\b(on|in|using|via)\b", text, re.I)
                ):
                    text = re.sub("^(and |then )?", "", text, flags=re.I) + " on YouTube and verify playback"
                elif not everyday and not wrong and not getattr(s, "wrong_site", lambda _: None)(text) and not getattr(s, "follows", lambda _: False)(text) and not getattr(s, "expects", lambda _: False)(raw) and not spoken.several(text, getattr(s, "wordings", None)) and not research.ask(text) and not workflows.game(text) and not workflows.laptop_job(text) and not manual.learn_request(text) and not manual.task_app(text) and not recent_files.wanted(text) and not self_settings.request(text) and not is_stop(text) and not replacement(text) and not COMMAND.match(text) and not workflows.length_followup(text) and not workflows.FOLLOWUP.match(text) and not workflows.tab_operation(text) and not workflows.foreground_close(text) and not workflows.fresh_request(text) and not workflows.learn_tools(text) and not adaptive.corrected_tab(text) and not adaptive.command(workflows.clean(text)) and not workflows.observe_only(text) and not adaptive.correction(text) and not getattr(s, "visual_followup", lambda _: None)(text):
                    if not is_local(s.cfg.stt) and len(text.split()) >= 2 and getattr(s, "thinks", lambda _: False)(text):
                        # The sound was understood by a hosted service anyway:
                        # the model judges whether it was for Bossmouse.
                        s.overheard = not ADDRESSED.match(clean_transcript(raw))
                    # "Don't ..." is never handed on: guessing could do the opposite.
                    elif NEGATIVE.search(text) or not (ADDRESSED.match(clean_transcript(raw)) or ADDRESSED.match(text)):
                        self.missed = (time.monotonic(), raw)
                        # Overheard speech starts nothing and goes to no planner, but never
                        # looks like Bossmouse broke: say what was heard.
                        if len(text.split()) >= 3 and time.monotonic() - self.unsure_t > 30:
                            self.unsure_t = time.monotonic()
                            self.notice("I heard “" + text[:100] + "”. If that was for me, start with “Bossmouse”.")
                        continue
                    if len(text.split()) < 2:
                        self.notice("I missed the action. Try “Draft an email about Thursday” or hold Control + Option + K.")
                        continue
                await s.emit("live.transcript", role="user", text=text[:2000], final=True)
                text = re.sub(r"^(?:skyfall|boss ?mouse)[, ]+", "", text, flags=re.I)
                if replacement(text) or is_stop(text):
                    self.pending.clear()
                elif (s.turn_busy() or self.pending) and not (
                    (everyday and everyday.control) or self_settings.request(text) or workflows.tab_operation(text) or workflows.foreground_close(text) or focus_math(text) or local_jobs(text) or site_audit.request(text)
                    or (getattr(s, "eyes", None) and s.eyes.ready and workflows.observe_only(text))
                    or (getattr(s, "mode", None) == "background" and not getattr(s, "target_app", None)
                        and getattr(s, "owner", False) and not getattr(s, "local", True)
                        and not getattr(s, "routines", None)
                        and (workflows.mixed_plan(text) or workflows.public_batch(text) or
                             (workflows.text_capable(s.cfg.provider) and workflows.drafts(text))))
                    or text.lower() in {"cancel that", "actually stop", "stop that"}
                ):
                    if hasattr(s, "while_busy") and s.turn_busy() and s.thinks(text):
                        task = asyncio.create_task(self.aside(text, submitted))
                        self.asides.add(task)
                        task.add_done_callback(self.asides.discard)
                    else:
                        await self.after_this(text, submitted)
                    continue
                if s.live is self and allowed(s):
                    await self.deliver(text, submitted)
            except UnclearSpeech:
                if final and not overlap:
                    self.notice("I heard conflicting words. Please repeat that request.")
            except Exception:
                if final:
                    await s.emit(
                        "error",
                        code="audio",
                        message="Live couldn’t process that command. Check your local voice model.",
                    )
