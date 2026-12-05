import json

from twmemokit import paths
from twmemokit.kb import __main__ as cli
from twmemokit.kb import sources as kb_sources
from twmemokit.kb.build import assemble, build, cites, load_book

PAGE = """---
title: {title}
category: {cat}
summary: {summary}
updated: 2026-01-02
---
{body}
"""


def write_book(d, pages, sources, categories=("交通與建設",)):
    (d / "guides").mkdir(parents=True)
    (d / "concepts").mkdir()
    (d / "book.json").write_text(json.dumps({"title": "測試市", "guides": ["home"], "categories": list(categories)}))
    (d / "sources.json").write_text(json.dumps(sources, ensure_ascii=False))
    for slug, (kind, title, cat, body) in pages.items():
        (d / kind / f"{slug}.md").write_text(PAGE.format(title=title, cat=cat, summary=f"{title}摘要", body=body))


SOURCES = {
    "bridge-2026": {"label": "2026-03", "date": "2026-03", "url": "https://example.org/a", "title": "測試市拆除天橋"},
    "bridge-cost": {"label": "2026-04", "date": "2026-04", "url": "https://example.org/b", "title": "天橋拆除經費"},
    "park-2026": {"label": "2026-05", "date": "2026-05", "url": "", "title": "公園改建"},
    "photo-only": {"label": "@someone", "date": "2026-06", "url": "", "title": "", "no_text": True},
}


def test_cites_keeps_order_and_accepts_fact_keys():
    assert cites("甲〔policy:a-1,b.2〕乙〔c_3〕丙〔policy:a-1〕") == ["policy:a-1", "b.2", "c_3"]


def test_build_checks_and_generated_pages(tmp_path):
    write_book(tmp_path, {
        "home": ("guides", "測試市", "首頁", "從 [[bridge]] 開始。"),
        "bridge": ("concepts", "天橋拆除", "交通與建設",
                   "拆除〔bridge-2026〕，經費〔bridge-cost〕。\n\n## 各家說法\n\n> **時效**：經費以 2026-04 為準。\n\n見 [[park]]、[[tunnel]]。"),
        "park": ("concepts", "公園改建", "環境與綠地", "改建〔park-2026,ghost-id〕，也拆天橋〔bridge-2026,bridge-cost〕。"),
    }, SOURCES)
    book, sources, pages, leads = load_book(tmp_path)
    assert leads is None
    allp, rep = assemble(book, sources, pages)

    assert rep.unknown == [("park", "ghost-id")] and not rep.ok
    assert rep.wanted == {"tunnel": ["bridge"]}
    assert rep.stray == ["環境與綠地"]
    assert rep.inbox == []                                 # photo-only has no text: 內容未存, not 待整理
    assert allp["bridge"]["backlinks"] == ["home"] and allp["park"]["backlinks"] == ["bridge"]
    assert allp["bridge"]["related"] == [] and allp["park"]["related"] == []   # share 2 sources, but already linked
    assert allp["bridge"]["meta"] == {"n": 2, "from": "2026-03", "to": "2026-04"}
    assert "[[bridge]]" in allp["_conflicts"]["md"] and "經費以 2026-04 為準" in allp["_timely"]["md"]
    assert "photo-only" not in allp["_inbox"]["md"] and "內容未存" == allp["_notext"]["title"]
    assert "cat:交通與建設" in allp and "[[bridge]]" in allp["cat:交通與建設"]["md"]


def test_uncited_source_goes_to_inbox_and_html_is_written(tmp_path):
    write_book(tmp_path, {"home": ("guides", "測試市", "首頁", "首頁"),
                          "bridge": ("concepts", "天橋拆除", "交通與建設", "拆除〔bridge-2026〕。")},
               {k: v for k, v in SOURCES.items() if k != "photo-only"})
    rep = build(tmp_path)
    assert rep.ok and set(rep.inbox) == {"bridge-cost", "park-2026"}
    html = (tmp_path / "index.html").read_text()
    assert "<title>測試市</title>" in html and "<script>" not in html and "cdn." not in html   # strict CSP, no CDN
    assert '"天橋拆除"' in (tmp_path / "data.js").read_text()
    assert (tmp_path / "kb.js").exists() and (tmp_path / "marked.min.js").exists()


