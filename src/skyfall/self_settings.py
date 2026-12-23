"""Recognize explicit settings commands only from first-party user input."""
import re


_VOICE = re.compile(
    r"^(?:(?:hey )?(?:skyfall|boss ?mouse)[, ]+|(?:can|could|would) you |please |(?:uh+|um+)[, ]+)*"
    r"(?P<change>(?:turn on[, ]+)?use (?:your |the )?voice|"
    r"(?:turn|switch) (?:the |your )?(?:voice|voice output|spoken replies|voice replies) on|"
    r"(?:turn on|switch on|enable|unmute) (?:the |your )?(?:voice output|voice replies|spoken replies|voice)|"
    r"unmute(?: yourself)?|(?:use|switch to) (?:the |your )?(?:google(?:'s)? )?(?:gemini(?:'s)? )?(?:female )?"
    r"(?:sulafat|aoede|kore|zephyr|gemini voice|system voice|mac voice|voice)(?: voice)?|"
    r"(?:answer|reply|respond|speak)(?: to me)? (?:out loud|aloud|using your voice|with your voice)|speak to me)"
    r"(?:(?:[,.:; ]+(?:and |then )?)(?P<tail>.+))?$",re.I)


def spoken_reply(text):
    """Return a local voice preference and an optional independent question."""
    if len(text)>4000 or not text.isprintable():
        return None
    line = " ".join(text.replace("’","'").split()).strip(" .!?")
    match = _VOICE.fullmatch(line)
    if not match:
        return None
    change = match["change"].lower()
    action = _single(change)
    if action not in ("system","sulafat","kore","aoede","zephyr"):
        action = "unmute"
    tail = (match["tail"] or "").strip(" ,.")
    if not tail or re.fullmatch(r"(?:please|tell me|speak|answer me|talk to me|say something)(?: please)?",tail,re.I):
        return action, ""
    if not re.match(r"^(?:tell me|what|who|why|how|when|where|which|is|are|does|do|explain|define|compare|describe|calculate|answer|give me|summari[sz]e|can|should|would)\b",tail,re.I):
        return None
    if re.search(r"\b(?:don't|do not|not to|never|without|stop speaking|mute|unmute|instead|turn off|disable)\b",tail,re.I):
        return None
    tail = re.sub(r"^tell me (?!$)(?=(?:what|when|where|how|why|who|which|calculate)\b)", "", tail, flags=re.I)
    tail = re.sub(r"^(?:tell me |what is |what's )?(?=\d+ *(?:times|plus|minus|divided by|[+*/×÷-]))","calculate ",tail,flags=re.I)
    return action, tail


def request(text):
    voice = spoken_reply(text)
    return voice[0] if voice else _single(text)


def _single(text):
    if len(text) > 400 or not text.isprintable():
        return None
    line = " ".join(text.lower().replace("’", "'").split()).strip(" .!?")
    line = re.sub(r"^(?:hey )?(?:skyfall|boss ?mouse)[, ]+", "", line)
    line = re.sub(r"^(?:(?:can|could|would) you )?(?:please )?", "", line).removesuffix(" please")
    if re.fullmatch(r"(?:mute(?: yourself| skyfall| boss ?mouse)?|(?:turn off|disable|mute) (?:the |your )?(?:spoken replies|voice replies|voice output|voice)|stop speaking)", line):
        return "mute"
    if re.fullmatch(r"(?:unmute(?: yourself| skyfall| boss ?mouse)?|(?:turn on|enable) (?:the |your )?(?:spoken replies|voice replies|voice output|voice))", line):
        return "unmute"
    change = re.fullmatch(
        r"(?:use|speak (?:in|with)|switch to|(?:set|switch|change) (?:(?:your|the|my) )?"
        r"(?:speech model|voice engine|voice|reply voice|spoken replies) to) "
        r"(?:(?:a|the|your) )?(?:(?:google(?:'s)? )?gemini(?:'s)? |google(?:'s)? )?"
        r"(?:(?:female|default) )?(sulafat|kore|aoede|zephyr|voice|system voice|mac voice)(?: voice)?", line)
    if change:
        name = change[1]
        if name in ("system voice", "mac voice") and not re.search(r"google|gemini", line):
            return "system"
        if name in ("sulafat", "kore", "aoede", "zephyr"):
            return name
        if name == "voice" and re.search(r"google|gemini|default", line):
            return "sulafat"
    if re.fullmatch(r"(?:set|switch|change) (?:your |the )?(?:voice|voice engine|reply voice) to (?:google(?: gemini)?|gemini)", line):
        return "sulafat"
    if re.fullmatch(r"(?:show|tell me|describe|explain)(?: me)? (?:your |skyfall's |boss ?mouse's )?(?:settings|configuration|technology|tech stack|voice settings|model settings)", line):
        return "info"
    if re.fullmatch(r"(?:what are you|how do you work|what can you do|what are your capabilities|what settings can you change)", line):
        return "capabilities"
    if re.fullmatch(r"(?:what(?:'s| is) (?:the |my |your )?(?:talk |voice |microphone )?shortcut|how do i (?:talk to you|use push to talk))", line):
        return "shortcut"
    if re.fullmatch(r"(?:why (?:is it|are you) (?:not )?using (?:the )?(?:google|gemini|gpt|astra).*|what(?:'s| is) (?:the |my |your )?(?:current )?(?:voice|speech model|planner|reply voice|model))", line):
        return "info"
    if re.match(r"(?:what|which|how|why|are|do|is|does|who|tell me)\b", line):
        if re.search(r"\b(?:you|your|skyfall|boss ?mouse|you're|my voice)\b", line) and re.search(
                r"\b(?:model[s]?|voice|speech|recognition|tts|stt|transcribe|transcription|planner|brain|engine|technology|tech stack|configuration|settings|built with|powered by|gpt|astra|gemini|parakeet|shortcut|mode|microphone|listening)\b", line):
            return "info"
    if re.match(r"(?:change|switch|set|use|enable|disable|turn on|turn off) (?:your |skyfall's |boss ?mouse's )(?:voice|model|planner|settings|speech|microphone|recognition)\b", line):
        return "unsupported"
    return None
