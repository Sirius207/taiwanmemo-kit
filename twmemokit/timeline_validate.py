"""Turn raw LLM event dicts into valid Events: every post exactly once, sane lanes/dates."""
from __future__ import annotations
import re

from twmemokit.timeline_model import FALLBACK_LANE, LANES, Event
from twmemokit.timeline_select import PostInput
from twmemokit.timeline_views import View, city_view

TITLE_MAX = 20
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _tree_lane(pids: list[str], by_id: dict[str, PostInput], view: View) -> str:
    """Most common lane among the posts (ties: first post's); the view's fallback when none."""
    hints = [by_id[p].hint for p in pids if by_id[p].hint in view.lanes]
    return max(dict.fromkeys(hints), key=hints.count) if hints else view.fallback_lane


def _event(raw: dict, pids: list[str], by_id: dict[str, PostInput], view: View) -> Event:
    post_dates = [by_id[p].posted_at for p in pids if by_id[p].posted_at]
    date, source = str(raw.get("date") or ""), str(raw.get("date_source") or "event")
    if not _DATE.match(date) or (post_dates and date > max(post_dates)):
        date, source = (min(post_dates) if post_dates else ""), "post"
    first = by_id[pids[0]]
    if view.tree_lanes:                       # lanes come from the 政治 tree, not the model
        lane = _tree_lane(pids, by_id, view)
    else:
        lane = raw.get("lane") if raw.get("lane") in LANES else (first.hint or FALLBACK_LANE)
    title = str(raw.get("title") or "") or first.title
    return Event(id="", lane=lane, date=date, date_source=source if source in ("event", "post")
                 else "post", title=title[:TITLE_MAX],
                 summary=str(raw.get("summary") or ""), location=str(raw.get("location") or ""),
                 post_ids=pids,
                 # a roundup is one post that compiles many events; grouped reports never are
                 is_roundup=bool(raw.get("is_roundup")) and len(pids) == 1,
                 uncertain=bool(raw.get("uncertain")),
                 uncertain_reason=str(raw.get("uncertain_reason") or ""))


def repair(raw_events: list, posts: list[PostInput], view: View | None = None) -> list[Event]:
    """Valid events in input order; posts the LLM dropped become single-post events."""
    view = view or city_view("")
    by_id = {p.post_id: p for p in posts}
    seen: set[str] = set()
    out: list[Event] = []
    for raw in raw_events:
        if not isinstance(raw, dict):
            continue
        ids = raw.get("post_ids")
        ids = [p for p in ids if isinstance(p, str)] if isinstance(ids, list) else []
        pids = [p for p in dict.fromkeys(ids) if p in by_id and p not in seen]
        if not pids:
            continue
        seen.update(pids)
        out.append(_event(raw, pids, by_id, view))
    for p in posts:
        if p.post_id not in seen:
            out.append(_event({"title": p.title, "summary": p.summary}, [p.post_id], by_id,
                              view))
    return out


def _absorb(head: Event, other: Event) -> None:
    head.post_ids += [p for p in other.post_ids if p not in head.post_ids]
    if other.date and (not head.date or other.date < head.date):
        head.date, head.date_source = other.date, other.date_source
    head.uncertain = head.uncertain or other.uncertain
    head.is_roundup = False                      # several reports of one event: never a roundup
    if other.lane != head.lane:
        head.uncertain = True
        note = f"合併時欄位不同: {head.lane}/{other.lane}"
        head.uncertain_reason = "; ".join(r for r in (head.uncertain_reason, note) if r)


def merge_groups(events: list[Event], groups: list[list[str]]) -> list[Event]:
    """Merge connected groups of event ids into their first-listed root (unknown ids ignored)."""
    by_id = {e.id: e for e in events}
    parent: dict[str, str] = {}

    def root(i: str) -> str:
        while parent.get(i, i) != i:
            i = parent[i]
        return i

    for group in groups:
        members = [i for i in group if isinstance(i, str) and i in by_id]
        for other in members[1:]:
            a, b = root(members[0]), root(other)
            if a != b:
                parent[b] = a
    out = []
    for e in events:
        r = root(e.id)
        if r == e.id:
            out.append(e)
        else:
            _absorb(by_id[r], e)
    return out


def id_number(event_id: str) -> int:
    """NNNN of '<city>-NNNN', 0 for anything else."""
    tail = event_id.rsplit("-", 1)[-1]
    return int(tail) if tail.isdigit() else 0


def assign_ids(city: str, events: list[Event], existing_ids: list[str] | None = None) -> None:
    """Number events <city>-NNNN in date order; continue after existing ids when given."""
    start = max((id_number(i) for i in existing_ids or []), default=0)
    for n, e in enumerate(sorted(events, key=lambda e: (e.date, e.title)), start + 1):
        e.id = f"{city}-{n:04d}"
