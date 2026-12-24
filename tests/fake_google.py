"""A stand-in for Google's API on one loopback port.

It speaks the two wire formats Bossmouse uses: streamGenerateContent as server
sent events, and the Live API's BidiGenerateContent WebSocket. Tests set
`plan(prompt, images)` and `see(question, frames)`; everything between them
and the socket is the shipped code.
"""

from __future__ import annotations

import asyncio
import base64
import inspect
import json
from contextlib import asynccontextmanager

from websockets.asyncio.server import serve


class FakeGoogle:
    def __init__(self):
        self.plan = lambda prompt, images: 'done "ok"'
        self.look = None  # answers the second look at a finished task; None: `plan` does
        self.looks: list[str] = []
        self.see = lambda question, frames: "LOOK"
        self.prompts: list[tuple[str, int]] = []  # (text, number of pictures)
        self.setups: list[dict] = []
        self.frames: list[bytes] = []
        self.live_messages: list[dict] = []
        self.questions: list[str] = []
        self.sockets: list = []
        self.base_url = ""
        self.late = None  # an Event-like hook a test uses to hold replies back

    async def _http(self, reader, writer):
        """A POST is answered here; anything else is the WebSocket."""
        try:
            head = await reader.readuntil(b"\r\n\r\n")
            if not head.startswith(b"POST "):
                await self._pipe(head, reader, writer)
                return
            fields = dict(line.lower().split(b": ", 1) for line in head.split(b"\r\n")[1:] if b": " in line)
            body = json.loads(await reader.readexactly(int(fields[b"content-length"])))
            parts = [p for c in body["contents"] for p in c["parts"]]
            text = "\n".join(p["text"] for p in [*body.get("systemInstruction", {}).get("parts", []), *parts] if "text" in p)
            images = [p for p in parts if "inlineData" in p or "inline_data" in p]
            looking = self.look is not None and text.startswith("You check whether a computer task is finished.")
            (self.looks.append(text) if looking else self.prompts.append((text, len(images))))
            if self.late is not None:
                await self.late()
            reply = self.look(text) if looking else self.plan(text, images)
            if inspect.isawaitable(reply):  # somebody else is thinking
                reply = await reply
            if isinstance(reply, tuple):
                status, error = reply
                data, kind = json.dumps({"error": error}).encode(), b"application/json"
            else:
                status, kind = 200, b"text/event-stream"
                event = {"candidates": [{"content": {"parts": [{"text": reply}]}, "finishReason": "STOP"}]}
                data = b"data: " + json.dumps(event).encode() + b"\r\n\r\n"
            writer.write(b"HTTP/1.1 %d X\r\ncontent-type: %s\r\ncontent-length: %d\r\nconnection: close\r\n\r\n" % (status, kind, len(data)) + data)
            await writer.drain()
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        finally:
            writer.close()

    async def _pipe(self, head, reader, writer):
        up_reader, up_writer = await asyncio.open_connection("127.0.0.1", self._ws_port)
        up_writer.write(head)

        async def copy(source, sink):
            try:
                while data := await source.read(65536):
                    sink.write(data)
                    await sink.drain()
            except ConnectionError:
                pass
            finally:
                sink.close()

        await asyncio.gather(copy(reader, up_writer), copy(up_reader, writer))

    async def _live(self, ws):
        self.sockets.append(ws)
        seen = []
        async for raw in ws:
            msg = json.loads(raw)
            self.live_messages.append(msg)
            if "setup" in msg:
                self.setups.append(msg["setup"])
                await ws.send(json.dumps({"setupComplete": {}}))
                continue
            real = msg.get("realtimeInput", {})
            if "video" in real:
                seen.append(base64.b64decode(real["video"]["data"]))
                self.frames.append(seen[-1])
            question = real.get("text") or "".join(
                p.get("text", "") for t in msg.get("clientContent", {}).get("turns", []) for p in t["parts"])
            if question:
                self.questions.append(question)
                answer = self.see(question, seen)
                for word in answer.split(" "):
                    await ws.send(json.dumps({"serverContent": {"outputTranscription": {"text": word + " "}}}))
                await ws.send(json.dumps({"serverContent": {"turnComplete": True}}))


@asynccontextmanager
async def fake_google():
    google = FakeGoogle()
    async with serve(google._live, "127.0.0.1", 0, max_size=None) as live:
        google._ws_port = live.sockets[0].getsockname()[1]
        server = await asyncio.start_server(google._http, "127.0.0.1", 0)
        google.base_url = f"http://127.0.0.1:{server.sockets[0].getsockname()[1]}/v1beta"
        try:
            yield google
        finally:
            server.close()