def test_sources_from_facts_filters_region_and_topic(tmp_path):
    facts = {
        "a": {"text": "測試市拆天橋", "date": "2026-03", "status": "已證實", "evidence": ["https://example.org/a"],
              "region_topics": [["測試市", "交通與建設"]]},
        "b": {"text": "別的城市", "date": "2026-04", "evidence": [{"url": "https://example.org/b"}],
              "region_topics": [["別市", "交通與建設"]]},
        "c": {"text": "測試市公園", "date": "", "evidence": [], "region_topics": [["測試市", "環境與綠地"]]},
    }
    f = tmp_path / "facts.json"
    f.write_text(json.dumps(facts, ensure_ascii=False))
    src = kb_sources.from_facts(f, "測試市")
    assert set(src) == {"a", "c"} and src["a"]["url"] == "https://example.org/a" and src["c"]["label"] == "事實"
    assert set(kb_sources.from_facts(f, "測試市", ["環境與綠地"])) == {"c"}


def test_sources_from_posts(tmp_path):
    p = tmp_path / "posts.jsonl"
    p.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in [
        {"url": "https://www.threads.com/@demo_user/post/AAA111", "author": "demo_user", "text": "看房要帶彈珠",
         "created_at": "2026-03-01T10:00:00", "category": "房屋"},
        {"url": "https://www.threads.com/@demo_user/post/BBB222", "author": "demo_user", "text": "",
         "created_at": "2026-03-02", "category": "房屋"},
        {"url": "https://www.threads.com/@other/post/CCC333", "author": "other", "text": "育兒", "category": "幼教"},
    ]))
    src = kb_sources.from_posts(p, "房屋")
    assert set(src) == {"AAA111", "BBB222"}
    assert src["AAA111"]["label"] == "@demo_user" and src["AAA111"]["date"] == "2026-03-01"
    assert src["BBB222"]["no_text"] is True


def test_cli_init_sources_build(tmp_path, monkeypatch):
    facts = {"a": {"text": "測試市拆天橋", "date": "2026-03", "evidence": ["https://example.org/a"],
                   "region_topics": [["台北", "交通與建設"]]}}
    (tmp_path / "facts.json").write_text(json.dumps(facts, ensure_ascii=False))
    monkeypatch.setattr(paths, "KB", tmp_path / "kb")
    monkeypatch.setattr(paths, "FACTS", tmp_path / "facts.json")
    monkeypatch.setattr(cli, "load_config", lambda: None)
    monkeypatch.setattr(kb_sources, "pending_leads", lambda cfg, view: LEADS)

    assert cli.main(["init", "測試", "--region", "台北"]) == 0
    book = json.loads((tmp_path / "kb/測試/book.json").read_text())
    assert book["cite"] == "facts" and book["source"] == {"kind": "facts", "region": "台北"}
    assert book["leads"] == {"kind": "pending_events", "view": "台灣/地方/台北"} and "交通與建設" in book["categories"]
    assert json.loads((tmp_path / "kb/測試/leads.json").read_text()) == LEADS
    assert cli.main(["init", "測試", "--region", "台北"]) == 1           # does not overwrite

    facts["b"] = {"text": "新的事實", "date": "2026-05", "region_topics": [["台北", "交通與建設"]]}
    (tmp_path / "facts.json").write_text(json.dumps(facts, ensure_ascii=False))
    assert cli.main(["sources", "測試"]) == 0
    assert set(json.loads((tmp_path / "kb/測試/sources.json").read_text())) == {"a", "b"}

    assert cli.main(["build", "測試"]) == 0
    assert (tmp_path / "kb/測試/index.html").exists()


LEADS = {"台北-0001": {"title": "測試市路樹倒塌", "date": "2026-10-23", "lane": "環境與綠地", "summary": "颱風後路樹倒",
                       "posts": [{"label": "@demo_user", "url": "https://www.threads.com/@demo_user/post/AAA111"}]}}


def test_leads_are_listed_but_never_citable(tmp_path):
    write_book(tmp_path, {"home": ("guides", "測試市", "首頁", "首頁"),
                          "trees": ("concepts", "路樹", "交通與建設", "倒塌〔台北-0001〕，拆除〔bridge-2026〕。")},
               {"bridge-2026": SOURCES["bridge-2026"]})
    (tmp_path / "leads.json").write_text(json.dumps(LEADS, ensure_ascii=False))
    rep = build(tmp_path)
    assert rep.cited_leads == [("trees", "台北-0001")] and rep.unknown == [] and not rep.ok
    book, sources, pages, leads = load_book(tmp_path)
    allp, _ = assemble(book, sources, pages, leads)
    md = allp["_leads"]["md"]
    assert "## 環境與綠地" in md and "測試市路樹倒塌" in md and "@demo_user" in md and "不能引用" in md


