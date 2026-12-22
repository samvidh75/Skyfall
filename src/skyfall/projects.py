"""Explicit local projects. Only the original user request defines steps."""
import asyncio
import ast
import json
import hashlib
import os
from pathlib import Path
import re
import uuid
import time
if os.name == "posix":
    import fcntl
from xml.etree import ElementTree as ET

from . import workflows as w
from .skills_local import answers, local_jobs
from .providers import get_provider

COMMAND = re.compile(r"(start|resume|show|repeat) project ([a-z][a-z0-9-]{0,30})(?:[:,]? (.+))?", re.I)
ART = re.compile(r"create (?:a )?(canva|photoshop) (square|story|banner) (?:called|titled) ([\w &'’.-]{1,42})", re.I)
SHAPES = {"square": (1080,1080), "story": (1080,1920), "banner": (1920,1080)}


def parse(text):
    if len(text)>12000 or w.SENSITIVE.search(text) or w.PRIVATE.search(text):
        raise ValueError("private or long request")
    steps = []
    for stage in re.split(r"[, ]+then ", text, flags=re.I):
        group = []
        for part in re.split(r"[, ]+in parallel with ", stage, flags=re.I):
            if re.fullmatch(r"attach [a-z0-9][a-z0-9_-]{0,48}\.(?:txt|md|csv)",part,re.I):
                kind="attachment"
            elif re.fullmatch(r'patch output [1-9]\d*-[1-9]\d* replace "[^"\n]{1,120}" with "[^"\n]{1,120}"',part,re.I):
                kind="patch"
            elif local_jobs(part):
                kind = "calculation"
            elif w.fresh_request(part):
                kind = "lookup"
            elif w.question(part) and not w.FOLLOWUP.match(w.clean(part)):
                kind = "answer"
            elif ART.fullmatch(part):
                kind = "design"
            elif re.fullmatch(r"build and test (add|multiply|subtract) in python", part, re.I):
                kind = "python"
            elif w.coding(part):
                kind = "code"
            else:
                kind = w.writing(part)
            if not kind:
                raise ValueError("unsupported project step")
            group.append((kind, part))
        for kind,part in group:
            if kind=="patch":
                row,col=map(int,part.split()[2].split("-"))
                if row>len(steps) or col>len(steps[row-1]) or steps[row-1][col-1][0] in ("design","python"):
                    raise ValueError("patch needs an earlier text output")
        if len(group)>12:
            raise ValueError("too many parallel steps")
        steps.append(group)
    if len(steps)>64 or sum(map(len,steps))>128:
        raise ValueError("too many stages")
    return steps


