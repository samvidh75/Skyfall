"""What a push-to-talk recording asks for, before anything is planned.

  heard_speech(pcm, rate)   False for silence: nothing is transcribed (or sent
                            to a cloud speech service) for a recording without
                            a single loud enough moment
  clean_transcript(text)    drops the non-speech tags speech-to-text writes for
                            noise ("[BLANK_AUDIO]", "(coughing)", "[gunshot]", "♪")
  is_stop(text)             True when the whole utterance is a stop word
                            ("stop", "arrête", "توقف" ...): the session stops
                            the running task instead of starting a new one

Stop words are whole utterances only, so "stop the timer" stays a task.
"""

from __future__ import annotations

import re
import unicodedata

from .vad import rms_dbfs

# Quieter than this in every 30 ms window: digital or near silence. Far below
# speech from any microphone (about -40 to -15 dBFS), so a quiet speaker
# still gets through; a noisy room does too and is left to the transcript check.
SILENCE_DBFS = -55.0
_WINDOW_S = 0.03


def heard_speech(pcm: bytes, rate: int) -> bool:
    step = max(2, int(rate * _WINDOW_S) * 2)
    return any(rms_dbfs(pcm[i : i + step]) > SILENCE_DBFS for i in range(0, len(pcm), step))


# [BLANK_AUDIO], [ Silence ], (coughs), (music), *laughs*, ♪ ... ♪
_TAGS = re.compile(r"\[[^\]]*\]|\([^)]*\)|\*[^*]*\*|[♪♫]+")
# Words can stand in round brackets too: "all laptops (not the used ones)".
# Beside other words only what names a sound is a tag.
_SOUND = re.compile(
    r"\b(?:music|cough\w*|laugh\w*|chuckl\w*|giggl\w*|applau\w*|clapping|silen\w*|noises?|sigh\w*|breath\w*|inaudible|unintelligible|indistinct|"
    r"speaking|speaks|foreign|static|beep\w*|sneez\w*|snor\w*|sniff\w*|gasp\w*|groan\w*|humm?ing|singing|throat|gunshots?|barking|ringing|"
    r"footsteps|crying|scream\w*|whistl\w*|yawn\w*|crosstalk|blank.audio)\b", re.I)


_FILLER = re.compile(r"(?<=\w)[, ]+(?:uh|um|uhm|erm)\b(?![- ]*(?:huh|oh|uh)\b)[,.]?(?= +\w)", re.I)
# "Um, so open Canva": a filler that starts the request.
_LEADING = re.compile(r"^(?:(?:uh+|um+|uhm|erm+|hmm+)\b(?![- ]*(?:huh|oh|uh)\b)[,.… ]*)+(?=\w)", re.I)
# "open the the tab", "I want I want you to": said twice while thinking.
_STUTTER = re.compile(
    r"\b((?:the|a|an|to|in|on|of|for|and|it|is|i|you|my|this|with|can|should|"
    r"i want|i need|can you|could you|i want you|i want you to|in the|on the|to the|of the))(?:[, ]+\1\b)+", re.I)
# "very very very good": said three times or more it means what it means once.
# Digits and "no no no" stay as they were said.
_REPEATED = re.compile(r"\b(?!(?:no|bye|knock|stop|zero|one|two|three|four|five|six|seven|eight|nine)\b)([a-z']{2,})(?:[, ]+\1\b){2,}", re.I)
_CHROME = re.compile(r"^(?!.*\bbride\b)((?:please )?open [\w .]{2,40}?) (?:and|in|on|an|n) (?:groom|grome|crome|krome|chrom)(?=[.!?]*$)", re.I)


