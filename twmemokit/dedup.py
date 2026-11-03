from __future__ import annotations
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from twmemokit.models import Category, DiscoveredLink

_SCHEMA = """
CREATE TABLE IF NOT EXISTS posts (
  url_normalized TEXT PRIMARY KEY,
  url_original   TEXT,
  category       TEXT,
  note_title     TEXT,
  status         TEXT,
  fail_reason    TEXT,
  fail_count     INTEGER DEFAULT 0,
  first_seen_at  TEXT,
  processed_at   TEXT
);
"""

MAX_SCREENSHOT_ATTEMPTS = 3


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Database:
    def __init__(self, path: str | Path):
        self.conn = sqlite3.connect(str(path))
        self.conn.row_factory = sqlite3.Row

    def init_schema(self) -> None:
        self.conn.executescript(_SCHEMA)
        cols = {r["name"] for r in self.conn.execute("PRAGMA table_info(posts)")}
        if "ocr_status" not in cols:
            self.conn.execute("ALTER TABLE posts ADD COLUMN ocr_status TEXT")
        if "screenshot_status" not in cols:
            self.conn.execute("ALTER TABLE posts ADD COLUMN screenshot_status TEXT")
        self.conn.commit()

    def add_link(self, link: DiscoveredLink) -> bool:
        cur = self.conn.execute(
            "INSERT OR IGNORE INTO posts "
            "(url_normalized, url_original, category, note_title, status, fail_count, first_seen_at) "
            "VALUES (?,?,?,?, 'pending', 0, ?)",
            (link.url_normalized, link.url_original, link.category.filename_stem,
             link.note_title, _now()),
        )
        self.conn.commit()
        return cur.rowcount == 1

    def _to_link(self, row: sqlite3.Row) -> DiscoveredLink:
        cat = Category(row["category"], None, row["category"], row["category"])
        return DiscoveredLink(row["url_original"], row["url_normalized"], cat, row["note_title"])

    def get_retryable(self) -> list[DiscoveredLink]:
        rows = self.conn.execute(
            "SELECT * FROM posts WHERE status='pending' "
            "OR (status='failed' AND fail_count < 3) ORDER BY first_seen_at"
        ).fetchall()
        return [self._to_link(r) for r in rows]

    def pending_work(self) -> list[tuple[DiscoveredLink, str]]:
        """Links needing work: pending, scraped-but-not-AI, or retryable failures. With status."""
        rows = self.conn.execute(
            "SELECT * FROM posts WHERE status IN ('pending','scraped') "
            "OR (status='failed' AND fail_count < 3) ORDER BY first_seen_at"
        ).fetchall()
        return [(self._to_link(r), r["status"]) for r in rows]

    def count_fail_reason(self, reason: str) -> int:
        row = self.conn.execute(
            "SELECT COUNT(*) c FROM posts WHERE fail_reason=?", (reason,)
        ).fetchone()
        return row["c"]

    def get_failed_permanent(self) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT * FROM posts WHERE status='failed' AND fail_count >= 3"
        ).fetchall()

    def all_known_urls(self) -> set[str]:
        rows = self.conn.execute("SELECT url_normalized FROM posts").fetchall()
        return {r["url_normalized"] for r in rows}

    def _set(self, url: str, **cols) -> None:
        cols["processed_at"] = _now()
        assigns = ", ".join(f"{k}=?" for k in cols)
        self.conn.execute(f"UPDATE posts SET {assigns} WHERE url_normalized=?",
                          (*cols.values(), url))
        self.conn.commit()

    def update_category(self, url: str, filename_stem: str) -> None:
        """Persist a category change (e.g. re-routed to 問題分類) so raw + note stay consistent."""
        self.conn.execute("UPDATE posts SET category=? WHERE url_normalized=?",
                          (filename_stem, url))
        self.conn.commit()

    def mark_scraped(self, url: str) -> None:
        self._set(url, status="scraped")

    def mark_written(self, url: str) -> None:
        self._set(url, status="written")

    def mark_failed(self, url: str, reason: str) -> None:
        self.conn.execute(
            "UPDATE posts SET status='failed', fail_reason=?, "
            "fail_count=fail_count+1, processed_at=? WHERE url_normalized=?",
            (reason, _now(), url),
        )
        self.conn.commit()

    def mark_deleted(self, url: str) -> None:
        self._set(url, status="failed", fail_reason="deleted", fail_count=3)

    def count_by_status(self) -> dict[str, int]:
        rows = self.conn.execute(
            "SELECT status, COUNT(*) c FROM posts GROUP BY status"
        ).fetchall()
        return {r["status"]: r["c"] for r in rows}

    def written_posts(self) -> list[tuple[str, str]]:
        """(url_normalized, category filename_stem) for every fully-written post."""
        rows = self.conn.execute(
            "SELECT url_normalized, category FROM posts WHERE status='written' "
            "ORDER BY first_seen_at"
        ).fetchall()
        return [(r["url_normalized"], r["category"]) for r in rows]

    def posts_needing_ocr(self, limit: int | None = None) -> list[DiscoveredLink]:
        """Written posts that have not been OCR-enriched yet, oldest first."""
        rows = self.conn.execute(
            "SELECT * FROM posts WHERE status='written' "
            "AND (ocr_status IS NULL OR ocr_status='') ORDER BY first_seen_at"
        ).fetchall()
        links = [self._to_link(r) for r in rows]
        return links[:limit] if limit is not None else links

    def mark_ocr_done(self, url: str) -> None:
        self.conn.execute("UPDATE posts SET ocr_status='done' WHERE url_normalized=?", (url,))
        self.conn.commit()

    def posts_needing_screenshot(self, limit: int | None = None) -> list[DiscoveredLink]:
        """Written posts without a screenshot yet (or with retries left), oldest first.

        screenshot_status: NULL (todo) | 'done' | 'gone' (post deleted) | 'failed:<n>'.
        """
        retryable = [f"failed:{n}" for n in range(1, MAX_SCREENSHOT_ATTEMPTS)]
        marks = ",".join("?" * len(retryable))
        rows = self.conn.execute(
            "SELECT * FROM posts WHERE status='written' AND (screenshot_status IS NULL "
            f"OR screenshot_status IN ({marks})) ORDER BY first_seen_at", retryable
        ).fetchall()
        links = [self._to_link(r) for r in rows]
        return links[:limit] if limit is not None else links

    def mark_screenshot(self, url: str, status: str) -> None:
        self.conn.execute("UPDATE posts SET screenshot_status=? WHERE url_normalized=?",
                          (status, url))
        self.conn.commit()

    def mark_screenshot_failed(self, url: str, permanent: bool = False) -> None:
        """Count one failed attempt; ``permanent`` jumps straight to the give-up count."""
        row = self.conn.execute("SELECT screenshot_status FROM posts WHERE url_normalized=?",
                                (url,)).fetchone()
        current = (row["screenshot_status"] or "") if row else ""
        attempts = 0
        if current.startswith("failed:"):
            try:
                attempts = int(current.split(":")[1])
            except ValueError:
                attempts = 0
        n = MAX_SCREENSHOT_ATTEMPTS if permanent else attempts + 1
        self.mark_screenshot(url, f"failed:{n}")
