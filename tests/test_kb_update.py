import json

import pytest

from twmemokit import llm_tasks
from twmemokit.kb.build import build, cites
from twmemokit.kb.update import check_page, parse_assign, run

PAGE = """---
title: 天橋拆除
category: 交通與建設
summary: 測試市拆天橋。
updated: 2026-01-02
---
## 經過

拆除〔bridge-2026〕。
"""

SOURCES = {
    "bridge-2026": {"label": "2026-03", "date": "2026-03", "url": "https://example.org/a", "title": "測試市拆除天橋",
                    "text": "測試市 2026-03 拆除站前天橋。"},
    "bridge-cost": {"label": "2026-04", "date": "2026-04", "url": "https://example.org/b", "title": "天橋拆除經費",
                    "text": "議員甲指拆除經費 1,000 萬元；市府稱依法編列。"},
    "park-2026": {"label": "2026-05", "date": "2026-05", "url": "", "title": "公園改建", "text": "測試市公園改建。"},
    "noise": {"label": "2026-06", "date": "2026-06", "url": "", "title": "無關", "text": "別的城市的新聞。"},
}


@pytest.fixture
def cc(tmp_path, monkeypatch):
    tasks = tmp_path / "tasks"
    monkeypatch.setenv(llm_tasks.ENV, llm_tasks.CLAUDE_CODE)
    monkeypatch.setattr(llm_tasks, "TASKS_DIR", tasks)
    real = llm_tasks.ask
    monkeypatch.setattr(llm_tasks, "ask", lambda prompt, kind, tasks_dir=tasks: real(prompt, kind, tasks_dir))
    return tasks


def make_book(d):
    (d / "guides").mkdir(parents=True)
    (d / "concepts").mkdir()
    (d / "book.json").write_text(json.dumps({"title": "測試市", "cite": "facts", "guides": [],
                                             "categories": ["交通與建設", "環境與綠地"]}, ensure_ascii=False))
    (d / "sources.json").write_text(json.dumps(SOURCES, ensure_ascii=False))
    (d / "leads.json").write_text(json.dumps({"lead-1": {"title": "線索", "posts": []}}, ensure_ascii=False))
    (d / "concepts" / "bridge.md").write_text(PAGE)


def answer(tasks, kind, reply):
    for p in llm_tasks.pending(tasks):
        text = p.read_text(encoding="utf-8")
        if f"kind: {kind}" in text:
            (tasks / p.name.replace(".prompt.md", ".response.md")).write_text(reply(text), encoding="utf-8")


def test_assign_then_write_then_build(tmp_path, cc):
    book = tmp_path / "book"
    make_book(book)

    r = run(book, "principles.md")
    assert r["waiting"] == 1 and r["written"] == 0                     # round 1: one assignment prompt
    answer(cc, "kb-assign", lambda t: json.dumps({
        "assign": [{"source": "bridge-cost", "page": "bridge"}, {"source": "park-2026", "page": "park"}],
        "new": [{"slug": "park", "title": "公園改建", "category": "環境與綠地", "summary": "公園改建。"}],
        "skip": [{"source": "noise", "reason": "別的城市"}]}, ensure_ascii=False))

    r = run(book, "principles.md")
    assert r["assigned"] == 2 and r["skipped"] == 1 and r["waiting"] == 2   # round 2: one rewrite per page
    plan = json.loads((book / "plan.json").read_text())
    assert plan["assign"] == {"bridge-cost": "bridge", "park-2026": "park"}

    def write(t):
        if "`bridge`" in t:
            assert "議員甲指拆除經費" in t and "保留現在每一個〔來源ID〕" in t
            return PAGE.replace("拆除〔bridge-2026〕。", "拆除〔bridge-2026〕；議員甲指經費 1,000 萬元，市府稱依法編列〔bridge-cost〕。")
        return "---\ntitle: 公園改建\ncategory: 環境與綠地\nsummary: 公園改建。\nupdated: 2026-01-03\n---\n改建〔park-2026〕。"
    answer(cc, "kb-write", write)

    r = run(book, "principles.md")
    assert r["written"] == 2 and r["errors"] == [] and r["waiting"] == 0
    assert cites((book / "concepts" / "bridge.md").read_text()) == ["bridge-2026", "bridge-cost"]
    assert len(list((book / ".history").glob("bridge.*.md"))) == 1      # the old page is kept
    log = [json.loads(x) for x in (book / "updates.jsonl").read_text().splitlines()]
    assert {x["page"] for x in log} == {"bridge", "park"} and next(x for x in log if x["page"] == "park")["new_page"]
    assert json.loads((book / "plan.json").read_text()) == {"assign": {}, "new": {}}

    rep = build(book)
    assert rep.ok and rep.inbox == []                                     # noise was skipped, the rest is cited
    assert "別的城市" in (book / "data.js").read_text()                    # 略過 is listed with its reason


