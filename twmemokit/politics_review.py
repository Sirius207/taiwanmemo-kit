"""Hand-sort the 政治 posts the AI left in 問題分類 (the /review/ page in twmemokit.web).

Submitting writes a line to 政治index/手動分類.md (the same overrides the CLI reads), re-tags
the post's ocr note at once, and rewrites the affected 政治index pages a few seconds after the
last submit. Only pages whose text changed are written: the previous render is kept in memory,
so the vault's pages are never read back (reading iCloud-evicted files is slow). Skipped posts
are remembered in state.db and left out of the queue. Every submit/skip is logged there too, so
「上一則」 can undo them one by one, newest first (also after a reload). After the pages are
written, the timelines the submitted (or undone) categories belong to get an incremental
build in the background, so the post shows up there without running timeline_build by hand.
"""
from __future__ import annotations
import json
import logging
import sqlite3
import threading
from datetime import date, datetime
from pathlib import Path

from twmemokit import keys, paths
from twmemokit.posts import open_store
from twmemokit.timeline_corrections import set_roundup
from twmemokit.timeline_views import all_views, in_view
from twmemokit.politics_index import (CATEGORY, OVERRIDES_FILE, ROOT, Cache, apply_tag_line,
                                load_assignments, load_tree, parse_notes, render_pages,
                                valid_nodes)

log = logging.getLogger("twmemokit.politics")

PROBLEM = "問題分類"
TREE_FILE = str(paths.POLITICS_TREE)
SECTION = "問題分類網頁複查"
SYNC_DELAY = 5.0                      # seconds after the last submit before pages are written


def in_problem(paths: list[str]) -> bool:
    """True when every path is under 問題分類 (posts with any real category are done)."""
    return bool(paths) and all(p == PROBLEM or p.startswith(PROBLEM + "/") for p in paths)


def override_line(post_id: str, paths: list[str], title: str) -> str:
    note = title.replace("|", "/").replace("\n", " ").strip()
    return f"- {post_id}: {', '.join(paths)}" + (f" | {note}" if note else "")


def append_override(path: Path, line: str, today: str) -> None:
    """Append under today's review section (created when missing). Later lines win."""
    text = path.read_text(encoding="utf-8") if path.exists() else "# 手動分類\n"
    header = f"## {today} {SECTION}"
    if header not in text:
        text = text.rstrip("\n") + f"\n\n{header}\n\n"
    elif not text.endswith("\n"):
        text += "\n"
    path.write_text(text + line + "\n", encoding="utf-8")


def remove_last_override(path: Path, post_id: str) -> bool:
    """Drop the last '- <post_id>: …' line (the one a submit appended); earlier lines for the
    post, if any, take effect again. Returns whether a line was removed."""
    if not path.exists():
        return False
    lines = path.read_text(encoding="utf-8").split("\n")
    for i in range(len(lines) - 1, -1, -1):
        if lines[i].startswith(f"- {post_id}: "):
            del lines[i]
            path.write_text("\n".join(lines), encoding="utf-8")
            return True
    return False


class Skips:
    def __init__(self, db: str | Path):
        self.conn = sqlite3.connect(str(db), check_same_thread=False)
        self.conn.execute("CREATE TABLE IF NOT EXISTS politics_review_skips "
                          "(post_id TEXT PRIMARY KEY, skipped_at TEXT NOT NULL)")
        self.conn.commit()

    def all(self) -> set[str]:
        return {r[0] for r in self.conn.execute("SELECT post_id FROM politics_review_skips")}

    def add(self, post_id: str) -> None:
        self.conn.execute("INSERT OR REPLACE INTO politics_review_skips VALUES (?, ?)",
                          (post_id, datetime.now().isoformat(timespec="seconds")))
        self.conn.commit()

    def remove(self, post_id: str) -> None:
        self.conn.execute("DELETE FROM politics_review_skips WHERE post_id=?", (post_id,))
        self.conn.commit()


