"""Pick a city's 政治 posts and prepare them (with a lane hint) for event grouping."""
from __future__ import annotations
from dataclasses import dataclass

from twmemokit.politics_index import PostEntry
from twmemokit.timeline_model import LANES
from twmemokit.timeline_views import View, city_view, in_view, tree_lane

OCR_CHARS = 300
_SUB_TO_LANE = {"行道樹與綠地": "行道樹"}
_TOP_TO_LANE = {"弊案": "弊案", "2026選舉": "選舉"}


@dataclass
class PostInput:
    post_id: str
    posted_at: str
    title: str
    summary: str
    caption: str
    ocr: str
    hint: str                     # lane hint from the 政治 tree, "" when none


def lane_hint(paths: list[str], prefix: str) -> str:
    for p in paths:
        if not p.startswith(prefix + "/"):
            continue
        parts = p[len(prefix) + 1:].split("/")
        if parts[0] in _TOP_TO_LANE:
            return _TOP_TO_LANE[parts[0]]
        if parts[0] == "近年市政" and len(parts) > 1:
            lane = _SUB_TO_LANE.get(parts[1], parts[1])
            if lane in LANES:
                return lane
    return ""


def city_posts(city: str, entries: list[PostEntry], assignments: dict[str, list[str]],
               text: dict[str, tuple[str, str]]) -> list[PostInput]:
    """Posts filed anywhere under 台灣/地方/<city>; text = {post_id: (caption, ocr_text)}."""
    return view_posts(city_view(city), entries, assignments, text)


def view_posts(view: View, entries: list[PostEntry], assignments: dict[str, list[str]],
               text: dict[str, tuple[str, str]]) -> list[PostInput]:
    """Posts filed in a view; the hint is the post's lane (tree-lane views) or a lane hint."""
    out, seen = [], set()
    for e in entries:
        if e.post_id in seen:
            continue
        paths = [p for p in assignments.get(e.post_id, []) if in_view(view, p)]
        if not paths:
            continue
        seen.add(e.post_id)
        caption, ocr = text.get(e.post_id, ("", ""))
        hint = tree_lane(view, paths) if view.tree_lanes else lane_hint(paths, view.prefixes[0])
        out.append(PostInput(e.post_id, e.posted_at, e.title, e.summary, caption,
                             ocr[:OCR_CHARS], hint))
    return out


def batches(posts: list[PostInput], max_size: int = 80) -> list[list[PostInput]]:
    """One batch per lane hint (date-sorted), split when larger than max_size."""
    by_hint: dict[str, list[PostInput]] = {}
    for p in posts:
        by_hint.setdefault(p.hint, []).append(p)
    out = []
    for hint in sorted(by_hint, key=lambda h: (h == "", h)):      # "" (no hint) last
        group = sorted(by_hint[hint], key=lambda p: p.posted_at)
        out += [group[i:i + max_size] for i in range(0, len(group), max_size)]
    return out