def test_a_bad_rewrite_is_not_written(tmp_path, cc):
    book = tmp_path / "book"
    make_book(book)
    run(book, "principles.md")
    answer(cc, "kb-assign", lambda t: json.dumps({"assign": [{"source": "bridge-cost", "page": "bridge"}],
                                                  "skip": [{"source": "park-2026", "reason": "x"},
                                                           {"source": "noise", "reason": "y"}]}))
    run(book, "principles.md")
    answer(cc, "kb-write", lambda t: PAGE.replace("〔bridge-2026〕", "〔bridge-cost,lead-1〕"))
    r = run(book, "principles.md")
    assert r["written"] == 0 and "拿掉了原本的出處 bridge-2026" in r["errors"][0] and "待查線索 lead-1" in r["errors"][0]
    assert "〔bridge-2026〕" in (book / "concepts" / "bridge.md").read_text()


def test_api_mode_needs_yes(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv(llm_tasks.ENV, "api")
    book = tmp_path / "book"
    make_book(book)
    r = run(book, "principles.md")
    assert r == {"assigned": 0, "skipped": 0, "written": 0, "waiting": 0, "errors": [], "tasks": []}
    assert "--yes" in capsys.readouterr().out


def test_parse_assign_keeps_only_this_batch():
    got = parse_assign('```json\n{"assign": [{"source": "a", "page": "p"}, {"source": "z", "page": "p"}],'
                       ' "new": [{"slug": "Bad Slug"}, {"slug": "ok-1", "title": "t"}], "skip": []}\n```', ["a"])
    assert got["assign"] == {"a": "p"} and list(got["new"]) == ["ok-1"]


def test_check_page_needs_frontmatter():
    assert check_page("沒有頭", [], [], SOURCES, None) == ["沒有 frontmatter（title、category）"]


def test_batches_one_at_a_time_and_new_pages_can_link_each_other(tmp_path, cc):
    book = tmp_path / "book"
    make_book(book)
    replies = {   # batch of one source each, newest first: noise, park-2026, bridge-cost
        "[noise]": {"skip": [{"source": "noise", "reason": "別的城市"}]},
        "[park-2026]": {"assign": [{"source": "park-2026", "page": "park"}],
                        "new": [{"slug": "park", "title": "公園改建", "category": "環境與綠地", "summary": "公園。"}]},
        "[bridge-cost]": {"assign": [{"source": "bridge-cost", "page": "cost"}],
                          "new": [{"slug": "cost", "title": "拆除經費", "category": "交通與建設", "summary": "經費。"}]},
    }

    def reply(text):
        return json.dumps(next(v for k, v in replies.items() if k in text.split("來源：", 1)[1]), ensure_ascii=False)
    seen = []
    for _ in range(3):
        r = run(book, "principles.md", batch=1)
        assert r["waiting"] == 1 and len(r["tasks"]) == 1                 # only one batch is asked per run
        seen += [p.read_text() for p in llm_tasks.pending(cc)]
        answer(cc, "kb-assign", reply)
    assert "park | 公園改建" in seen[2] and "新條目" in seen[2]          # the third batch sees the page the second opened
    r = run(book, "principles.md", batch=1)
    assert r["waiting"] == 2                                              # all assigned: now the rewrites
    prompts = {p.read_text().split("條目 `")[1].split("`")[0]: p.read_text() for p in llm_tasks.pending(cc)}
    assert "[[park]] 公園改建" in prompts["cost"] and "[[cost]] 拆除經費" in prompts["park"]


def test_all_answered_rewrites_are_written_in_one_run(tmp_path, cc):
    book = tmp_path / "book"
    make_book(book)
    run(book, "principles.md")
    answer(cc, "kb-assign", lambda t: json.dumps({
        "assign": [{"source": "bridge-cost", "page": "cost"}, {"source": "park-2026", "page": "park"},
                   {"source": "noise", "page": "noise-page"}],
        "new": [{"slug": s, "title": s, "category": "交通與建設", "summary": s} for s in ("cost", "park", "noise-page")]}))
    r = run(book, "principles.md")
    assert r["waiting"] == 3

    def write(t):
        slug = t.split("條目 `")[1].split("`")[0]
        sid = {"cost": "bridge-cost", "park": "park-2026", "noise-page": "noise"}[slug]
        return f"---\ntitle: {slug}\ncategory: 交通與建設\nsummary: {slug}\nupdated: 2026-01-03\n---\n內容〔{sid}〕。"
    answer(cc, "kb-write", write)
    r = run(book, "principles.md")
    assert r["written"] == 3 and r["waiting"] == 0 and r["errors"] == []     # not one page per run
