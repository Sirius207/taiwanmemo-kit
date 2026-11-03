"""List 政治 posts written since a time, and the timeline events they are in (for fact-checking).

    uv run python -m twmemokit.new_posts --since 2026-10-23T06:00      # UTC, as in state.db
    uv run python -m twmemokit.new_posts --since 2026-10-23T06:00 --events
"""
from __future__ import annotations
import argparse
import json
import sqlite3

from twmemokit import paths
from twmemokit.config import load_config
from twmemokit.timeline_build import EVENTS_DIR


def politics_written_since(state_db, since: str) -> list[str]:
    """Post ids (from the URL) of 政治 posts marked written at or after `since`."""
    rows = sqlite3.connect(str(state_db)).execute(
        "SELECT url_normalized FROM posts WHERE category='政治' AND status='written' "
        "AND processed_at >= ? ORDER BY processed_at", (since,)).fetchall()
    return [url.rstrip("/").rsplit("/", 1)[-1] for (url,) in rows]


def events_with(post_ids: list[str], events_dir=EVENTS_DIR) -> list[dict]:
    """Every timeline event holding any of the posts: {timeline, id, title, post_ids}."""
    wanted, out = set(post_ids), []
    for f in sorted(events_dir.glob("*.json")):
        for e in json.loads(f.read_text(encoding="utf-8"))["events"]:
            if wanted & set(e["post_ids"]):
                out.append({"timeline": f.stem, "id": e["id"], "title": e["title"],
                            "post_ids": e["post_ids"]})
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", default=str(paths.CONFIG))
    ap.add_argument("--since", required=True, help="UTC ISO time, e.g. 2026-10-23T06:00")
    ap.add_argument("--events", action="store_true", help="list the timeline events instead")
    args = ap.parse_args()
    pids = politics_written_since(load_config(args.config).state_db, args.since)
    if not args.events:
        print("\n".join(pids) or "(none)")
        return
    for e in events_with(pids):
        print(f"{e['timeline']}\t{e['id']}\t{e['title']}\t{' '.join(e['post_ids'])}")


if __name__ == "__main__":
    main()
