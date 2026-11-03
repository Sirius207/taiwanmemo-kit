import json

import pytest

from twmemokit import importers
from twmemokit.classify import parse, place_paths
from twmemokit.posts import JsonlStore


def test_jsonl_import_merges_and_fills_in_link_only_posts(tmp_path):
    store, att = tmp_path / "posts.jsonl", tmp_path / "attachments"
    (tmp_path / "img.png").write_bytes(b"png")
    src = tmp_path / "in.jsonl"
    src.write_text(json.dumps({"url": "https://www.threads.com/@a/post/P1", "author": "a", "text": "內文", "created_at": "2026-10-01",
                               "images": ["img.png"]}, ensure_ascii=False) + "\n", encoding="utf-8")
    assert importers.save(importers.read_jsonl(src), att, store) == (1, 0)
    assert (att / "P1" / "01.png").exists()
    links = tmp_path / "links.txt"
    links.write_text("https://www.threads.com/@b/post/P2\n# a comment\n", encoding="utf-8")
    assert importers.save(importers.read_links(links), att, store) == (1, 0)
    assert JsonlStore(store).get("P2").caption == ""                     # 待補內文
    filled = [importers.normalize({"url": "https://www.threads.com/@b/post/P2", "author": "b", "text": "補上了", "created_at": "2026-10-02"})]
    assert importers.save(filled, att, store) == (0, 1)
    assert importers.save(importers.read_jsonl(src), att, store) == (0, 0)  # already there
    assert JsonlStore(store).get("P2").caption == "補上了"


def test_missing_required_fields_are_named():
    with pytest.raises(ValueError, match="author, created_at"):
        importers.normalize({"url": "https://www.threads.com/@a/post/P1", "text": "x"})


def test_csv_columns_are_mapped(tmp_path):
    f = tmp_path / "saved.csv"
    f.write_text("連結,帳號,內文,日期\nhttps://www.threads.com/@a/post/P9,a,內文,2026-10-03\n", encoding="utf-8")
    [p] = importers.read_csv(f, {"url": "連結", "author": "帳號", "text": "內文", "created_at": "日期"})
    assert p["post_id"] == "P9" and p["text"] == "內文"


def test_classification_keeps_only_taxonomy_places():
    assert place_paths([["台北", "交通與建設"], ["台北", "不存在的子分類"], ["火星", "交通與建設"], ["兩岸", "認知作戰"]]) == \
        ["台灣/地方/台北/交通與建設", "兩岸/網路輿論與假訊息"]                  # old names map through the aliases
    from types import SimpleNamespace as NS
    rows = parse('{"1": {"title": "t", "summary": "s", "places": [["中央", "預算與財政"]]}, "2": {"places": []}}',
                 [NS(post_id="A"), NS(post_id="B")])
    assert rows[0]["paths"] == ["台灣/中央/預算與財政"] and rows[1]["paths"] == []


def test_images_get_ocr_text_only_when_vision_is_there(tmp_path, monkeypatch):
    from twmemokit import ocr
    (tmp_path / "img.png").write_bytes(b"png")
    src = tmp_path / "in.jsonl"
    src.write_text(json.dumps({"url": "https://www.threads.com/@a/post/P1", "author": "a", "text": "x", "created_at": "2026-10-01",
                               "images": ["img.png"]}) + "\n", encoding="utf-8")
    monkeypatch.setattr(ocr, "available", lambda: False)
    importers.save(importers.read_jsonl(src), tmp_path / "att", tmp_path / "posts.jsonl")
    assert JsonlStore(tmp_path / "posts.jsonl").get("P1").ocr_text == ""
    monkeypatch.setattr(ocr, "available", lambda: True)
    monkeypatch.setattr(ocr, "ocr_post_images", lambda d: {"01.png": "圖上的字"})
    importers.save(importers.read_jsonl(src), tmp_path / "att2", tmp_path / "posts2.jsonl")
    assert JsonlStore(tmp_path / "posts2.jsonl").get("P1").ocr_text == "圖上的字"
