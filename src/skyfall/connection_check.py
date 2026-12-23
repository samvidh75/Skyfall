"""Explicit planner probe. Never send screen, history or user text."""

import asyncio
import re
import httpx
from .providers.gemini import GeminiProvider
from .types import Message


async def gemini(cfg):
    vendor, _, model = cfg.provider.partition(":")
    if vendor != "gemini" or not re.fullmatch(r"[a-zA-Z0-9._-]+", model):
        return "Select a Gemini model first."
    key = cfg.api_key("gemini")
    if not key:
        return "Save your Gemini API key in Bossmouse Settings → Models."
    try:
        base = cfg.base_url("gemini")
        if base != "https://generativelanguage.googleapis.com/v1beta":
            return "Connection check requires the standard Google endpoint."
        client = GeminiProvider(model, key, base)
        async with asyncio.timeout(25):
            messages = [Message("user", "Reply with exactly OK")]
            try:
                async with asyncio.timeout(10):
                    reply = "".join([t async for t in client.stream(messages, max_tokens=256)])
            except (TimeoutError, httpx.TimeoutException):
                reply = await client.complete_draft(messages, max_tokens=256)
        if reply.strip().strip(".").upper() == "OK":
            return f"Gemini verified · {model} replied OK."
        return "Gemini responded without the expected confirmation."
    except (TimeoutError, httpx.TimeoutException):
        return "Gemini timed out. Check your network."
    except Exception as exc:
        # Do not pass provider errors, URLs or credentials to the UI.
        for code, reason in (
            ("429", "quota or rate limit reached"),
            ("403", "access denied"),
            ("401", "authentication failed"),
            ("404", "model unavailable"),
            ("400", "key or request rejected"),
        ):
            if getattr(exc, "status", None) == int(code) or re.search(r"\b" + code + r"\b", str(exc)):
                return "Gemini check failed · " + reason + "."
        return "Gemini check failed. Check the network and selected model."