def test_events_to_leads_skips_fully_checked_events():
    events = [{"id": "e1", "title": "已查", "lane": "食安", "posts": [{"post_id": "p1", "author": "a"}]},
              {"id": "e2", "title": "部分沒查", "lane": "食安",
               "posts": [{"post_id": "p1", "author": "a"}, {"post_id": "p2", "author": "b", "url": "u"}]}]
    leads = kb_sources.events_to_leads(events, checked={"p1"})
    assert list(leads) == ["e2"] and leads["e2"]["posts"][1] == {"label": "@b", "url": "u"}


def test_cite_mode_defaults_and_posts_for_a_region(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(paths, "KB", tmp_path / "kb")
    monkeypatch.setattr(paths, "POSTS", tmp_path / "posts.jsonl")
    monkeypatch.setattr(cli, "load_config", lambda: None)
    monkeypatch.setattr(kb_sources, "from_timeline_posts",
                        lambda cfg, view: {"AAA111": {"label": "@demo_user", "date": "2026-03-01", "url": "u",
                                                      "title": "貼文", "captured": "", "no_text": False}})
    (tmp_path / "posts.jsonl").write_text("")
    assert cli.main(["init", "房屋", "--category", "房屋"]) == 0
    assert json.loads((tmp_path / "kb/房屋/book.json").read_text())["cite"] == "posts"
    assert not (tmp_path / "kb/房屋/leads.json").exists() and "預設" in capsys.readouterr().out

    assert cli.main(["init", "寬鬆台北", "--region", "台北", "--cite", "posts"]) == 0
    book = json.loads((tmp_path / "kb/寬鬆台北/book.json").read_text())
    assert book["cite"] == "posts" and book["source"] == {"kind": "timeline_posts", "view": "台灣/地方/台北"}
    assert "leads" not in book and "AAA111" in json.loads((tmp_path / "kb/寬鬆台北/sources.json").read_text())

    try:
        cli.main(["init", "x", "--category", "房屋", "--cite", "facts"])
        raise AssertionError("facts without a region should stop")
    except SystemExit as e:
        assert "--region" in str(e)


def test_one_book_of_several_small_regions(tmp_path, monkeypatch):
    facts = {"a": {"text": "甲市修路", "date": "2026-03", "region_topics": [["甲市", "交通與建設"]]},
             "b": {"text": "乙縣食安", "date": "2026-04", "region_topics": [["乙縣", "食安"], ["中央", "食安"]]},
             "c": {"text": "丙市的事", "date": "2026-05", "region_topics": [["丙市", "教育"]]}}
    (tmp_path / "facts.json").write_text(json.dumps(facts, ensure_ascii=False))
    monkeypatch.setattr(paths, "KB", tmp_path / "kb")
    monkeypatch.setattr(paths, "FACTS", tmp_path / "facts.json")
    monkeypatch.setattr(cli, "load_config", lambda: None)
    seen = {}
    monkeypatch.setattr(kb_sources, "pending_leads", lambda cfg, views: seen.setdefault("views", views) and {})
    assert cli.main(["init", "其他", "--region", "甲市", "--region", "乙縣"]) == 0
    book = json.loads((tmp_path / "kb/其他/book.json").read_text())
    assert book["categories"] == ["甲市", "乙縣"] and book["source"] == {"kind": "facts", "regions": ["甲市", "乙縣"]}
    assert book["leads"]["views"] == ["台灣/地方/甲市", "台灣/地方/乙縣"] == seen["views"]
    src = json.loads((tmp_path / "kb/其他/sources.json").read_text())
    assert set(src) == {"a", "b"} and src["b"]["where"] == "乙縣／食安"      # 中央 is not one of this book's regions
    try:
        cli.main(["init", "x", "--region", "甲市", "--region", "乙縣", "--cite", "posts"])
        raise AssertionError("several regions need cite facts")
    except SystemExit as e:
        assert "--cite facts" in str(e)
