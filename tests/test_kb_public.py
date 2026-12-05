import json
import re

from twmemokit.facts_data import public_key
from twmemokit.kb.public import build_public

PAGE = """---
title: {title}
category: 交通與建設
summary: {summary}
updated: 2026-01-02
---
{body}
"""
SOURCES = {
    "bridge-2026": {"label": "2026-03", "date": "2026-03", "url": "https://example.org/a", "title": "拆天橋"},
    "bridge-cost": {"label": "2026-04", "date": "2026-04", "url": "https://example.org/b", "title": "經費"},
    "hidden-fact": {"label": "2026-05", "date": "2026-05", "url": "https://example.org/c", "title": "隱藏"},
}
INTERNAL = {"bridge-cost": {"points": [{"text": "x", "tags": [{"label": "王小明", "public": False},
                                                              {"label": "議員甲", "public": True}]}]}}


def make(d, pages, book_extra=None, cite="facts"):
    (d / "guides").mkdir(parents=True)
    (d / "concepts").mkdir()
    book = {"title": "測試市", "cite": cite, "guides": ["home"], "categories": ["交通與建設"],
            "source": {"kind": "facts", "region": "測試市"}, **(book_extra or {})}
    (d / "book.json").write_text(json.dumps(book, ensure_ascii=False))
    (d / "sources.json").write_text(json.dumps(SOURCES, ensure_ascii=False))
    (d / "leads.json").write_text(json.dumps({"lead-1": {"title": "線索", "posts": [{"label": "@someone"}]}}))
    (d / "guides" / "home.md").write_text(PAGE.format(title="測試市", summary="首頁", body="看 [[bridge]]、[[secret]]。"))
    for slug, (title, body) in pages.items():
        (d / "concepts" / f"{slug}.md").write_text(PAGE.format(title=title, summary=f"{title}摘要", body=body))
    pub = tmp = d / "public-facts.json"
    tmp.write_text(json.dumps({"facts": [{"key": public_key("f", k), "text": f"{k} 公開文字"}
                                         for k in ("bridge-2026", "bridge-cost")]}, ensure_ascii=False))
    return pub


BRIDGE = ("天橋拆除", "拆除〔bridge-2026〕；居民王小明與議員甲質疑經費〔bridge-cost〕，@someone_private 轉貼 "
                     "https://www.threads.com/@someone_private/post/X1。\n\n見 [[secret]]。\n\n## 相關\n\n- [[secret]]：同一件事\n- [[home]]：首頁\n")


def data_of(files):
    assert "<script>" not in files["index.html"] and 'src="data.js"' in files["index.html"]   # strict CSP: no inline script
    return json.loads(files["data.js"].removeprefix("window.KB_DATA = ").rstrip().rstrip(";"))


def test_public_book_cleans_text_links_facts_and_leaves_out_internal_pages(tmp_path):
    pub = make(tmp_path, {"bridge": BRIDGE, "secret": ("秘密", "隱藏的事〔hidden-fact〕。")},
               {"public_exclude": ["secret"]})
    redact = [(re.compile("議員甲"), "某議員")]
    html, rep = build_public(tmp_path, pub, INTERNAL, redact, accounts=set(), facts_url="../../", scan=lambda p: [],
                             shelf_url="../")
    assert rep.ok and rep.excluded == ["secret"] and rep.pages == 2 and rep.sources == 2
    d = data_of(html)
    md = d["pages"]["bridge"]["md"]
    assert "王小明" not in md and "〇〇〇" in md                       # private person tagged on the fact
    assert "議員甲" not in md and "某議員" in md                       # public-redact.txt
    assert "@someone_private" not in md and "threads.com" not in md    # personal handle, Threads link
    assert "[[secret]]" not in md and "secret" not in md and "見 （未公開條目）。" in md   # never the slug
    assert "同一件事" not in md and "- [[home]]：首頁" in md             # a 相關 entry to a left-out page goes
    assert set(d["sources"]) == {"bridge-2026", "bridge-cost"}
    assert d["sources"]["bridge-2026"]["url"] == f"../../#f={public_key('f', 'bridge-2026')}"
    assert "secret" not in d["pages"] and "_leads" not in d["pages"] and "_inbox" not in d["pages"]
    assert "_wanted" not in d["pages"] and "_conflicts" in d["pages"] and "cat:交通與建設" in d["pages"]
    assert d["book"] == {"title": "測試市", "cite": "facts", "guides": ["home"], "categories": ["交通與建設"],
                         "mode": "public", "facts_url": "../../", "shelf_url": "../"}   # no source spec or exclude list
    assert "@someone" not in "".join(html.values())                     # leads never reach the public page


def test_a_page_citing_a_hidden_fact_stops_the_build(tmp_path):
    pub = make(tmp_path, {"bridge": BRIDGE, "secret": ("秘密", "隱藏的事〔hidden-fact〕。")})
    html, rep = build_public(tmp_path, pub, INTERNAL, [], set(), scan=lambda p: [])
    assert html is None and rep.blocked == {"secret": ["hidden-fact"]}


def test_privacy_hits_stop_the_build(tmp_path):
    pub = make(tmp_path, {"bridge": BRIDGE})
    seen = {}

    def scan(payload):
        seen["keys"] = [f["key"] for f in payload["facts"]]
        return [("bridge", "未成年", "…")]
    html, rep = build_public(tmp_path, pub, INTERNAL, [], set(), scan=scan)
    assert html is None and rep.privacy and "bridge" in seen["keys"]


def test_posts_books_are_never_public(tmp_path):
    pub = make(tmp_path, {"bridge": BRIDGE}, cite="posts")
    html, rep = build_public(tmp_path, pub, INTERNAL, [], set(), scan=lambda p: [])
    assert html is None and "cite=facts" in rep.refused
