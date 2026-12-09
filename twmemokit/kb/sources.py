"""What a book's pages can cite, and the leads they cannot.

Sources (sources.json), by the book's cite mode:
  facts  checked facts (facts.json) for a region
  posts  collected posts: one collector category (posts.jsonl) or every post on a region's timeline
Each is {label, date, url, title, captured, no_text}: `label` is the text on the citation chip, `title` the
hover text, `url` where the chip links.

Leads (leads.json, cite mode `facts` only): timeline events not yet fact-checked, shown on 待查線索 so the
user sees what is happening, never citable; a post gets into a page only after it is checked and becomes a fact.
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


def _fact_text(f: dict) -> str:
    """The fact and its points, for the model that writes pages (not shown on the page)."""
    lines = [str(f.get("text", ""))]
    for p in f.get("points") or []:
        if isinstance(p, dict):
            who = " ".join(x for x in (p.get("date", ""), p.get("role", "")) if x)
            lines.append(f"- {who}：{p.get('text', '')}" if who else f"- {p.get('text', '')}")
        else:
            lines.append(f"- {p}")
    return "\n".join(x for x in lines if x.strip())


def from_facts(facts_path: Path, region: str | list[str], topics: list[str] | None = None) -> dict[str, dict]:
    """Facts with a [region, topic] pair for `region` — one region, or several for a book of small cities — (and
    one of `topics`, if given), keyed by fact key. `where` ("台南／食安") tells the model where each fact belongs."""
    regions = [region] if isinstance(region, str) else list(region)
    from twmemokit.facts_export import unpack_reports
    facts = unpack_reports(json.loads(Path(facts_path).read_text(encoding="utf-8")))
    out = {}
    for key, f in facts.items():
        pairs = [tuple(p) for p in f.get("region_topics") or [] if len(p) == 2]
        mine = [(r, t) for r, t in pairs if r in regions and (not topics or t in topics)]
        if not mine:
            continue
        out[key] = {"label": str(f.get("date") or "事實"), "date": str(f.get("date") or ""),
                    "url": _url(f.get("evidence")), "title": _short(f.get("text", "")),
                    "text": _fact_text(f), "topics": list(dict.fromkeys(t for _, t in mine)),
                    "where": "、".join(dict.fromkeys(f"{r}／{t}" for r, t in mine)),
                    "status": f.get("status", ""), "captured": "", "no_text": False}
    return out


def from_posts(posts_path: Path, category: str | None = None) -> dict[str, dict]:
    """Posts in the standard format, optionally only one collector category."""
    out = {}
    for p in JsonlStore(posts_path).all_records():
        if category and p.category != category:
            continue
        text = p.caption or p.ocr_text
        out[p.post_id] = {"label": f"@{p.username}" if p.username else p.post_id, "date": p.posted_at[:10],
                          "url": p.url, "title": _short(text), "text": text, "captured": "",
                          "no_text": not text.strip()}
    return out


def _timeline_events(cfg, view: str) -> list[dict]:
    from twmemokit.timeline_serve import timeline_payload
    tl = timeline_payload(cfg, lambda pid: None)["timelines"].get(view)
    if tl is None:
        raise SystemExit(f"no timeline {view!r}")
    return tl["events"]


def _post_source(p: dict, event: dict) -> dict:
    author = p.get("author") or ""
    return {"label": f"@{author}" if author else p["post_id"], "date": str(p.get("posted_at") or "")[:10],
            "url": p.get("url", ""), "title": _short(p.get("title") or p.get("text") or event.get("title", "")),
            "text": str(p.get("text") or ""), "captured": "", "no_text": not str(p.get("text") or "").strip()}


def from_timeline_posts(cfg, view: str) -> dict[str, dict]:
    """Every post on a region's timeline (cite mode `posts` for a region): the posts' own claims, unchecked."""
    out = {}
    for e in _timeline_events(cfg, view):
        for p in e.get("posts") or []:
            out.setdefault(p["post_id"], _post_source(p, e))
    return out


def events_to_leads(events: list[dict], checked: set[str]) -> dict[str, dict]:
    """Events with at least one post no saved report covers, keyed by event id."""
    out = {}
    for e in events:
        posts = e.get("posts") or []
        if posts and all(p["post_id"] in checked for p in posts):
            continue
        out[e["id"]] = {"title": e.get("title", ""), "date": e.get("date", ""), "lane": e.get("lane", ""),
                        "summary": e.get("summary", ""),
                        "posts": [{"label": _post_source(p, e)["label"], "url": p.get("url", "")} for p in posts]}
    return out


def pending_leads(cfg, view: str | list[str]) -> dict[str, dict]:
    """待查線索 for cite mode `facts`: timeline events of the view(s) not yet fact-checked. Never citable.
    With several views (a book of small cities), a region without a timeline is skipped."""
    from twmemokit import factcheck as fc
    checked = set(fc.summaries())
    if isinstance(view, str):
        return events_to_leads(_timeline_events(cfg, view), checked)
    out = {}
    for v in view:
        try:
            out.update(events_to_leads(_timeline_events(cfg, v), checked))
        except SystemExit:
            continue
    return out
