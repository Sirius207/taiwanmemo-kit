"""What a book's pages can cite: checked facts (facts.json) or collected posts (posts.jsonl).

Each source is {label, date, url, title, captured, no_text}: `label` is the short text on the citation chip,
`title` the hover text, `url` where the chip links.
"""
from __future__ import annotations
import json
from pathlib import Path

from twmemokit.posts import JsonlStore

TITLE_LEN = 80


def _short(text: str, n: int = TITLE_LEN) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= n else text[:n - 1] + "…"


def _url(evidence) -> str:
    for e in evidence or []:
        u = e if isinstance(e, str) else (e or {}).get("url", "")
        if u:
            return u
    return ""


def from_facts(facts_path: Path, region: str, topics: list[str] | None = None) -> dict[str, dict]:
    """Facts with a [region, topic] pair for `region` (and one of `topics`, if given), keyed by fact key."""
    facts = json.loads(Path(facts_path).read_text(encoding="utf-8"))
    out = {}
    for key, f in facts.items():
        pairs = [tuple(p) for p in f.get("region_topics") or [] if len(p) == 2]
        mine = [t for r, t in pairs if r == region and (not topics or t in topics)]
        if not mine:
            continue
        out[key] = {"label": str(f.get("date") or "事實"), "date": str(f.get("date") or ""),
                    "url": _url(f.get("evidence")), "title": _short(f.get("text", "")),
                    "topics": mine, "status": f.get("status", ""), "captured": "", "no_text": False}
    return out


def from_posts(posts_path: Path, category: str | None = None) -> dict[str, dict]:
    """Posts in the standard format, optionally only one collector category."""
    out = {}
    for p in JsonlStore(posts_path).all_records():
        if category and p.category != category:
            continue
        text = p.caption or p.ocr_text
        out[p.post_id] = {"label": f"@{p.username}" if p.username else p.post_id, "date": p.posted_at[:10],
                          "url": p.url, "title": _short(text), "captured": "", "no_text": not text.strip()}
    return out
