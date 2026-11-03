"""Build/update event timelines (timeline/events/<key>.json) with Sonnet.

    uv run python -m twmemokit.timeline_build                  # every view, incremental
    uv run python -m twmemokit.timeline_build --city 台北 --rebuild
    uv run python -m twmemokit.timeline_build --view 立法院-法案 --view 司法
"""
from __future__ import annotations
import argparse
import copy
import logging
import sys
from datetime import datetime

from dotenv import load_dotenv

from twmemokit import ext, keys, paths
from twmemokit.config import load_config
from twmemokit.logs import setup_logging as _setup_logging
from twmemokit.posts import open_store
from twmemokit.politics_index import ROOT, PostEntry, load_assignments, load_tree, parse_notes, valid_nodes
from twmemokit.timeline_group import group_posts
from twmemokit import llm_tasks
from twmemokit.llm_tasks import Pending
from twmemokit.timeline_llm import FATAL_ERRORS, assign_new
from twmemokit.timeline_model import CityTimeline, Event, load_city, save_city
from twmemokit.timeline_select import PostInput, view_posts
from twmemokit.timeline_validate import _tree_lane, id_number
from twmemokit.timeline_views import CITY_VIEWS, View, all_views, city_view, load_views

log = logging.getLogger("twmemokit.timeline")
TIMELINE_DIR = paths.TIMELINE
EVENTS_DIR = TIMELINE_DIR / "events"
TIMELINE_MODEL = "claude-sonnet-5"            # grouping and merging events (API mode)
ASSIGN_CHUNK = 100


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _last_id(events: list[Event], floor: int = 0) -> int:
    return max([floor] + [id_number(e.id) for e in events])


def build_city(city: str, posts: list[PostInput], existing: CityTimeline | None,
               rebuild: bool, client, model: str, view: View | None = None) -> CityTimeline:
    """city: the timeline's file key (a city, or a view key such as 立法院-法案).

    Fatal API errors (auth, permission, not found, bad request/credits) propagate."""
    view = view or city_view(city)
    if existing is not None and not rebuild:
        return _incremental(city, posts, existing, client, model, view)
    events, failed = group_posts(city, posts, client, model, view=view)
    if posts and len(failed) == len(posts):
        raise RuntimeError(f"{city}: every batch failed; not saving an all-single timeline")
    events.sort(key=lambda e: e.id)
    return CityTimeline(city, _now(), [p.post_id for p in posts if p.post_id not in failed],
                        events, _last_id(events))


def _assign_existing(city: str, new: list[PostInput], events: list[Event], client,
                     model: str, subject: str) -> set[str]:
    """Phase 1: append new posts to the existing events the LLM names; returns placed ids."""
    by_event = {e.id: e for e in events}
    by_post = {p.post_id: p for p in new}
    placed: set[str] = set()
    waiting: list[str] = []
    for i in range(0, len(new), ASSIGN_CHUNK):
        chunk = new[i:i + ASSIGN_CHUNK]
        try:
            decisions = assign_new(subject, chunk, events, client, model)
        except Pending as p:                    # Claude Code mode: collect, raise after the loop
            waiting += p.ids
            continue
        except FATAL_ERRORS:
            raise
        except Exception as e:                     # noqa: BLE001 - posts go to phase 2
            log.warning("%s: assigning %d new post(s) failed (%s)", city, len(chunk), e)
            continue
        for d in decisions:
            if not isinstance(d, dict):
                continue
            pid, eid = d.get("post_id"), d.get("event_id")
            if not isinstance(pid, str) or pid not in by_post or pid in placed:
                continue
            target = by_event.get(eid) if isinstance(eid, str) else None
            if target is None:
                continue
            target.post_ids.append(pid)
            posted = by_post[pid].posted_at
            if target.date_source == "post" and posted and (not target.date
                                                           or posted < target.date):
                target.date = posted
            placed.add(pid)
    if waiting:
        raise Pending(waiting)
    return placed


def _relane(events: list[Event], by_post: dict[str, PostInput], view: View) -> None:
    """Tree-column timelines: an event's column follows its posts' current subcategories, so
    a re-sorted post (手動分類, reclassify) moves its event too. City lanes are the model's."""
    if view.tree_lanes:
        for e in events:
            e.lane = _tree_lane([p for p in e.post_ids if p in by_post], by_post, view)