class History:
    """Submits and skips in order, so they can be undone newest first."""

    def __init__(self, db: str | Path):
        self.conn = sqlite3.connect(str(db), check_same_thread=False)
        self.conn.execute("CREATE TABLE IF NOT EXISTS politics_review_log (id INTEGER PRIMARY "
                          "KEY AUTOINCREMENT, post_id TEXT NOT NULL, kind TEXT NOT NULL, "
                          "paths TEXT NOT NULL, at TEXT NOT NULL)")
        self.conn.commit()

    def push(self, post_id: str, kind: str, paths: list[str]) -> None:
        self.conn.execute("INSERT INTO politics_review_log (post_id, kind, paths, at) "
                          "VALUES (?, ?, ?, ?)", (post_id, kind, json.dumps(paths, ensure_ascii=False),
                                                  datetime.now().isoformat(timespec="seconds")))
        self.conn.commit()

    def pop(self) -> tuple[str, str, list[str]] | None:
        row = self.conn.execute("SELECT id, post_id, kind, paths FROM politics_review_log "
                                "ORDER BY id DESC LIMIT 1").fetchone()
        if row is None:
            return None
        self.conn.execute("DELETE FROM politics_review_log WHERE id=?", (row[0],))
        self.conn.commit()
        return row[1], row[2], json.loads(row[3])

    def __len__(self) -> int:
        return self.conn.execute("SELECT COUNT(*) FROM politics_review_log").fetchone()[0]


def _post(e, paths: list[str], text: dict[str, tuple[str, str]]) -> dict:
    caption, ocr = text.get(e.post_id, ("", ""))
    return {"post_id": e.post_id, "bucket": paths[0].split("/")[-1] if paths else "",
            "author": e.author, "posted_at": e.posted_at, "url": e.url, "title": e.title,
            "summary": e.summary, "caption": caption, "ocr": ocr,
            "shot": f"/vault/attachments/{e.post_id}/screenshot.jpg"}


def update_timelines(cfg, keys: list[str], timeline_dir: Path) -> list[str]:
    """Incremental timeline_build for these view keys (one Anthropic client, Sonnet);
    returns the keys that failed. Imported lazily: only the web app's review page needs it."""
    from dotenv import load_dotenv

    from twmemokit.timeline_build import TIMELINE_MODEL
    from twmemokit.timeline_build import build_city, load_inputs
    from twmemokit.timeline_corrections import write_review_list
    from twmemokit.timeline_model import load_city, save_city
    from twmemokit.timeline_select import view_posts

    load_dotenv()
    events_dir = timeline_dir / "events"
    views = {v.key: v for v in all_views(valid_nodes(load_tree(TREE_FILE)))}
    entries, assignments, text = load_inputs(cfg)
    client, failed = keys.anthropic("時間軸重排", exit=False), []
    for key in keys:
        view = views[key]
        try:
            tl = build_city(key, view_posts(view, entries, assignments, text),
                            load_city(events_dir, key), False, client, TIMELINE_MODEL, view)
        except Exception as e:                      # noqa: BLE001 - reported on the page
            log.error("review: timeline %s not updated (%s: %s)", key, type(e).__name__, e)
            failed.append(key)
            continue
        save_city(events_dir, tl)
        log.info("review: timeline %s -> %d post(s), %d event(s)", key, len(tl.post_ids),
                 len(tl.events))
    write_review_list(timeline_dir, events_dir)
    return failed


