import json

import pytest

from twmemokit.facts_lint import lint_report
from twmemokit.report_io import LintRefused, check_why, gate, new_issues, remind, write


def _report(**kw) -> dict:
    r = {"report_id": "R1", "summary": "部分錯誤：示範市的說法。", "verdict_tag": "部分錯誤", "post_verdicts": {},
         "claims": [{"text": "示範市去年蓋了三座橋", "verdict": "部分錯誤", "explanation": "據示範日報報導只蓋了兩座。",
                     "evidence": [{"url": "https://news.example/1", "title": "示範市橋梁", "publisher": "示範日報", "tier": "C"}]}]}
    r.update(kw)
    return r


def test_a_new_blocking_problem_is_refused():
    before = _report()
    after = json.loads(json.dumps(before))
    after["claims"][0]["verdict"] = "錯誤"
    after["claims"][0]["evidence"] = []                       # 錯誤 with no source
    with pytest.raises(LintRefused, match="錯誤沒有來源"):
        gate("R1", before, after)


def test_an_old_problem_does_not_block_an_unrelated_edit():
    before = _report()
    before["claims"][0].update(verdict="錯誤", evidence=[])
    after = json.loads(json.dumps(before))
    after["summary"] = "部分錯誤：示範市的說法有誤。"
    gate("R1", before, after)                                  # no exception


def test_an_old_problem_on_a_shifted_claim_is_still_old():
    bad = {"text": "示範市長說過某句話", "verdict": "錯誤", "explanation": "查無此話。", "evidence": []}
    before = _report()
    before["claims"].append(bad)
    after = _report()
    after["claims"] = [dict(bad)]                              # claim 1 became claim 0 (the first was dropped)
    assert lint_report(after) and not new_issues(before, after, lint_report)


def test_a_new_report_is_checked_in_full():
    r = _report()
    r["claims"][0].update(verdict="錯誤", evidence=[])
    with pytest.raises(LintRefused):
        gate("R1", None, r)


def test_write_refuses_and_leaves_the_file(tmp_path):
    f = tmp_path / "R1.json"
    f.write_text(json.dumps(_report(), ensure_ascii=False), encoding="utf-8")
    r = _report()
    r["claims"][0].update(verdict="錯誤", evidence=[])
    with pytest.raises(LintRefused):
        write(f, r)
    assert json.loads(f.read_text(encoding="utf-8"))["claims"][0]["verdict"] == "部分錯誤"
    ok = _report(summary="部分錯誤：示範市只蓋了兩座橋。")
    write(f, ok)
    assert json.loads(f.read_text(encoding="utf-8"))["summary"] == ok["summary"]


def test_new_reminders_are_printed_once():
    before = _report()
    after = _report()
    after["claims"][0]["explanation"] = "去年只蓋了兩座。"         # the source is no longer named
    lines = []
    warns = remind("R1", before, after, out=lines.append)
    assert any("說明沒寫出處" in w for _, w, _ in warns) and lines
    assert not remind("R1", after, after, out=lines.append)


@pytest.mark.parametrize("why", ["", " ", "x", "同上", "同上。", "如上"])
def test_an_empty_reason_is_refused(why):
    with pytest.raises(ValueError):
        check_why(why)


def test_a_short_real_reason_is_allowed():
    assert check_why("補查") == "補查"


def _files(tmp_path, monkeypatch, n_runs=0, confirmed=True):
    from twmemokit.tools import edit_cap, report_edit
    d = tmp_path / "factchecks"
    d.mkdir()
    monkeypatch.setattr(report_edit, "FC", d)
    monkeypatch.setattr(report_edit, "CANON", tmp_path / "facts.json")
    monkeypatch.setattr(report_edit, "LOG", tmp_path / "rewrites" / "report-edits.jsonl")
    monkeypatch.setattr(edit_cap, "APPROVALS", tmp_path / "rewrites" / "edit-approvals.jsonl")
    r = _report(checked_by="human-confirmed" if confirmed else "ai-draft",
                statements=[{"id": "s1", "text": "示範市去年蓋了 2 座橋", "claims": [0], "evidence": []}],
                revisions=[{"date": f"2026-11-0{k + 1}T00:00:00", "change": "x"} for k in range(n_runs)])
    (d / "R1.json").write_text(json.dumps(r, ensure_ascii=False), encoding="utf-8")
    return d / "R1.json"


