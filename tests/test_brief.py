"""重點: the bullets beside a report's full text (twmemokit/brief.py, tools/brief.py, the report dialog)."""
import contextlib
import json

from tests.test_fact_points import _node, paths_static
from twmemokit import brief
from twmemokit.facts_data import _report, public_payload
from twmemokit.facts_lint import lint_report, warn_report
from twmemokit.tools import brief as tool

URL = "https://news.example/1"


def _report_json():
    return {"report_id": "A", "verdict_tag": "部分錯誤", "summary": "部分錯誤：圖書館 2025 年已恢復採購", "post_ids": ["A"], "claims": [
        {"text": "圖書館四年沒買新書", "verdict": "部分錯誤", "explanation": "據示範通訊社 2025-07-16 報導，新增 3,200 冊。",
         "evidence": [{"title": "圖書館恢復採購", "url": URL, "publisher": "示範通訊社", "tier": "B"}]}]}


def _brief(**kw):
    return {"end": "圖書館已恢復採購。", "fix": [{"text": "「四年沒買新書」：2025-07 新增 3,200 冊（示範通訊社）。",
                                         "cites": [{"name": "示範通訊社", "url": URL}]}], **kw}


def test_bullets_may_only_say_what_the_report_or_post_has():
    r = _report_json()
    assert brief.problems(r, _brief()) == []
    assert brief.problems(r, _brief(view=[{"text": "「真離譜」是評論。"}]), "真離譜！") == []
    bad = brief.problems(r, _brief(end="", ok=[{"text": "新增 4,000 冊，館長說「很多」（示範日報）。",
                                               "cites": [{"name": "示範通訊社", "url": "https://other.example"}]}]))
    assert [x.split("：")[0] for x in bad] == ["沒有小結", "數字不在報告或貼文裡", "引號不是報告或貼文的原文", "不是這份報告的來源", "文字裡沒有依序點名「示範通訊社」"]


def test_bullets_stop_showing_once_a_claim_changes():
    r = _report_json()
    r["brief"] = {**_brief(), "basis": brief.basis(r)}
    assert _report(r, r["claims"], [])["brief"]["fix"][0]["cites"][0]["url"] == URL
    r["claims"][0]["verdict"] = "正確"
    assert "brief" not in _report(r, r["claims"], [])
    assert any(field == "brief" and "重點要重寫" in rule for field, rule, _ in warn_report(r))


def test_bullets_are_linted_like_the_rest_of_the_report():
    r = _report_json()
    r["brief"] = {**_brief(view=[{"text": "陸配團體的評論。"}]), "basis": brief.basis(r)}
    assert any(field == "brief.view[0]" for field, _, _ in lint_report(r))


def test_apply_writes_bullets_and_leaves_the_report_alone(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(tool, "FC", tmp_path)
    monkeypatch.setattr(tool, "LOG", tmp_path / "rewrites" / "briefs.jsonl")
    monkeypatch.setattr(tool, "save_lock", contextlib.nullcontext)
    monkeypatch.setattr(tool, "check", lambda rid, r, now: None)
    monkeypatch.setattr(tool, "posts_text", lambda r: "")
    monkeypatch.setattr(tool, "write", lambda f, r: open(f, "w", encoding="utf-8").write(json.dumps(r, ensure_ascii=False)))
    before = {**_report_json(), "checked_by": "human-confirmed"}
    (tmp_path / "A.json").write_text(json.dumps(before, ensure_ascii=False), encoding="utf-8")
    edits = tmp_path / "edits.json"
    edits.write_text(json.dumps([{"rid": "A", "brief": _brief()}, {"rid": "B", "brief": _brief()}], ensure_ascii=False), encoding="utf-8")
    assert tool.run_apply(str(edits), dry=True) == (1, 1)
    assert "brief" not in json.loads((tmp_path / "A.json").read_text(encoding="utf-8"))
    assert tool.run_apply(str(edits)) == (1, 1)
    after = json.loads((tmp_path / "A.json").read_text(encoding="utf-8"))
    assert {k: v for k, v in after.items() if k not in ("brief", "revisions")} == before and brief.current(after)
    assert tool.run_apply(str(edits)) == (0, 1)            # run twice: nothing to write again


def test_public_page_drops_a_link_to_a_source_it_may_not_show():
    lead = "https://cofacts.tw/article/1"
    b = {"end": "小結", "ok": [{"text": "有依據（示範平台、示範通訊社）。", "cites": [{"name": "示範平台", "url": lead}, {"name": "示範通訊社", "url": URL}]}]}
    fact = {"key": "k", "text": "事實", "mentions": [{"report_id": "A", "report": {"brief": b, "claims": []}}]}
    out = public_payload([fact], set())["facts"][0]["mentions"][0]["report"]["brief"]
    assert [c["url"] for c in out["ok"][0]["cites"]] == [URL] and out["end"] == "小結"


def test_dialog_links_cited_outlets_in_order_and_escapes_the_text():
    src = (paths_static() / "facts.js").read_text(encoding="utf-8")
    cut = src[src.index("const BRIEF"):src.index("function wireTabs")]
    b = {"end": "a<b", "ok": [{"text": "公視說<i>（公視）。後來（中央社、公視）。",
                               "cites": [{"name": "公視", "url": "u1"}, {"name": "中央社", "url": "u2"}, {"name": "公視", "url": "u3"}]}]}
    html = json.loads(_node('const esc = (s) => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;");\n' + cut +
                            f"console.log(JSON.stringify(reportTabs(briefHtml({json.dumps(b)}), 'ARTICLE')));"))
    assert [html.index(f'href="{u}"') for u in ("u1", "u2", "u3")] == sorted(html.index(f'href="{u}"') for u in ("u1", "u2", "u3"))
    assert "公視說&lt;i>（<a" in html and "a&lt;b" in html and "需要更正" not in html
    assert html.index("重點</button>") < html.index("文章版</button>") and html.index("hidden") < html.index("ARTICLE")