def clean_transcript(text: str) -> str:
    """The spoken words only; "" when the transcript holds nothing but noise tags."""
    if not any(unicodedata.category(ch)[0] in "LN" for ch in _TAGS.sub(" ", text or "")):
        return ""
    words = _TAGS.sub(lambda m: m[0] if m[0][0] in "(*" and not (_SOUND.search(m[0]) and len(m[0].split()) <= 5) else " ", text)
    # Fillers carry nothing, and split a request that is otherwise clear.
    words = " ".join(_FILLER.sub(" ", words).split())
    tidy = _REPEATED.sub(r"\1", _STUTTER.sub(r"\1", _LEADING.sub("", words)))
    if tidy != words:
        words = tidy[:1].upper() + tidy[1:] if words[:1].isupper() else tidy
    # "Open Netflix in Chrome" is often heard as "and Groom".
    return _CHROME.sub(r"\1 in Chrome", words)


def _norm(text: str) -> str:
    """Lower case, no punctuation except ' and -, no combining marks (Arabic
    short vowels, decomposed accents), single spaces."""
    s = unicodedata.normalize("NFD", text.replace("’", "'").lower())
    s = "".join(
        " " if unicodedata.category(ch)[0] == "P" and ch not in "'-" else ch
        for ch in s
        if unicodedata.category(ch) != "Mn"
    )
    return " ".join(s.split()).strip(" '-")


_STOP_WORDS = {
    # English
    "stop",
    "stop it",
    "stop now",
    "stop that",
    "stop stop",
    "cancel",
    "cancel that",
    "cancel it",
    "abort",
    "halt",
    "never mind",
    "nevermind",
    "freeze",
    # French
    "arrête",
    "arrete",
    "arrêtez",
    "arretez",
    "arrête-toi",
    "arrête toi",
    "arrête ça",
    "stoppe",
    "annule",
    "annuler",
    # Spanish, Portuguese
    "para",
    "pare",
    "detente",
    "alto",
    "cancela",
    "basta",
    "parar",
    # German
    "stopp",
    "abbrechen",
    "aufhören",
    "hör auf",
    # Arabic (with and without the article and hamza forms)
    "توقف",
    "وقف",
    "قف",
    "أوقف",
    "اوقف",
    "كفى",
    "إلغاء",
    "الغاء",
    "ألغ",
    "الغ",
    # Hindi, Chinese, Japanese, Korean, Russian
    "रुको",
    "बंद करो",
    "रुक जाओ",
    "停",
    "停止",
    "停下",
    "别动",
    "取消",
    "止めて",
    "やめて",
    "ストップ",
    "止まれ",
    "멈춰",
    "그만",
    "정지",
    "стоп",
    "остановись",
    "хватит",
    "отмена",
}
_STOP_WORDS = {_norm(w) for w in _STOP_WORDS}
_POLITE = r"hey|ok|okay|please|skyfall|boss ?mouse|s'il te plait|por favor|bitte|من فضلك"
_LEAD = re.compile(rf"^(?:(?:{_POLITE})\s+)+")
_TRAIL = re.compile(rf"(?:\s+(?:{_POLITE}))+$")


def is_stop(text: str) -> bool:
    s = _norm(clean_transcript(text))
    s = _TRAIL.sub("", _LEAD.sub("", s)).strip()
    # Only whole commands. "Don't stop", quoted instructions, "cancel my
    # order" and "stop the timer" must not cancel the current task.
    s = re.sub(r"^(?:(?:actually|no|please|can you|could you|would you|just|uh|um) )+", "", s)
    if re.fullmatch(r"(?:(?:stop|cancel|abort|halt)(?: (?:it|this|that|everything|all|all tasks|all commands|what you(?:'re| are) doing|doing that|(?:the |my |this |that )?(?:current |last |previous )?(?:task|request|command|action)))?(?: (?:right )?now)?|(?:don't|dont|do not) (?:do (?:that|it|this)|continue|proceed)|(?:scratch|forget|drop|skip) (?:that|it)|never mind|nevermind|hold on|wait|that(?:'s| is) enough|enough|leave it)", s):
        return True
    if s in _STOP_WORDS:
        return True
    # "stop, stop" / "arrête arrête"
    parts = s.split()
    return len(parts) in (2, 3) and len(set(parts)) == 1 and parts[0] in _STOP_WORDS