def test_report_edit_refuses_only_the_edit_that_adds_a_problem(tmp_path, monkeypatch, capsys):
    from twmemokit.tools import report_edit
    f = _files(tmp_path, monkeypatch, confirmed=False)
    p = tmp_path / "e.json"
    p.write_text(json.dumps([
        {"op": "drop_evidence", "rid": "R1", "i": 0, "url": "https://news.example/1", "why": "來源不相符"},
        {"op": "summary", "rid": "R1", "old": "的說法", "new": "的橋梁數字", "why": "寫清楚主題"},
    ], ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(report_edit, "FC", f.parent)
    before = json.loads(f.read_text(encoding="utf-8"))
    before["claims"][0]["verdict"] = "錯誤"                    # 錯誤: dropping its only source is a new problem
    before["summary"], before["verdict_tag"] = "錯誤：示範市的說法。", "錯誤"
    f.write_text(json.dumps(before, ensure_ascii=False), encoding="utf-8")
    report_edit.apply(str(p))
    r = json.loads(f.read_text(encoding="utf-8"))
    assert r["claims"][0]["evidence"] and r["summary"] == "錯誤：示範市的橋梁數字。"
    assert "REFUSED R1 drop_evidence" in capsys.readouterr().out
    log = [json.loads(x) for x in (tmp_path / "rewrites" / "report-edits.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [x["op"] for x in log] == ["summary"]


def test_edit_text_is_a_capped_correction_that_keeps_numbers(tmp_path, monkeypatch):
    from twmemokit.tools import edit_cap, edit_text
    f = _files(tmp_path, monkeypatch)
    monkeypatch.setattr(edit_text, "FC", str(f.parent) + "/")
    with pytest.raises(ValueError, match="少了數字"):
        edit_text.edit("R1", "s1", "示範市去年蓋了兩座橋", why="依官方統計")
    with pytest.raises(ValueError):
        edit_text.edit("R1", "s1", "示範市去年蓋了 2 座橋梁", why="同上")
    edit_text.edit("R1", "s1", "示範市去年蓋了 2 座橋梁", why="依官方統計")
    r = json.loads(f.read_text(encoding="utf-8"))
    assert r["statements"][0]["text"] == "示範市去年蓋了 2 座橋梁" and r["checked_by"] == "ai-draft"
    assert [v["change"] for v in r["revisions"]] == ["更正事實：依官方統計", "撤回人工確認：確認後又修改內容"]
    f2 = _files(tmp_path / "b", monkeypatch, n_runs=edit_cap.CAP) if (tmp_path / "b").mkdir() is None else None
    monkeypatch.setattr(edit_text, "FC", str(f2.parent) + "/")
    with pytest.raises(edit_cap.CapReached):
        edit_text.edit("R1", "s1", "示範市去年蓋了 2 座橋梁", why="依官方統計")


def test_addev_is_capped_and_withdraws_a_confirmation(tmp_path, monkeypatch, capsys):
    from twmemokit.tools import addev
    f = _files(tmp_path, monkeypatch)
    monkeypatch.setattr(addev, "FC", str(f.parent) + "/")
    monkeypatch.setattr(addev, "CANON", str(tmp_path / "facts.json"))
    addev.add("R1#s1", "https://news.example/2", "示範市橋梁統計", "示範晚報", "2026-01-02")
    r = json.loads(f.read_text(encoding="utf-8"))
    assert "https://news.example/2" in r["statements"][0]["evidence"] and r["checked_by"] == "ai-draft"
    assert r["revisions"][0]["change"] == "補來源：示範晚報（補充交叉比對來源）"
    addev.add("R1#s1", "https://news.example/2", "示範市橋梁統計", "示範晚報")      # already there: no new revision
    assert len(json.loads(f.read_text(encoding="utf-8"))["revisions"]) == 2


def test_fewer_of_the_same_problem_is_not_a_new_problem():
    from twmemokit.report_io import new_issues
    rules = lambda r: [("claims[0].explanation", f"寫法：點名了沒附上的來源（{r['missing']}）", r["text"])]   # noqa: E731
    before = {"missing": "甲報、乙報", "text": "甲報、乙報報導"}
    assert new_issues(before, {"missing": "乙報", "text": "甲報、乙報報導"}, rules) == []
    assert new_issues(None, {"missing": "乙報", "text": "甲報、乙報報導"}, rules)


# ---- the page-level promoted rules (warn_payload) run on write too ----

def _page_report(rid, pid, verdict="大致屬實", claim_verdict="大致屬實", tier="C", key=None, **kw):
    claim = {"text": "示範市去年蓋了兩座橋", "verdict": claim_verdict, "explanation": "據示範日報報導，示範市去年蓋了兩座橋。",
             "evidence": [{"url": f"https://news.example/{rid}", "title": "示範市橋梁", "publisher": "示範日報", "tier": tier,
                           "date": "2026-01-02"}]}
    st = {"id": "s1", "text": "據示範日報報導，示範市去年蓋了兩座橋", "evidence": [f"https://news.example/{rid}"],
          **({"key": key} if key else {})}
    r = {"report_id": rid, "summary": f"{verdict}：示範市蓋橋。", "verdict_tag": verdict, "post_ids": [pid],
         "posts": [{"post_id": pid}], "post_verdicts": {}, "claims": [claim], "statements": [st]}
    r.update(kw)
    return r


@pytest.fixture
def page_dir(tmp_path, monkeypatch):
    from twmemokit import report_io
    monkeypatch.setattr(report_io.paths, "FACTCHECKS", tmp_path)
    monkeypatch.setattr(report_io, "POST_TEXT", lambda pid: "示範市去年蓋了兩座橋")
    return tmp_path


def test_a_correct_verdict_without_an_a_or_b_source_is_refused_on_write(page_dir):
    before = _page_report("R1", "P1")
    after = _page_report("R1", "P1", verdict="正確", claim_verdict="正確", summary="正確：示範市蓋橋。")
    with pytest.raises(LintRefused, match="正確沒有 A／B 級來源"):
        gate("R1", before, after)
    gate("R1", before, _page_report("R1", "P1", verdict="正確", claim_verdict="正確", tier="A", summary="正確：示範市蓋橋。"))
    gate("R1", after, after)                                    # already there: an unrelated edit passes


def test_the_same_post_judged_differently_under_the_same_fact_is_refused(page_dir):
    other = _page_report("R2", "P1", key="bridge-2026")
    (page_dir / "R2.json").write_text(json.dumps(other, ensure_ascii=False), encoding="utf-8")
    before = _page_report("R1", "P1", key="bridge-2026")
    after = _page_report("R1", "P1", verdict="部分錯誤", key="bridge-2026", summary="部分錯誤：示範市蓋橋。")
    with pytest.raises(LintRefused, match="同一則貼文判定不一致"):
        gate("R1", before, after)
    gate("R1", None, before)                                    # a new report that agrees is saved


def test_an_empty_said_line_and_a_media_only_fact_without_attribution_are_refused(page_dir):
    before = _page_report("R1", "P1", post_ids=["P1", "P2"], posts=[{"post_id": "P1"}, {"post_id": "P2"}],
                          post_verdicts={"P1": {"verdict_tag": "大致屬實"}, "P2": {"verdict_tag": "大致屬實", "said": "示範市蓋了橋"}})
    after = json.loads(json.dumps(before))
    after["post_verdicts"]["P2"].pop("said")
    from twmemokit import report_io
    report_io.POST_TEXT = lambda pid: "示範市去年蓋了兩座橋" if pid == "P1" else "完全無關的內容"
    with pytest.raises(LintRefused, match="貼文稱列空白"):
        gate("R1", before, after)
    plain = json.loads(json.dumps(before))
    plain["statements"][0]["text"] = "示範市去年蓋了兩座橋"
    with pytest.raises(LintRefused, match="只有一般媒體"):
        gate("R1", before, plain)
    unsourced = json.loads(json.dumps(plain))
    unsourced["statements"][0]["evidence"] = []
    gate("R1", unsourced, plain)                                # a first source for an unsourced fact is not a new problem


def test_the_page_rules_are_promoted_ones():
    from twmemokit.lint_baseline import PROMOTED
    from twmemokit.report_io import PAGE_RULES
    assert PAGE_RULES <= PROMOTED and len(PAGE_RULES) == 4


def test_a_shared_post_changed_in_every_report_of_one_run_is_not_refused(page_dir, monkeypatch, capsys):
    from twmemokit.tools import edit_cap, report_edit
    monkeypatch.setattr(report_edit, "FC", page_dir)
    monkeypatch.setattr(report_edit, "CANON", page_dir / "facts.json")
    monkeypatch.setattr(report_edit, "LOG", page_dir / "rewrites" / "report-edits.jsonl")
    monkeypatch.setattr(edit_cap, "APPROVALS", page_dir / "rewrites" / "edit-approvals.jsonl")
    for rid in ("R1", "R2"):
        r = _page_report(rid, "P1", key="bridge-2026")
        r["post_verdicts"] = {"P1": {"verdict_tag": "大致屬實", "note": "據示範日報報導，示範市去年蓋了兩座橋。"}}
        (page_dir / f"{rid}.json").write_text(json.dumps(r, ensure_ascii=False), encoding="utf-8")
    edit = {"op": "post_verdict", "pid": "P1", "verdict": "事件屬實", "note": "據示範日報報導，示範市去年蓋了兩座橋，與貼文相符。",
            "why": "補查後貼文說的都有報導"}
    one_file = page_dir / "one.json"
    one_file.write_text(json.dumps([{**edit, "rid": "R1"}], ensure_ascii=False), encoding="utf-8")
    report_edit.apply(str(one_file))                            # only one of the two: refused, they would disagree
    assert "REFUSED R1 post_verdict" in capsys.readouterr().out
    both = page_dir / "both.json"
    both.write_text(json.dumps([{"rid": "R1", "op": "summary", "old": "示範市蓋橋", "new": "示範市去年蓋橋", "why": "寫出年份",
                                 "wording": True},     # before its own post edit: R1 still disagrees with R2's plan
                                {**edit, "rid": "R1"}, {**edit, "rid": "R2"}], ensure_ascii=False), encoding="utf-8")
    report_edit.apply(str(both))                                # both in one run: each sees the other's end state
    out = capsys.readouterr().out
    assert "REFUSED" not in out and "注意" not in out
    for rid in ("R1", "R2"):
        assert json.loads((page_dir / f"{rid}.json").read_text(encoding="utf-8"))["post_verdicts"]["P1"]["verdict_tag"] == "事件屬實"


def test_a_shared_post_set_two_ways_in_one_run_is_refused_and_other_edits_still_pass(page_dir, monkeypatch, capsys):
    from twmemokit.tools import edit_cap, report_edit
    monkeypatch.setattr(report_edit, "FC", page_dir)
    monkeypatch.setattr(report_edit, "CANON", page_dir / "facts.json")
    monkeypatch.setattr(report_edit, "LOG", page_dir / "rewrites" / "report-edits.jsonl")
    monkeypatch.setattr(edit_cap, "APPROVALS", page_dir / "rewrites" / "edit-approvals.jsonl")
    for rid in ("R1", "R2"):
        r = _page_report(rid, "P1", key="bridge-2026")
        r["post_verdicts"] = {"P1": {"verdict_tag": "大致屬實", "note": "據示範日報報導，示範市去年蓋了兩座橋。"}}
        (page_dir / f"{rid}.json").write_text(json.dumps(r, ensure_ascii=False), encoding="utf-8")
    note = "據示範日報報導，示範市去年蓋了兩座橋，與貼文相符。"
    p = page_dir / "run.json"
    p.write_text(json.dumps([
        {"rid": "R1", "op": "summary", "old": "示範市蓋橋", "new": "示範市去年蓋橋", "why": "寫出年份", "wording": True},
        {"rid": "R1", "op": "post_verdict", "pid": "P1", "verdict": "事件屬實", "note": note, "why": "補查後貼文說的都有報導"},
        {"rid": "R2", "op": "post_verdict", "pid": "P1", "verdict": "部分錯誤", "note": note, "why": "另一種看法"},
    ], ensure_ascii=False), encoding="utf-8")
    report_edit.apply(str(p))
    out = capsys.readouterr().out
    assert "REFUSED R1 post_verdict" in out and "REFUSED R2 post_verdict" in out
    r1 = json.loads((page_dir / "R1.json").read_text(encoding="utf-8"))
    assert r1["summary"].endswith("示範市去年蓋橋。") and r1["post_verdicts"]["P1"]["verdict_tag"] == "大致屬實"
