import json

from twmemokit.politics_index import (
    Cache, PostEntry, apply_tag_line, parse_classification, parse_notes, render_pages,
    valid_nodes, write_pages,
)

NOTES = """# 政治

---

### 預算遭凍結 — @alice

藍白凍結警政預算。

為什麼值得回顧:監督。

標籤:#政治/預算 #政治/立法院
原文:[[raw/政治#@alice — 2026-03-25]] | [Threads 連結](https://www.threads.com/@alice/post/DAAA11111)

---

### 捷運 app — @bob

台北捷運 Go app。

標籤:#台北/捷運
原文:[[raw/政治#@bob — 2026-01-02]] | [Threads 連結](https://www.threads.com/@bob/post/DBBB22222)
"""

TREE = {"台灣/中央/立法院/預算審查": "預算", "台灣/地方/台北/近年市政/交通": "交通",
        "問題分類": "無關"}


def test_parse_notes():
    a, b = parse_notes(NOTES)
    assert (a.post_id, a.title, a.author, a.posted_at) == (
        "DAAA11111", "預算遭凍結", "alice", "2026-03-25")
    assert a.summary == "藍白凍結警政預算。"
    assert a.tags == ["#政治/預算", "#政治/立法院"]
    assert b.url == "https://www.threads.com/@bob/post/DBBB22222"


def test_valid_nodes_includes_prefixes():
    nodes = valid_nodes(TREE)
    assert "台灣" in nodes and "台灣/中央/立法院" in nodes and "問題分類" in nodes
    assert nodes.index("台灣") < nodes.index("台灣/中央")


def test_parse_classification_drops_invalid_and_missing():
    entries = parse_notes(NOTES)
    raw = '```json\n{"1": ["台灣/中央/立法院/預算審查", "亂寫/路徑"], "2": ["不存在"]}\n```'
    got = parse_classification(raw, entries, set(valid_nodes(TREE)))
    assert got == {"DAAA11111": ["台灣/中央/立法院/預算審查"]}


def test_cache_roundtrip(tmp_path):
    c = Cache(tmp_path / "s.db")
    c.put_many({"X": ["台灣/選舉"]})
    assert Cache(tmp_path / "s.db").all() == {"X": ["台灣/選舉"]}
    c.clear()
    assert c.all() == {}


def test_render_pages_counts_and_links():
    entries = parse_notes(NOTES)
    pages = render_pages(TREE, entries,
                         {"DAAA11111": ["台灣/中央/立法院/預算審查"]}, ocr_ids={"DAAA11111"})
    root = pages["政治index.md"]
    assert "[[政治index/台灣|台灣]] (1)" in root and "未分類 1 則" in root
    leaf = pages["台灣/中央/立法院/預算審查.md"]
    assert "[[ocr/政治/DAAA11111|預算遭凍結]] — @alice · 2026-03-25" in leaf
    assert "[[政治index/台灣/中央|中央]]" in leaf          # breadcrumb
    mid = pages["台灣/中央/立法院.md"]
    assert "[[政治index/台灣/中央/立法院/預算審查|預算審查]] (1)" in mid
    # post without an ocr note falls back to its raw heading
    pages = render_pages(TREE, entries, {"DBBB22222": ["問題分類"]}, ocr_ids=set())
    assert "[[raw/政治#@bob — 2026-01-02|捷運 app]]" in pages["問題分類.md"]


def test_write_pages_removes_only_stale_generated(tmp_path):
    (tmp_path / "舊.md").write_text("---\ngenerated: politics_index\n---\n", encoding="utf-8")
    (tmp_path / "我的筆記.md").write_text("手寫", encoding="utf-8")
    write_pages(tmp_path, {"新/頁.md": "x"})
    assert not (tmp_path / "舊.md").exists()
    assert (tmp_path / "我的筆記.md").exists()
    assert (tmp_path / "新" / "頁.md").read_text(encoding="utf-8") == "x"


def test_apply_tag_line_append_replace_remove():
    note = "---\na: 1\n---\n\n內容\n"
    once = apply_tag_line(note, ["台灣/選舉", "兩岸"])
    assert once.endswith("\n\n政治index: #政治index/台灣/選舉 #政治index/兩岸\n")
    assert apply_tag_line(once, ["台灣/選舉", "兩岸"]) == once
    twice = apply_tag_line(once, ["中國"])
    assert "#政治index/中國" in twice and "台灣/選舉" not in twice
    assert "政治index:" not in apply_tag_line(twice, [])


def test_cache_drop_under_only_matching_prefixes(tmp_path):
    c = Cache(tmp_path / "s.db")
    c.put_many({"A": ["兩岸"], "B": ["台灣/地方/台中", "台灣/歷史"], "C": ["台灣/地方/台中市"],
                "D": ["台灣/選舉"]})
    assert c.drop_under(["兩岸", "台灣/地方/台中"]) == 2
    assert set(c.all()) == {"C", "D"}


def test_parse_overrides_keeps_valid_paths_and_ignores_prose():
    from twmemokit.politics_index import parse_overrides
    text = ("# 手動分類\n\n說明文字 - 不是條目\n"
            "- DAAA11111: 台灣/中央/立法院/預算審查, 不存在/路徑 | 預算遭凍結\n"
            "- DBBB22222: 問題分類\n"
            "- DCCC33333: 亂寫\n")
    got, bad = parse_overrides(text, set(valid_nodes(TREE)))
    assert got == {"DAAA11111": ["台灣/中央/立法院/預算審查"], "DBBB22222": ["問題分類"]}
    assert bad == ["不存在/路徑", "亂寫"]


def test_cache_remembers_written_tag_lines(tmp_path):
    c = Cache(tmp_path / "s.db")
    assert c.tagged() == {}
    c.mark_tagged({"A": ["兩岸"], "B": []})
    assert Cache(tmp_path / "s.db").tagged() == {"A": ["兩岸"], "B": []}


def test_load_assignments_merges_cache_and_manual(tmp_path):
    from twmemokit.politics_index import load_assignments
    c = Cache(tmp_path / "s.db")
    c.put_many({"A": ["台灣/選舉"], "B": ["兩岸"]})
    (tmp_path / "idx").mkdir()
    (tmp_path / "idx" / "手動分類.md").write_text("- B: 問題分類\n", encoding="utf-8")
    got = load_assignments(tmp_path / "s.db", tmp_path / "idx", {"台灣/選舉": "", "問題分類": "", "兩岸": ""})
    assert got == {"A": ["台灣/選舉"], "B": ["問題分類"]}