def _incremental(city: str, posts: list[PostInput], old: CityTimeline, client,
                 model: str, view: View) -> CityTimeline:
    """Add posts not yet recorded, keeping existing ids; never mutates `old`.

    Posts that left the city, and posts whose earlier grouping failed (not recorded in
    post_ids), are first removed from the stored events; emptied events are dropped."""
    current = {p.post_id for p in posts}
    known = [p for p in old.post_ids if p in current]
    known_set = set(known)
    events = copy.deepcopy(old.events)
    for e in events:
        e.post_ids = [p for p in e.post_ids if p in known_set]
    events = [e for e in events if e.post_ids]
    by_post = {p.post_id: p for p in posts}
    _relane(events, by_post, view)
    new = [p for p in posts if p.post_id not in known_set]
    if not new and events == old.events and known == old.post_ids:
        return old
    last = _last_id(old.events, old.last_id)
    placed = (_assign_existing(city, new, events, client, model, view.title)
              if new and events else set())
    _relane(events, by_post, view)            # placed posts can shift an event's majority
    rest = [p for p in new if p.post_id not in placed]
    created, failed = (group_posts(city, rest, client, model, view=view,
                                   existing_ids=[f"{view.id_prefix}-{last:04d}"])
                       if rest else ([], set()))
    all_events = sorted(events + created, key=lambda e: e.id)
    recorded = known + [p.post_id for p in new if p.post_id not in failed]
    return CityTimeline(city, _now(), recorded, all_events, _last_id(all_events, last))


def load_inputs(cfg) -> tuple[list, dict, dict]:
    """(entries, {post_id: [category paths]}, {post_id: (caption, image text)}) for the timelines: a site's own
    (extension hook `inputs`, e.g. 台灣備忘錄's Obsidian vault), else posts.jsonl with classify.py's results."""
    provider = ext.first("inputs")
    return provider(cfg) if provider else posts_inputs(cfg)


def posts_inputs(cfg) -> tuple[list, dict, dict]:
    from twmemokit import classify
    classes = classify.load()
    entries, assignments, text = [], {}, {}
    for p in open_store(cfg).all_records():
        c = classes.get(p.post_id)
        if not c or not c.get("paths"):
            continue
        entries.append(PostEntry(p.post_id, c.get("title") or p.caption[:40], p.username, p.posted_at, p.url,
                                 c.get("summary", "")))
        assignments[p.post_id] = list(c["paths"])
        text[p.post_id] = (p.caption, p.ocr_text)
    return entries, assignments, text


def main() -> None:
    views = load_views()
    by_key = {v.key: v for v in views}
    ap = argparse.ArgumentParser(description="Build event timelines.")
    ap.add_argument("--config", default=str(paths.CONFIG))
    ap.add_argument("--city", action="append", choices=[k for k in by_key if k in CITY_VIEWS] or None,
                    help="limit to these cities (repeatable)")
    ap.add_argument("--view", action="append", choices=[v.key for v in views if not v.is_city],
                    help="limit to these 中央 views (repeatable); default: every city and view")
    ap.add_argument("--rebuild", action="store_true", help="regroup from scratch (ids reset)")
    ap.add_argument("--llm", choices=["api", llm_tasks.CLAUDE_CODE],
                    help="claude-code: write tasks to llm_tasks/ for the Claude Code session "
                         "instead of calling the API (default: $LLM_BACKEND or api)")
    args = ap.parse_args()
    if args.llm:
        llm_tasks.use(args.llm)
    load_dotenv()
    cfg = load_config(args.config)
    _setup_logging(cfg.logs_dir)                  # logs/YYYY-MM-DD.log + console
    client = None if llm_tasks.enabled() else keys.anthropic("時間軸分群")   # Claude Code mode needs no key
    entries, assignments, text = load_inputs(cfg)
    from twmemokit.timeline_corrections import CORRECTIONS_FILE, parse_corrections, write_review_list
    corrections = TIMELINE_DIR / CORRECTIONS_FILE
    if args.rebuild and corrections.exists() and parse_corrections(
            corrections.read_text(encoding="utf-8")):
        log.warning("--rebuild renumbers events; corrections in %s may now point at "
                    "different events", corrections)
    failed: list[str] = []
    waiting: list[str] = []
    picked = (args.city or []) + (args.view or [])
    for view in [by_key[k] for k in picked] if picked else views:
        key = view.key
        posts = view_posts(view, entries, assignments, text)
        existing = load_city(EVENTS_DIR, key)
        if not posts and existing is None:          # nothing filed here yet: no empty file
            continue
        log.info("%s: %d post(s)", key, len(posts))
        try:
            tl = build_city(key, posts, existing, args.rebuild, client, TIMELINE_MODEL, view)
        except Pending as p:                       # Claude Code mode: answer, then run again
            log.info("%s: waiting for %d Claude Code task(s); not saved yet", key, len(p.ids))
            waiting += p.ids
            continue
        except Exception as e:                     # noqa: BLE001 - report, keep other views
            log.error("%s: build failed, not saved (%s: %s)", key, type(e).__name__, e)
            failed.append(key)
            continue
        save_city(EVENTS_DIR, tl)
        log.info("%s: %d post(s) -> %d event(s)", key, len(tl.post_ids), len(tl.events))
    write_review_list(TIMELINE_DIR, EVENTS_DIR)
    if waiting:
        log.info("%d Claude Code task(s) waiting in %s/ — answer them, then run this again",
                 len(set(waiting)), llm_tasks.TASKS_DIR)
    if failed:
        log.error("failed timelines: %s", ", ".join(failed))
        sys.exit(1)

if __name__ == "__main__":
    main()