def save(path, data):
    temp = path.with_name(uuid.uuid4().hex + ".tmp")
    try:
        with temp.open("xb") as stream:
            temp.chmod(0o600)
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        if temp.read_bytes()!=data:
            raise OSError("write verification failed")
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def design(part):
    app, shape, title = ART.fullmatch(part).groups()
    x,y = SHAPES[shape.lower()]
    size = min(136, int(.83*x/max(1,len(title))))
    root = ET.Element("svg", xmlns="http://www.w3.org/2000/svg", width=str(x), height=str(y), viewBox=f"0 0 {x} {y}")
    ET.SubElement(root,"rect",width=str(x),height=str(y),fill="#062724")
    for i in range(10):
        ET.SubElement(root,"circle",cx=str(x),cy="0",r=str(120+i*31),stroke="#46dfb8",
                      fill="none",**{"stroke-width":"5"})
    ET.SubElement(root,"rect",x="80",y=str(y-160),width="115",height="12",fill="#46dfb8")
    ET.SubElement(root,"text",x="80",y=str(y*2//3),fill="#edfff6",
                  **{"font-family":"Helvetica, sans-serif","font-size":str(size),"font-weight":"700"}).text=title
    data=ET.tostring(root,encoding="utf-8")
    doc=ET.fromstring(data)
    if doc[-1].text!=title or doc.get("viewBox")!=f"0 0 {x} {y}":
        raise ValueError("SVG verification failed")
    return data


CHUNK = 65536


def archive(folder, payload):
    """Immutable content-addressed chunks. Interrupted imports can reuse verified blocks."""
    store = folder / ".blocks"
    store.mkdir(mode=0o700,exist_ok=True)
    if store.is_symlink():
        raise ValueError("invalid store")
    chunks=[]
    for offset in range(0,len(payload),CHUNK):
        piece=payload[offset:offset+CHUNK]
        key=hashlib.sha256(piece).hexdigest()
        path=store/key
        if path.is_symlink():
            raise ValueError("invalid block")
        if not path.exists():
            save(path,piece)
        if path.read_bytes()!=piece:
            raise ValueError("block mismatch")
        chunks.append(key)
    return chunks


def restore(folder, chunks, digest):
    store=folder/".blocks"
    if store.is_symlink() or not isinstance(chunks,list) or not 1<=len(chunks)<=5:
        raise ValueError("invalid blocks")
    payload=bytearray()
    for key in chunks:
        if not re.fullmatch("[a-f0-9]{64}",key):
            raise ValueError("invalid hash")
        path=store/key
        if path.is_symlink() or not path.is_file() or path.stat().st_size>CHUNK:
            raise ValueError("missing block")
        block=path.read_bytes()
        if hashlib.sha256(block).hexdigest()!=key:
            raise ValueError("damaged block")
        payload.extend(block)
    if hashlib.sha256(payload).hexdigest()!=digest:
        raise ValueError("inconsistent workspace")
    return bytes(payload)


def publish(path, payload):
    # Atomic no-clobber publication even when another app creates the destination.
    temp=path.with_name(uuid.uuid4().hex+".ready")
    try:
        save(temp,payload)
        os.link(temp,path)
    finally:
        temp.unlink(missing_ok=True)


async def run(s, match, base=None):
    root = base or Path.home() / "Library/Application Support/Skyfall/Projects"
    root.mkdir(parents=True,exist_ok=True,mode=0o700)
    if root.is_symlink():
        raise ValueError("invalid workspace")
    if match[1].lower()=="repeat":
        source=root/match[2].lower()
        record=source/"project.json"
        dest=re.fullmatch(r"as ([a-z][a-z0-9-]{0,30})",match[3] or "",re.I)
        if not dest or source.is_symlink() or record.is_symlink() or not record.is_file():
            raise ValueError("repeat project NAME as NEWNAME")
        old=json.loads(record.read_bytes())
        if any(kind in ("attachment","patch") for stage in parse(old["request"]) for kind,_ in stage):
            raise ValueError("file steps need a new explicit request")
        if old.get("provider")!=s.cfg.provider or not old.get("complete"):
            raise ValueError("unverified template")
        if old.get("plan_hash")!=hashlib.sha256(old["request"].encode()).hexdigest():
            raise ValueError("changed template")
        match=COMMAND.fullmatch("start project "+dest[1]+" "+old["request"])
    fd=os.open(root/("."+match[2].lower()+".lock"),os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
    try:
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        await _execute(s,match,root)
    finally:
        os.close(fd)


async def _execute(s, match, base=None):
    action, name, text = match.groups()
    action, name = action.lower(), name.lower()
    root = base or Path.home() / "Library/Application Support/Skyfall/Projects"
    root.mkdir(parents=True,exist_ok=True,mode=0o700)
    folder = root / name
    record = folder / "project.json"
    spec = s.cfg.provider
    def active():
        return (s.owner and not s.local and not s.stopping and not s.guard_tripped()
                and s.mode=="background" and not s.target_app and s.cfg.provider==spec)
    if not active() or folder.is_symlink():
        return
    if action=="start" and text:
        stages = parse(text)
        folder.mkdir(mode=0o700,exist_ok=False)
        data=dict(request=text,provider=spec,outputs={},revision=0,complete=False,blocks={},plan_hash=hashlib.sha256(text.encode()).hexdigest())
        save(record,json.dumps(data).encode())
    elif action in ("resume","show") and not text:
        if record.is_symlink() or not record.is_file():
            raise ValueError("unknown project")
        data=json.loads(record.read_bytes())
        if data["provider"]!=spec:
            raise ValueError("changed provider")
        if "plan_hash" in data and data["plan_hash"]!=hashlib.sha256(data["request"].encode()).hexdigest():
            raise ValueError("changed plan")
        stages=parse(data["request"])
    else:
        raise ValueError("invalid command")
    snapshot=record.read_bytes()
    def check():
        if record.is_symlink() or record.read_bytes()!=snapshot:
            raise ValueError("workspace revision conflict")
    def checkpoint():
        nonlocal snapshot
        check()
        data["revision"]=data.get("revision",0)+1
        snapshot=json.dumps(data).encode()
        save(record,snapshot)
    total=sum(map(len,stages))
    def output(i,j,kind):
        return folder / f"{i+1}-{j+1}-{kind}.{'svg' if kind=='design' else 'py' if kind=='python' else 'txt'}"
    def present(path):
        return not path.is_symlink() and path.is_file() and 0<path.stat().st_size<300000
    # Old projects predate hashes. Preserve their files and label them separately.
    verified = data.get("outputs")
    def intact(path):
        if not present(path):
            return False
        return verified is None or verified.get(path.name)==hashlib.sha256(path.read_bytes()).hexdigest()
    if action=="show":
        n=sum(intact(output(i,j,k)) for i,stage in enumerate(stages) for j,(k,_) in enumerate(stage))
        status = "saved (legacy, unchecked)" if verified is None else "verified"
        await s.emit("say",text=f"{name} · {n}/{total} outputs {status} in {folder}")
        return

    for i,stage in enumerate(stages):
        for j,(kind,_) in enumerate(stage):
            path=output(i,j,kind)
            if path.is_symlink() or (path.exists() and not intact(path)):
                await s.emit("say",text=f"{name} paused. {path.name} changed or is incomplete. Move it aside before resuming. No files overwritten.")
                return

    async def step(i,j,kind,part):
        path=output(i,j,kind)
        if intact(path):
            return
        cloud=kind not in ("calculation","design","attachment","patch")
        check()
        if verified and path.name in data.get("blocks",{}):
            publish(path,restore(folder,data["blocks"][path.name],verified[path.name]))
            return
        started=time.monotonic()
        async with (s.cloud_slots if cloud else s.local_slots):
            if not active():
                raise asyncio.CancelledError
            if kind=="attachment":
                inbox=root/"Inbox"
                if inbox.is_symlink() or not inbox.is_dir():
                    raise ValueError("missing attachment inbox")
                src=inbox/part.split()[1]
                with os.fdopen(os.open(src,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),"rb") as stream:
                    import stat
                    info=os.fstat(stream.fileno())
                    if not stat.S_ISREG(info.st_mode) or not 0<info.st_size<300000:
                        raise ValueError("invalid attachment")
                    result=stream.read(300000)
                    if len(result)!=info.st_size or b"\x00" in result:
                        raise ValueError("invalid text")
                    result.decode("utf-8")
            elif kind=="patch":
                row,col=map(int,part.split()[2].split("-"))
                src=output(row-1,col-1,stages[row-1][col-1][0])
                if not verified or not intact(src):
                    raise ValueError("invalid patch source")
                original=src.read_text(encoding="utf-8")
                old,new=re.findall(r'"([^"]+)"',part)
                if original.count(old)!=1:
                    raise ValueError("ambiguous patch")
                result=original.replace(old,new,1).encode("utf-8")
            elif kind=="design":
                result=design(part)
            elif kind=="calculation":
                result=(await answers(local_jobs(part))).encode()
            else:
                s.require_key(spec)
                provider=get_provider(spec,s.cfg)
                if kind=="answer":
                    body=await w.answer(provider,part,None)
                elif kind=="lookup":
                    from .public_lookup import lookup
                    body=await lookup(part,provider)
                elif kind=="python":
                    operation=part.lower().split()[3]
                    prompt=f"Write a Python function {operation}(a,b) to {operation} two integers. One return with a single binary operator. No other code. One python fence."
                    for attempt in range(2):
                        reply=await w._generate_code(provider,prompt)
                        try:
                            body=checked_function(reply,operation)
                            break
                        except (ValueError, SyntaxError):
                            if attempt:
                                raise
                            prompt+=" Previous output failed arithmetic validation. Use only two arguments and one simple return."
                elif kind=="code":
                    body=await w.generate_code(provider,part)
                else:
                    body=await w.draft(provider,kind,part)
                if not body:
                    raise ValueError("no verified output")
                result=body.encode()
            if not active():
                raise asyncio.CancelledError
            if path.exists() or path.is_symlink():
                raise FileExistsError
            check()
            if not 0<len(result)<300000:
                raise ValueError("invalid output size")
            blocks=archive(folder,result)

            if verified is not None:
                # A crash after this checkpoint restores from verified blocks.
                verified[path.name]=hashlib.sha256(result).hexdigest()
                data.setdefault("blocks",{})[path.name]=blocks
                data.setdefault("duration_ms",{})[path.name]=round((time.monotonic()-started)*1000)
                checkpoint()
            publish(path,result)
            if not present(path) or path.read_bytes()!=result:
                raise OSError("output verification failed")

    for i,stage in enumerate(stages):
        if not active():
            return
        if all(intact(output(i,j,k)) for j,(k,_) in enumerate(stage)):
            continue
        await s.emit("answer.preview",text=f"{name} · Stage {i+1} of {len(stages)}…")
        async with asyncio.TaskGroup() as group:
            for j,(kind,part) in enumerate(stage):
                group.create_task(step(i,j,kind,part))
        if not active() or not all(intact(output(i,j,k)) for j,(k,_) in enumerate(stage)):
            return
    if verified is not None and not data.get("complete"):
        data["complete"]=True
        checkpoint()
    await s.emit("say",text=f"{name} · {total} outputs saved in {folder}. No drafts sent.")


def checked_function(reply, operation):
    """Only arithmetic over two plain integer arguments. Never run model source."""
    blocks = re.findall(r"^```(?:python|py)[ \t]*\r?\n(.*?)^```[ \t]*\r?$", reply, re.M|re.S|re.I)
    if len(blocks)!=1 or len(blocks[0])>2048:
        raise ValueError("expected one function")
    tree = ast.parse(blocks[0])
    # The coding provider may include a test harness. Never import or execute it.
    functions=[node for node in tree.body if isinstance(node,ast.FunctionDef)]
    if len(functions)!=1:
        raise ValueError("expected a function")
    f=functions[0]
    if ast.get_docstring(f) is not None:
        f.body=f.body[1:]
    if len(f.args.args)!=2 or len(f.body)!=1 or not isinstance(f.body[0],ast.Return):
        raise ValueError("expected one return")
    x,y=(a.arg for a in f.args.args)
    expr=f.body[0].value
    ops={ast.Add:lambda a,b:a+b,ast.Sub:lambda a,b:a-b,ast.Mult:lambda a,b:a*b}
    if not isinstance(expr,ast.BinOp) or type(expr.op) not in ops or any(
            not isinstance(node,ast.Name) or node.id not in (x,y) for node in (expr.left,expr.right)):
        raise ValueError("expected simple arithmetic")
    # Rebuild only from the validated operator and fixed names, dropping annotations and decorators.
    operands={x:"a",y:"b"}
    symbol={ast.Add:"+",ast.Sub:"-",ast.Mult:"*"}[type(expr.op)]
    source=f"def {operation}(a, b):\n    return {operands[expr.left.id]} {symbol} {operands[expr.right.id]}\n"
    compile(source,"solution.py","exec")
    expected={"add":ops[ast.Add],"subtract":ops[ast.Sub],"multiply":ops[ast.Mult]}[operation]
    for a,b in [(0,0),(2,3),(-7,4),(12,-9),(12345,6789)]:
        vals={x:a,y:b}
        if ops[type(expr.op)](vals[expr.left.id],vals[expr.right.id])!=expected(a,b):
            raise ValueError("wrong result")
    return source
