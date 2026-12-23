"""A misheard name, mended: "Edvidia" is NVIDIA.

Asked only after a lookup under the heard name found nothing, so a real but
little-known name is never replaced. A close match in the list needs no model.
"""

from __future__ import annotations

import json
import re
from difflib import SequenceMatcher

from .types import Message

NAMES = (
    "NVIDIA", "Apple", "Microsoft", "Google", "Alphabet", "Amazon", "Meta", "Tesla", "Netflix", "OpenAI", "Anthropic", "Intel", "AMD",
    "Qualcomm", "Broadcom", "Oracle", "Salesforce", "Adobe", "Palantir", "Snowflake", "Shopify", "Spotify", "Uber", "Airbnb", "Coinbase",
    "PayPal", "Visa", "Mastercard", "JPMorgan", "Goldman Sachs", "Berkshire Hathaway", "Walmart", "Costco", "Starbucks", "McDonald's",
    "Coca-Cola", "PepsiCo", "Nike", "Adidas", "Disney", "Boeing", "Airbus", "Toyota", "Volkswagen", "Samsung", "Sony", "TSMC", "ASML",
    "Alibaba", "Tencent", "Xiaomi", "Huawei", "ByteDance", "Pfizer", "Moderna", "AstraZeneca", "Novo Nordisk", "Eli Lilly",
    "Reliance", "Tata Motors", "Tata Steel", "Tata Consultancy Services", "Infosys", "Wipro", "HDFC Bank", "ICICI Bank",
    "State Bank of India", "Adani", "Bajaj Finance", "Mahindra", "Maruti Suzuki", "Bharti Airtel", "Zomato", "Swiggy", "Paytm", "Flipkart",
    "Nykaa", "Zerodha", "Bitcoin", "Ethereum", "Photoshop", "Instagram", "WhatsApp", "YouTube", "LinkedIn", "Canva", "Figma", "Notion",
)
CLOSE = 0.74


def _sound(name: str) -> str:
    """Letters that recognizers mix up, written one way."""
    s = re.sub(r"[^a-z]", "", name.casefold())
    for a, b in (("ph", "f"), ("ck", "k"), ("qu", "k"), ("c", "k"), ("z", "s"), ("y", "i"), ("ee", "i"), ("oo", "u")):
        s = s.replace(a, b)
    return re.sub(r"(.)\1+", r"\1", s)


def near(name: str) -> str | None:
    """The one well-known name this sounds like, or None."""
    heard = _sound(name)
    if len(heard) < 4:
        return None
    ranked = sorted(((SequenceMatcher(None, heard, _sound(n)).ratio(), n) for n in NAMES), reverse=True)
    best, second = ranked[0], ranked[1]
    if best[0] < CLOSE or best[0] - second[0] < 0.08 or best[1].casefold() == name.casefold():
        return None
    return best[1]


async def ask(provider, name: str, request: str) -> str | None:
    """The model's reading of the name, or None. It sees only the request."""
    from .workflows import text_stream

    prompt = (
        "A speech recognizer may have misheard a name in the user's request, and nothing was found under it. Reply with only the correct "
        "well-known name (a company, product, person or place) that sounds like it and fits the request, or NONE. Never explain.")
    messages = [Message("system", prompt), Message("user", json.dumps({"heard": name, "request": request}, ensure_ascii=False))]
    raw = "".join([x async for x in text_stream(provider, messages, max_tokens=40, buffered=True) if x]).strip().strip('."\'')
    if not re.fullmatch(r"[\w][\w .&'’-]{1,48}", raw) or raw.upper() == "NONE" or raw.casefold() == name.casefold():
        return None
    # It must sound like what was heard: never another subject.
    return raw if SequenceMatcher(None, _sound(name), _sound(raw)).ratio() >= 0.5 else None
