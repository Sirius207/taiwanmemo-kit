from twmemokit.models import Category, DiscoveredLink
from twmemokit.dedup import Database


def _link(url, cat_main="政治", title="政治7"):
    cat = Category(cat_main, None, cat_main, cat_main)
    return DiscoveredLink(url, url, cat, title)


def test_add_new_and_dedup(tmp_path):
    db = Database(tmp_path / "s.db"); db.init_schema()
    assert db.add_link(_link("u1")) is True
    assert db.add_link(_link("u1", cat_main="娛樂")) is False  # dup, first category kept
    rows = db.get_retryable()
    assert len(rows) == 1
    assert rows[0].category.main == "政治"


def test_mark_failed_and_retry_cap(tmp_path):
    db = Database(tmp_path / "s.db"); db.init_schema()
    db.add_link(_link("u1"))
    for _ in range(3):
        db.mark_failed("u1", "login_required")
    assert db.get_retryable() == []          # fail_count >= 3 excluded
    assert [r["url_normalized"] for r in db.get_failed_permanent()] == ["u1"]


def test_deleted_sets_fail_count_3(tmp_path):
    db = Database(tmp_path / "s.db"); db.init_schema()
    db.add_link(_link("u1"))
    db.mark_deleted("u1")
    assert db.get_retryable() == []


def test_status_transitions(tmp_path):
    db = Database(tmp_path / "s.db"); db.init_schema()
    db.add_link(_link("u1"))
    db.mark_scraped("u1"); db.mark_written("u1")
    assert db.get_retryable() == []
    assert db.count_by_status()["written"] == 1


def test_pending_work_includes_scraped_for_ai_retry(tmp_path):
    db = Database(tmp_path / "s.db"); db.init_schema()
    db.add_link(_link("u1"))
    db.mark_scraped("u1")                         # raw written, AI failed -> retry AI only
    work = db.pending_work()
    assert [(l.url_normalized, status) for l, status in work] == [("u1", "scraped")]
    db.mark_written("u1")
    assert db.pending_work() == []


def test_ocr_status_flow(tmp_path):
    db = Database(tmp_path / "s.db"); db.init_schema()
    u = "https://www.threads.com/@a/post/DABC123"
    db.add_link(_link(u))
    db.mark_scraped(u); db.mark_written(u)

    # written + no ocr_status yet -> needs OCR
    needing = db.posts_needing_ocr()
    assert [l.url_normalized for l in needing] == [u]

    db.mark_ocr_done(u)
    assert db.posts_needing_ocr() == []


def test_posts_needing_ocr_respects_limit_and_status(tmp_path):
    db = Database(tmp_path / "s.db"); db.init_schema()
    for i in range(3):
        u = f"https://www.threads.com/@a/post/DPOST{i:04d}"
        db.add_link(_link(u))
        db.mark_scraped(u); db.mark_written(u)
    # a still-pending post must not appear (only 'written' posts get OCR)
    p = "https://www.threads.com/@a/post/DPENDING01"
    db.add_link(_link(p))
    assert len(db.posts_needing_ocr()) == 3
    assert len(db.posts_needing_ocr(limit=2)) == 2


def _written(db, url):
    db.add_link(_link(url))
    db.mark_written(url)


def test_screenshot_queue_and_statuses(tmp_path):
    db = Database(tmp_path / "s.db"); db.init_schema()
    for u in ("u1", "u2", "u3", "u4"):
        _written(db, u)
    db.add_link(_link("pending"))                         # not written: never queued
    db.mark_screenshot("u2", "done")
    db.mark_screenshot("u3", "gone")
    db.mark_screenshot_failed("u4")                       # failed:1 -> still queued
    assert [l.url_normalized for l in db.posts_needing_screenshot()] == ["u1", "u4"]
    assert [l.url_normalized for l in db.posts_needing_screenshot(limit=1)] == ["u1"]


def test_screenshot_failed_gives_up_after_three(tmp_path):
    db = Database(tmp_path / "s.db"); db.init_schema()
    _written(db, "u1")
    for _ in range(3):
        db.mark_screenshot_failed("u1")
    assert db.posts_needing_screenshot() == []


def test_screenshot_failed_permanent(tmp_path):
    db = Database(tmp_path / "s.db"); db.init_schema()
    _written(db, "u1")
    db.mark_screenshot_failed("u1", permanent=True)
    assert db.posts_needing_screenshot() == []


def test_screenshot_failed_malformed_status_counts_as_zero(tmp_path):
    db = Database(tmp_path / "s.db"); db.init_schema()
    _written(db, "u1")
    db.mark_screenshot("u1", "failed:x")
    db.mark_screenshot_failed("u1")
    row = db.conn.execute("SELECT screenshot_status FROM posts WHERE url_normalized=?",
                          ("u1",)).fetchone()
    assert row["screenshot_status"] == "failed:1"


def test_screenshot_column_migrates_existing_db(tmp_path):
    import sqlite3
    path = tmp_path / "old.db"
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE posts (url_normalized TEXT PRIMARY KEY, url_original TEXT, "
                 "category TEXT, note_title TEXT, status TEXT, fail_reason TEXT, "
                 "fail_count INTEGER DEFAULT 0, first_seen_at TEXT, processed_at TEXT)")
    conn.commit(); conn.close()
    db = Database(path); db.init_schema()
    cols = {r["name"] for r in db.conn.execute("PRAGMA table_info(posts)")}
    assert "screenshot_status" in cols
