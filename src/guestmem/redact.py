"""Personal data out before anything reaches the model (and before anything is stored).

One function, `redact`, used at two choke points: `llm.py` runs it on every message just before the gateway call,
and `memory.py` runs it on everything it writes. So a card or phone number a guest types is never sent to the model
and never kept.

    card numbers  -> [CARD]    13-19 digits, spaces or dashes allowed, Luhn-checked (so a booking total isn't one)
    phone numbers -> [PHONE]   North American (with or without +1, 7-digit 555 numbers too) and E.164
    emails        -> [EMAIL]

The approach follows Stage 16's `kplatform/pii.py` (643d525: typed placeholders, Luhn check, the phone shapes); this
is a smaller re-implementation for chat text, not a copy, because Stage 16 is still being built in another session.
Names are not redacted here: the model needs the guest's own words, and other guests' names never reach it because
no guest tool returns another guest's data (docs/DECISIONS.md D9). Deterministic, no model, no network.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass

PLACEHOLDER = {"card": "[CARD]", "phone": "[PHONE]", "email": "[EMAIL]"}

EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
CARD = re.compile(r"(?<![\d-])(?:\d[ -]?){12,18}\d(?![\d-])")
PHONE = re.compile(
    # +1 (555) 014-3399 / 555-014-3399 / 555.014.3399 / +1 555 014 3399
    r"(?<![\w-])(?:\+1[ .-]?)?(?:\(\d{3}\) ?|\d{3}[ .-])\d{3}[ .-]\d{4}(?![\w-])"
    # 555-0142 (a 7-digit local number; the synthetic guests use 555-01xx)
    r"|(?<![\w-])555[ .-]\d{4}(?![\w-])"
    # E.164 outside North America: +44 20 7946 0958
    r"|(?<![\w+])\+(?:[2-9]\d{0,2})[ .-]?\d{2,4}(?:[ .-]?\d{2,4}){2,4}(?!\w)"
)


@dataclass(frozen=True)
class Redacted:
    text: str
    counts: dict[str, int]


def luhn_ok(digits: str) -> bool:
    total = 0
    for i, ch in enumerate(reversed(digits)):
        d = int(ch)
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


def redact_counted(text: str) -> Redacted:
    counts: Counter[str] = Counter()

    def _card(m: re.Match[str]) -> str:
        digits = re.sub(r"\D", "", m.group(0))
        if 13 <= len(digits) <= 19 and luhn_ok(digits):
            counts["card"] += 1
            return PLACEHOLDER["card"]
        return m.group(0)

    def _sub(kind: str):
        def inner(m: re.Match[str]) -> str:
            counts[kind] += 1
            return PLACEHOLDER[kind]

        return inner

    out = EMAIL.sub(_sub("email"), text or "")
    out = CARD.sub(_card, out)
    out = PHONE.sub(_sub("phone"), out)
    return Redacted(out, dict(counts))


def redact(text: str) -> str:
    return redact_counted(text).text