class Review:
    def __init__(self, cfg, tree_path: str = TREE_FILE, timeline_dir: Path = paths.TIMELINE,
                 timeline_updater=update_timelines):
        self.cfg = cfg
        self.timeline_updater = timeline_updater
        self.dirty_views: set[str] = set()           # timelines to update after the next sync
        self.build_lock = threading.Lock()
        self.timeline_dir = timeline_dir             # 手動修正.md: 彙整 marks for the timelines
        self.tree = load_tree(tree_path)
        self.nodes = valid_nodes(self.tree)
        # only the deepest categories can be chosen (a parent is never specific enough)
        self.leaves = {n for n in self.nodes if not any(m.startswith(n + "/") for m in self.nodes)}
        self.views = all_views(self.nodes)
        self.index_dir = cfg.vault_root / cfg.threads_subdir / ROOT
        self.ocr_dir = cfg.ocr_dir / CATEGORY
        self.skips = Skips(cfg.state_db)
        self.history = History(cfg.state_db)
        self.lock = threading.Lock()
        self.rendered: dict[str, str] | None = None    # pages as last written (or as found)
        self.timer: threading.Timer | None = None
        self.status = {"state": "idle", "pending": 0, "written": 0, "at": "",
                       "timeline": "idle", "timeline_at": "", "timeline_failed": []}

    # ---------- reading ----------

    def _entries(self):
        return parse_notes((self.cfg.notes_dir / f"{CATEGORY}.md").read_text(encoding="utf-8"))

    def _assignments(self) -> dict[str, list[str]]:
        return load_assignments(self.cfg.state_db, self.index_dir, self.tree)

    def queue(self) -> dict:
        entries, assignments = self._entries(), self._assignments()
        text = {r.post_id: (r.caption, r.ocr_text)
                for r in open_store(self.cfg).all_records()}
        skipped = self.skips.all()
        posts, seen = [], set()
        for e in sorted(entries, key=lambda e: e.posted_at, reverse=True):
            paths = assignments.get(e.post_id, [])
            if e.post_id in seen or not in_problem(paths):
                continue
            seen.add(e.post_id)
            # skipped posts are listed too (flagged), for the 「已跳過」 tab
            posts.append({**_post(e, paths, text), "skipped": e.post_id in skipped})
        counts: dict[str, int] = {}
        for paths in assignments.values():
            for p in set(paths):
                parts = p.split("/")
                for i in range(1, len(parts) + 1):
                    node = "/".join(parts[:i])
                    counts[node] = counts.get(node, 0) + 1
        tree = [{"path": n, "desc": self.tree.get(n, ""), "count": counts.get(n, 0),
                 "leaf": n in self.leaves} for n in self.nodes]
        return {"tree": tree, "posts": posts, "skipped": sum(p["skipped"] for p in posts),
                "can_undo": len(self.history)}

    # ---------- writing ----------

    def submit(self, post_id: str, paths: list[str], roundup: bool = False) -> None:
        """roundup: the post compiles many events -> `- roundup <id>` for the timelines."""
        bad = [p for p in paths if p not in self.leaves]
        if not paths or bad:
            raise ValueError(f"not a leaf category: {bad}" if bad else "no paths")
        entry = next((e for e in self._entries() if e.post_id == post_id), None)
        if entry is None:
            raise ValueError(f"unknown post: {post_id}")
        with self.lock:
            if self.rendered is None:                  # baseline = pages before this change
                self.rendered = self._render(self._assignments())
            append_override(self.index_dir / OVERRIDES_FILE,
                            override_line(post_id, paths, entry.title), date.today().isoformat())
            self._retag(post_id, paths)
            if roundup:
                set_roundup(self.timeline_dir, post_id, True, date.today().isoformat())
            self.history.push(post_id, "submit-roundup" if roundup else "submit", paths)
            self._dirty(paths)
            self._changed()
        log.info("review: %s -> %s%s", post_id, ", ".join(paths), " (彙整)" if roundup else "")

    def skip(self, post_id: str) -> None:
        # skipping again from 「已跳過」 keeps it skipped; undoing that changes nothing
        kind = "reskip" if post_id in self.skips.all() else "skip"
        self.skips.add(post_id)
        self.history.push(post_id, kind, [])
        log.info("review: skipped %s", post_id)

    def undo(self) -> dict | None:
        """Undo the newest submit/skip. Returns {kind, paths, post} (the post as the queue
        shows it, back in 問題分類) or None when there is nothing to undo."""
        with self.lock:
            last = self.history.pop()
            if last is None:
                return None
            post_id, kind, paths = last
            if kind == "skip":
                self.skips.remove(post_id)
            elif kind == "reskip":
                pass
            else:
                if kind == "submit-roundup":
                    set_roundup(self.timeline_dir, post_id, None, date.today().isoformat())
                if self.rendered is None:
                    self.rendered = self._render(self._assignments())
                remove_last_override(self.index_dir / OVERRIDES_FILE, post_id)
                self._dirty(paths)
                self._retag(post_id, self._assignments().get(post_id, []))
                self._changed()
        entry = next((e for e in self._entries() if e.post_id == post_id), None)
        log.info("review: undid %s of %s", kind, post_id)
        roundup = kind == "submit-roundup"
        kind = "submit" if roundup else kind
        if entry is None:
            return {"kind": kind, "paths": paths, "roundup": roundup, "post": None}
        rec = next((r for r in open_store(self.cfg).all_records()
                    if r.post_id == post_id), None)
        text = {post_id: (rec.caption, rec.ocr_text)} if rec else {}
        return {"kind": "skip" if kind == "reskip" else kind, "paths": paths, "roundup": roundup,
                "post": {**_post(entry, self._assignments().get(post_id, []), text),
                         "skipped": post_id in self.skips.all()}}

    def _dirty(self, paths: list[str]) -> None:
        self.dirty_views |= {v.key for v in self.views if any(in_view(v, p) for p in paths)}

    def _changed(self) -> None:
        self.status.update(state="pending", pending=self.status["pending"] + 1)
        self._schedule()

    def _retag(self, post_id: str, paths: list[str]) -> None:
        note = self.ocr_dir / f"{post_id}.md"
        if note.exists():
            old = note.read_text(encoding="utf-8")
            new = apply_tag_line(old, paths)
            if new != old:
                note.write_text(new, encoding="utf-8")
        Cache(self.cfg.state_db).mark_tagged({post_id: paths})

    def _render(self, assignments: dict[str, list[str]]) -> dict[str, str]:
        ocr_ids = {p.stem for p in self.ocr_dir.glob("*.md")}
        prefix = f"{self.cfg.threads_subdir}/" if self.cfg.threads_subdir else ""
        return render_pages(self.tree, self._entries(), assignments, ocr_ids, prefix)

    def _schedule(self) -> None:
        if self.timer is not None:
            self.timer.cancel()
        self.timer = threading.Timer(SYNC_DELAY, self.sync)
        self.timer.daemon = True
        self.timer.start()

    def sync(self) -> int:
        """Write the 政治index pages that changed since the last render; returns how many."""
        with self.lock:
            self.status["state"] = "writing"
            try:
                pages = self._render(self._assignments())
                old = self.rendered or {}
                changed = {rel: text for rel, text in pages.items() if old.get(rel) != text}
                for rel, text in changed.items():
                    target = self.index_dir / rel
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_text(text, encoding="utf-8")
                self.rendered = pages
                self.status.update(state="idle", pending=0, written=len(changed),
                                   at=datetime.now().isoformat(timespec="seconds"))
                log.info("review: %d 政治index page(s) rewritten", len(changed))
                keys, self.dirty_views = sorted(self.dirty_views), set()
                if keys:
                    self.status["timeline"] = "pending"
                    threading.Thread(target=self.update_timelines, args=(keys,),
                                     daemon=True).start()
                return len(changed)
            except Exception as e:                   # noqa: BLE001 - shown on the page
                self.status.update(state="error", error=str(e))
                log.error("review: writing 政治index pages failed (%s)", e)
                return 0

    def update_timelines(self, keys: list[str]) -> None:
        """Runs one update at a time; views dirtied meanwhile wait for the next sync."""
        with self.build_lock:
            self.status.update(timeline="updating", timeline_views=keys)
            try:
                failed = self.timeline_updater(self.cfg, keys, self.timeline_dir)
            except Exception as e:                   # noqa: BLE001 - shown on the page
                log.error("review: timeline update failed (%s)", e)
                failed = keys
            self.status.update(timeline="error" if failed else "idle", timeline_failed=failed,
                               timeline_at=datetime.now().isoformat(timespec="seconds"))
