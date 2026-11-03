"""Assemble what the timeline page reads: corrected events + per-post data + source tiers."""
from __future__ import annotations
import json
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable

from twmemokit import paths
from twmemokit.politics_index import PostEntry
from twmemokit.timeline_corrections import apply_corrections
from twmemokit.timeline_model import LANES, CityTimeline
from twmemokit.timeline_sources import Tiers, tier_of
from twmemokit.timeline_views import View, all_views, display_path

TEXT_CHARS = 400
LANE_ORDER_CITY = "台北"          # lanes are ordered by this city's event counts, for every city


@dataclass
class PostMeta:
    post_id: str
    url: str
    author: str
    posted_at: str
    title: str
    text: str                     # caption + OCR excerpt, shown when there is no screenshot


def post_meta(entries: list[PostEntry], text: dict[str, tuple[str, str]]) -> dict[str, PostMeta]:
    out: dict[str, PostMeta] = {}
    for e in entries:
        if e.post_id in out:
            continue
        caption, ocr = text.get(e.post_id, ("", ""))
        body = " ".join(t for t in (caption, ocr) if t)[:TEXT_CHARS]
        out[e.post_id] = PostMeta(e.post_id, e.url, e.author, e.posted_at, e.title, body)
    return out


def build_payload(timelines: list[tuple[View, CityTimeline]], meta: dict[str, PostMeta],
                  tiers: Tiers, corrections: list[tuple[str, list[str]]],
                  shot_url: Callable[[str], str | None], tree: list[str],
                  departments: dict[str, dict[str, list[str]]] | None = None, dept_order: list[str] = ()) -> dict:
    """Timelines are keyed by view id (the sidebar path). City lanes share one order (by
    Taipei's event counts); a 中央 view orders its own lanes by post count. departments:
    {city: {post_id: [tag]}} in dept_order (a site's extra lanes, e.g. 局處); an event's are its posts' union."""
    out = {"generated_at": datetime.now().isoformat(timespec="seconds"), "lanes": list(LANES),
           "dept_lanes": [], "tree": tree, "cities": [], "timelines": {}}
    counts: dict[str, int] = {}
    dept_counts: dict[str, int] = {}
    for view, tl in timelines:
        events, _ = apply_corrections(tl.events, corrections, lanes=view.lanes)
        if tl.city == LANE_ORDER_CITY:
            for e in events:
                if not e.is_roundup:
                    counts[e.lane] = counts.get(e.lane, 0) + 1
        city_depts = (departments or {}).get(tl.city, {})
        rows = []
        for e in sorted(events, key=lambda e: (e.date, e.id), reverse=True):
            ev_depts = {d for pid in e.post_ids for d in city_depts.get(pid, [])}
            ev_depts = [d for d in dept_order if d in ev_depts]
            if tl.city == LANE_ORDER_CITY and not e.is_roundup:
                for d in ev_depts:
                    dept_counts[d] = dept_counts.get(d, 0) + 1
            posts = []
            for pid in e.post_ids:
                m = meta.get(pid)
                if m is None:
                    continue
                rank, label = tier_of(m.author, tiers)
                posts.append({**asdict(m), "tier": rank, "tier_label": label,
                              "shot": shot_url(pid), "departments": city_depts.get(pid, [])})
            posts.sort(key=lambda p: p["posted_at"], reverse=True)   # newest first...
            posts.sort(key=lambda p: p["tier"])                       # ...within each tier
            rows.append({**asdict(e), "departments": ev_depts, "posts": posts})
        lanes = None
        if not view.is_city:
            posts_in = {lane: sum(len(e.post_ids) for e in events if e.lane == lane)
                        for lane in view.lanes}
            lanes = sorted(view.lanes, key=lambda lane: -posts_in[lane])   # ties: tree order
        out["cities"].append(view.id)
        out["timelines"][view.id] = {"title": view.title, "is_city": view.is_city,
                                     "lanes": lanes, "built_at": tl.built_at, "events": rows}
    out["lanes"].sort(key=lambda lane: -counts.get(lane, 0))     # stable: ties keep LANES order
    for t in out["timelines"].values():
        t["lanes"] = t["lanes"] or out["lanes"]
    out["dept_lanes"] = sorted((d for d in dept_order if dept_counts.get(d)),
                               key=lambda d: -dept_counts[d])
    return out


def tree_counts(tree: list[str], assignments: dict[str, list[str]]) -> dict[str, int]:
    """Number of distinct posts filed at or under each tree node (for the sidebar)."""
    members: dict[str, set[str]] = {node: set() for node in tree}
    for pid, paths in assignments.items():
        for path in paths:
            parts = display_path(path).split("/")      # 行政院 non-衛福 nodes count under 其他
            for i in range(1, len(parts) + 1):
                node = "/".join(parts[:i])
                if node in members:
                    members[node].add(pid)
    return {node: len(pids) for node, pids in members.items()}


def load_view_paths() -> dict[str, str]:
    """{events file stem: its view's path}, e.g. 台北-行道樹 → 台灣/地方/台北/行道樹 (a site's own views, else regions);
    the facts page shows these as region timelines (facts_data), the region and sub-topic come from the full path."""
    from twmemokit.timeline_views import load_views
    try:
        return {v.key: v.id for v in load_views()}
    except (OSError, ValueError):
        return {}


def _events(events_dir: Path, view_paths: dict[str, str]):
    """({event id: event}, {post id: [event ids]}, {event id: timeline path}) over every events file."""
    by_id, by_post, path_of = {}, {}, {}
    for f in sorted(Path(events_dir).glob("*.json")):
        try:
            events = json.loads(f.read_text(encoding="utf-8")).get("events", [])
        except (json.JSONDecodeError, AttributeError):
            continue
        for e in events:
            by_id.setdefault(e["id"], e)
            path_of.setdefault(e["id"], view_paths.get(f.stem, f.stem))
            for p in e.get("post_ids", []):
                by_post.setdefault(p, []).append(e["id"])
    return by_id, by_post, path_of
