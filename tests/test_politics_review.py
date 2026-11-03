from types import SimpleNamespace

import pytest

from twmemokit.politics_index import Cache
from twmemokit.politics_review import (Review, Skips, append_override, in_problem, override_line)
from tests.test_politics_index import NOTES

TREE = "台灣:\n台灣/地方/台北: 台北\n問題分類/非政治: 非政治\n問題分類/內容不足: 內容不足\n"


def test_in_problem_only_when_every_path_is_under_problem():
    assert in_problem(["問題分類/非政治"]) and in_problem(["問題分類/非政治", "問題分類/內容不足"])
    assert not in_problem(["問題分類/非政治", "台灣/地方/台北"]) and not in_problem([])


def test_override_line_and_section_appended_once(tmp_path):
    assert override_line("A1", ["台灣", "中國"], "標|題") == "- A1: 台灣, 中國 | 標/題"
    f = tmp_path / "手動分類.md"
    f.write_text("# 手動分類\n\n- X: 台灣", encoding="utf-8")
    append_override(f, "- A: 台灣", "2026-10-22")
    append_override(f, "- B: 中國", "2026-10-22")
    text = f.read_text(encoding="utf-8")
    assert text.count("## 2026-10-22 問題分類網頁複查") == 1
    assert text.endswith("問題分類網頁複查\n\n- A: 台灣\n- B: 中國\n") and "- X: 台灣\n" in text


@pytest.fixture
def review(tmp_path):
    vault = tmp_path / "vault"
    notes, ocr, index = vault / "notes", vault / "ocr" / "政治", vault / "政治index"
    for d in (notes, ocr, index):
        d.mkdir(parents=True)
    (notes / "政治.md").write_text(NOTES, encoding="utf-8")
    (ocr / "DAAA11111.md").write_text("圖片字\n\n政治index: #政治index/問題分類/非政治\n",
                                     encoding="utf-8")
    tree = tmp_path / "tree.yaml"
    tree.write_text(TREE, encoding="utf-8")
    cfg = SimpleNamespace(vault_root=vault, threads_subdir="", notes_dir=notes,
                          ocr_dir=vault / "ocr", state_db=tmp_path / "state.db",
                          index_db=tmp_path / "index.db")
    Cache(cfg.state_db).put_many({"DAAA11111": ["問題分類/非政治"],
                                  "DBBB22222": ["台灣/地方/台北"]})
    updates = []
    r = Review(cfg, str(tree), timeline_dir=tmp_path / "timeline",
               timeline_updater=lambda cfg, keys, d: updates.append(keys) or [])
    r.updates = updates
    return r


def test_submit_writes_override_retags_and_sync_writes_only_changed_pages(review):
    review.submit("DAAA11111", ["台灣/地方/台北"])
    index = review.index_dir
    assert "- DAAA11111: 台灣/地方/台北 | 預算遭凍結" in (index / "手動分類.md").read_text("utf-8")
    note = (review.ocr_dir / "DAAA11111.md").read_text("utf-8")
    assert "政治index: #政治index/台灣/地方/台北" in note and "問題分類" not in note
    review.timer.cancel()
    written = review.sync()
    page = (index / "台灣" / "地方" / "台北.md").read_text("utf-8")
    assert "預算遭凍結" in page and "## 貼文 (2)" in page
    assert "預算遭凍結" not in (index / "問題分類" / "非政治.md").read_text("utf-8")
    assert 0 < written < len(review.rendered)          # unchanged pages are not rewritten
    assert review.status["state"] == "idle" and review.sync() == 0


def test_submit_rejects_unknown_paths_and_posts(review):
    with pytest.raises(ValueError):
        review.submit("DAAA11111", ["台灣/不存在"])
    with pytest.raises(ValueError):
        review.submit("NOPE", ["台灣"])
    with pytest.raises(ValueError):
        review.submit("DAAA11111", [])
    with pytest.raises(ValueError, match="leaf"):
        review.submit("DAAA11111", ["台灣/地方"])          # a parent category


def test_skips_persist(tmp_path):
    Skips(tmp_path / "s.db").add("A")
    assert Skips(tmp_path / "s.db").all() == {"A"}


def test_remove_last_override_keeps_earlier_lines(tmp_path):
    from twmemokit.politics_review import remove_last_override
    f = tmp_path / "m.md"
    f.write_text("- A: 問題分類/非政治 | old\n- B: 台灣\n- A: 台灣 | new\n", encoding="utf-8")
    assert remove_last_override(f, "A") and not remove_last_override(f, "Z")
    assert f.read_text(encoding="utf-8") == "- A: 問題分類/非政治 | old\n- B: 台灣\n"


def test_undo_reverts_newest_first(review, monkeypatch):
    import twmemokit.politics_review as pr
    monkeypatch.setattr(pr, "open_store", lambda cfg: SimpleNamespace(all_records=lambda: []))
    review.skip("DBBB22222")
    review.submit("DAAA11111", ["台灣/地方/台北"])
    review.timer.cancel()
    got = review.undo()                                    # the submit
    review.timer.cancel()
    assert got["kind"] == "submit" and got["paths"] == ["台灣/地方/台北"]
    assert got["post"]["post_id"] == "DAAA11111" and got["post"]["bucket"] == "非政治"
    assert "DAAA11111" not in (review.index_dir / "手動分類.md").read_text("utf-8")
    note = (review.ocr_dir / "DAAA11111.md").read_text("utf-8")
    assert "#政治index/問題分類/非政治" in note and "台北" not in note
    assert review.undo()["kind"] == "skip" and review.skips.all() == set()
    assert review.undo() is None and len(review.history) == 0


def test_roundup_submit_writes_timeline_correction_and_undo_removes_it(review, monkeypatch):
    import twmemokit.politics_review as pr
    from twmemokit.timeline_corrections import load_corrections
    monkeypatch.setattr(pr, "open_store", lambda cfg: SimpleNamespace(all_records=lambda: []))
    review.submit("DAAA11111", ["台灣/地方/台北"], roundup=True)
    review.timer.cancel()
    assert load_corrections(review.timeline_dir) == [("roundup", ["DAAA11111"])]
    got = review.undo()
    review.timer.cancel()
    assert got["kind"] == "submit" and got["roundup"] is True
    assert load_corrections(review.timeline_dir) == []


def test_sync_updates_the_timelines_of_submitted_categories(review):
    review.submit("DAAA11111", ["台灣/地方/台北"])
    review.timer.cancel()
    assert review.dirty_views == {"台北"}
    review.sync()
    for t in __import__("threading").enumerate():
        if t is not __import__("threading").current_thread() and t.daemon:
            t.join(timeout=2)
    assert review.updates == [["台北"]] and review.dirty_views == set()
    assert review.status["timeline"] == "idle" and review.status["timeline_at"]


def test_skipped_posts_are_listed_and_reskip_undo_keeps_them_skipped(review, monkeypatch):
    import twmemokit.politics_review as pr
    monkeypatch.setattr(pr, "open_store", lambda cfg: SimpleNamespace(all_records=lambda: []))
    review.skip("DAAA11111")
    q = review.queue()
    assert [(p["post_id"], p["skipped"]) for p in q["posts"]] == [("DAAA11111", True)]
    assert q["skipped"] == 1
    review.skip("DAAA11111")                                # again, from 已跳過
    got = review.undo()
    assert got["kind"] == "skip" and got["post"]["skipped"] is True
    assert review.skips.all() == {"DAAA11111"}               # still skipped
    got = review.undo()                                      # the first skip
    assert got["post"]["skipped"] is False and review.skips.all() == set()
