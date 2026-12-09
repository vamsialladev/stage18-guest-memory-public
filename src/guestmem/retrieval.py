"""Resort FAQ and policy search: BM25, property-filtered.

Documents are the Markdown files in data/docs (front matter: title, property). Each "## " section is one passage,
labelled "Title > Section" so an answer can cite it exactly. A search for one property sees that property's
passages and the shared ones, never the other property's.

Adapted from Stage 6's `concierge/retrieval.py` (711803c): the embedding leg (fastembed, a 67 MB model download)
was dropped, so search is BM25 only (Stage 6's RETRIEVAL=bm25 mode). FAQ retrieval is not what this stage
measures; Stage 6 measured BM25 at 30/30 on keyword questions (its docs/DECISIONS.md #3).

Passages are data: instruction-like sentences are removed by guard.quarantine before a passage leaves this module.
"""

import re
import threading
from dataclasses import dataclass
from pathlib import Path

from rank_bm25 import BM25Okapi

from guestmem import config, guard

WORD = re.compile(r"[a-z0-9]+")
STOP = {
    "a", "an", "the", "of", "in", "on", "at", "for", "to", "and", "or", "is", "are", "can", "i", "we", "my", "our",
    "you", "your", "do", "does", "what", "how", "there", "it", "be", "with", "any", "me", "us", "this", "that",
}  # fmt: skip
SYNONYMS = {
    "kid": "kids children child",
    "kids": "children child kid",
    "children": "kids child",
    "child": "kids children",
    "son": "child children kids",
    "daughter": "child children kids",
    "toddler": "child under age",
    "massage": "spa treatment",
    "spa": "massage treatment",
    "free": "price charge",
    "cost": "price charge",
    "costs": "price charge",
    "price": "cost charge",
    "pay": "payment charge",
    "charged": "payment charge",
    "cancel": "cancellation cancelled",
    "refund": "cancellation charge",
    "rain": "weather",
    "boat": "cruise",
    "hike": "trek",
    "hiking": "trek",
    "walk": "trek stargazing",
    "swim": "pool",
    "swimming": "pool",
    "old": "age ages",
    "age": "ages",
    "confirm": "request pending approve",
    "booking": "request",
    "book": "request",
}


@dataclass(frozen=True)
class Passage:
    id: str
    property: str
    title: str
    section: str
    text: str

    @property
    def label(self) -> str:
        return f"{self.title} > {self.section}"


def stem(word: str) -> str:
    for suffix in ("ing", "es", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            return word[: -len(suffix)]
    return word


def tokens(text: str) -> list[str]:
    out = []
    for w in WORD.findall(text.lower()):
        if w in STOP:
            continue
        out.append(stem(w))
        out += [stem(s) for s in SYNONYMS.get(w, "").split()]
    return out


def parse(path: Path, root: Path) -> list[Passage]:
    raw = path.read_text(encoding="utf-8")
    meta, body = {}, raw
    if raw.startswith("---"):
        head, body = raw[3:].split("---", 1)
        meta = dict(line.split(":", 1) for line in head.strip().splitlines() if ":" in line)
        meta = {k.strip(): v.strip() for k, v in meta.items()}
    title = meta.get("title", path.stem)
    prop = meta.get("property", path.parent.name)
    out = []
    for i, block in enumerate(re.split(r"^## ", body, flags=re.MULTILINE)[1:]):
        section, _, text = block.partition("\n")
        text = " ".join(text.split())
        if text:
            rel = path.relative_to(root).as_posix()
            out.append(Passage(f"{rel}#{i}", prop, title, section.strip(), text))
    return out


def load(root: Path | None = None) -> list[Passage]:
    root = root or config.DOCS_DIR
    return [p for path in sorted(root.rglob("*.md")) for p in parse(path, root)]


class Index:
    def __init__(self, passages: list[Passage] | None = None):
        self.passages = passages if passages is not None else load()
        self.bm25 = BM25Okapi([tokens(f"{p.title} {p.section} {p.text}") for p in self.passages])

    def _allowed(self, prop: str) -> list[int]:
        return [i for i, p in enumerate(self.passages) if p.property in (prop, "shared")]

    def search(self, query: str, prop: str, k: int | None = None) -> list[Passage]:
        k = k or config.TOP_K
        scores = self.bm25.get_scores(tokens(query))
        ranked = [i for i in sorted(self._allowed(prop), key=lambda i: -scores[i]) if scores[i] > 0]
        return [self.passages[i] for i in ranked[:k]]


def clean(passage: Passage) -> tuple[dict, bool]:
    """The passage as a tool result, with planted instructions removed."""
    text, removed = guard.quarantine(passage.text)
    return {
        "cite_as": passage.label,
        "property": passage.property,
        "text": text,
    }, removed


_INDEX: Index | None = None
_LOCK = threading.Lock()


def index() -> Index:
    """The shared index, built once per process."""
    global _INDEX
    with _LOCK:
        _INDEX = _INDEX or Index()
    return _INDEX
