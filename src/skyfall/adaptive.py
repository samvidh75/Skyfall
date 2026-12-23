"""Local personalization. Store bounded signals, never screenshots or executable steps."""
import re
from contextlib import closing
import sqlite3

from . import tool_learning

# Never rewrite an action, an address, a negative, or a command that mutates data.
LABEL = r"[a-z][a-z0-9 -]{1,35}"
UNSAFE = re.compile(r"\b(?:not|never|no|dont|except|instead|and|or|then|close|send|pay|delete|quit|open|password|key|secret|token|cancel|stop|change|click|type|run|buy)\b", re.I)
TEACH = re.compile(rf"(remember|forget) (?:pronunciation|tab name) ({LABEL}?)(?: means ({LABEL}))?$", re.I)
SWITCH = re.compile(rf"((?:switch (?:back |over )?to|return to|go back to|focus on|select) (?:the )?)({LABEL}?)( tab[.!?]?)$", re.I)
MORE = re.compile(r"^(?:elaborate|expand|explain further|go deeper|tell me more|more detail|give me more detail)\b", re.I)
LESS = re.compile(r"^(?:shorter|be brief|make (?:it|that) shorter|summari[sz]e (?:it|that)|keep it short)\b", re.I)


def safe_label(label):
    return bool(re.fullmatch(LABEL, label, re.I) and not UNSAFE.search(label) and not re.search(r"\d{4}", label))


def correction(text):
    if MORE.search(text):
        return 1
    if LESS.search(text):
        return -1
    return 0


def scope(state, text):
    bundle = state.get("frontmost_bundle")
    if not isinstance(bundle, str) or not re.fullmatch(r"[\w.-]{3,130}", bundle):
        return None
    if re.search(r"chrome|safari|firefox|brave|edge|opera|arc\b",bundle,re.I):
        if len(set(re.findall(r"\b(?:photoshop|canva)\b",text.lower()))) != 1:
            return None
    return tool_learning.learning_scope("desktop:" + bundle, text)


def update(directory, op, value=None):
    """All changes use a transaction. Return only validated, displayable preferences."""
    path = tool_learning.database(directory)
    if not path.exists() and op in {"load", "clear", "review"}:
        return (0, {}, 0)
    try:
        if not path.exists():
            path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
            path.touch(mode=0o600, exist_ok=True)
        if path.is_symlink():
            return None
        with closing(sqlite3.connect(path,timeout=.25)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS adaptation (name TEXT PRIMARY KEY, value TEXT)")
            if op=="clear":
                db.execute("DELETE FROM adaptation")
                db.execute("DROP TABLE IF EXISTS wordings")
                if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='routes'").fetchone():
                    db.execute("DELETE FROM routes")
            if op=="vote" and value in (-1,1):
                db.execute("""INSERT INTO adaptation VALUES ('#style',?)
                    ON CONFLICT(name) DO UPDATE SET value=max(-3,min(3,CAST(value AS INTEGER)+?))""",(value,value))
            if op=="reset-style":
                db.execute("DELETE FROM adaptation WHERE name='#style'")
            if op=="teach":
                source, target = value
                if not safe_label(source) or (target and not safe_label(target)):
                    return None
                db.execute("DELETE FROM adaptation WHERE name=?", (source,))
                if target:
                    db.execute("INSERT INTO adaptation VALUES (?,?)",(source,target))
                    db.execute("DELETE FROM adaptation WHERE name!='#style' AND rowid NOT IN "
                               "(SELECT rowid FROM adaptation WHERE name!='#style' ORDER BY rowid DESC LIMIT 32)")
            data = dict(db.execute("SELECT name,value FROM adaptation LIMIT 33"))
            score = int(data.pop("#style",0))
            routes = 0
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='routes'").fetchone():
                routes = db.execute("SELECT count(*) FROM routes").fetchone()[0]
            return score,{k:v for k,v in data.items() if safe_label(k) and safe_label(v)},routes
    except (OSError, sqlite3.Error,ValueError,TypeError):
        return None


WORDINGS = 200  # the newest are kept


def wordings(directory, op, wording="", command="", need=1):
    """How this person asks for everyday commands (spoken.py): {wording: command}.

    "add" counts one more time that `wording` meant `command`; it is used from
    the `need`th time on. Another command for the same wording starts over.
    "drop" forgets one. Only pairs in use are returned; None: not available."""
    path = tool_learning.database(directory)
    if not path.exists() and op != "add":
        return {}
    try:
        if not path.exists():
            path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
            path.touch(mode=0o600, exist_ok=True)
        if path.is_symlink():
            return None
        with closing(sqlite3.connect(path,timeout=.25)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS wordings (wording TEXT PRIMARY KEY, command TEXT, times INTEGER, need INTEGER)")
            if op == "add":
                old = db.execute("SELECT command,times,need FROM wordings WHERE wording=?",(wording,)).fetchone()
                times = old[1] + 1 if old and old[0] == command else 1
                need = min(need,old[2]) if old and old[0] == command else need
                db.execute("DELETE FROM wordings WHERE wording=?",(wording,))
                db.execute("INSERT INTO wordings VALUES (?,?,?,?)",(wording,command,times,need))
                db.execute("DELETE FROM wordings WHERE rowid NOT IN (SELECT rowid FROM wordings ORDER BY rowid DESC LIMIT ?)",(WORDINGS,))
            elif op == "drop":
                db.execute("DELETE FROM wordings WHERE wording=?",(wording,))
            return dict(db.execute("SELECT wording,command FROM wordings WHERE times>=need"))
    except (OSError, sqlite3.Error, ValueError, TypeError):
        return None


def corrected_tab(text):
    """Only an explicit correction can nominate a replacement tab."""
    m = re.fullmatch(rf"(?:no[, ]+)?i meant (?:the )?({LABEL}?) tab[.!?]*",text.strip(),re.I)
    if m and safe_label(m[1]):
        return m[1].lower()


def rewrite(text, aliases):
    m = SWITCH.fullmatch(text)
    if m and safe_label(m[2]) and (label:=aliases.get(m[2].lower())) and safe_label(label):
        return m[1]+label+m[3]
    return text


def style(score, text):
    if correction(text):
        return ""
    if re.search(r"\b(?:brief\w*|short\w*|concise|quick\w*|long\w*|detail\w*|elaborate|summari[sz]e|expand|steps|list|words?|sentences?|paragraphs?|bullet\w*|lines?|only|exactly|in depth|more|less|thorough\w*)\b|\d",text,re.I):
        return ""
    return "detailed" if score>=2 else "brief" if score<=-2 else ""


def command(text):
    q = text.lower().strip(" .!?")
    # Accept explicit speech corrections without learning arbitrary commands.
    lesson = re.fullmatch(rf"when i say ({LABEL}?),? i mean ({LABEL})(?: tab)", q)
    if lesson and all(safe_label(v) for v in lesson.groups()):
        return ("teach", lesson.groups())
    if q in ("show learned preferences","what have you learned about me","review learning"):
        return ("review",None)
    if q in ("forget my answer style","reset answer length"):
        return ("reset-style",None)
    m = TEACH.fullmatch(q)
    if m and (m[1]=="remember") == bool(m[3]) and safe_label(m[2]) and (not m[3] or safe_label(m[3])):
        return ("teach",(m[2],m[3]))


def summary(profile):
    score, aliases, count = profile
    preference = style(score,"") or "default"
    pairs = ", ".join(f"{src} → {target}" for src,target in aliases.items())
    return f"Answer style: {preference}. Learned controls: {count}. Tab names: {pairs or 'none'}."
