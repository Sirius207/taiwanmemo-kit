import json

import pytest

from twmemokit.tools import review_check as rc


def _report():
    return {"summary": "部分錯誤：示範市長稱新橋三年完工屬實；說議員收賄沒有依據。",
            "claims": [
                {"text": "示範市長稱新橋三年完工", "verdict": "確實說過", "explanation": "據示範日報報導。"},
                {"text": "示範議員收賄", "verdict": "證據不足", "explanation": "查無起訴或判決紀錄。"},
                {"text": "新橋花了 3 億", "verdict": "錯誤", "explanation": "議員質詢稱 3 億，市府預算書是 2 億。"}],
            "statements": [], "revisions": [{"date": "2026-01-01T00:00:00", "change": "新增事實陳述"}]}


def test_checklist_picks_the_rules_the_report_needs():
    qs = rc.checklist(_report())
    assert 8 <= len(qs) <= 12 and [q["id"] for q in qs] == list(range(1, len(qs) + 1))
    rules = " ".join(q["rule"] for q in qs)
    for rule in ("§3.5", "§3.1", "§8.1、§10.4", "§0.4"):         # judicial words, a quote, an accusation, an unverified claim
        assert rule in rules, rule
    quote = next(q for q in qs if q["rule"].startswith("§3.1"))
    assert quote["where"] == ["claims[0]"]


def test_a_plain_report_still_gets_eight_questions():
    qs = rc.checklist({"summary": "事件屬實：示範公園開幕。", "claims": [{"text": "示範公園開幕", "verdict": "事件屬實", "explanation": "據示範日報。"}]})
    assert len(qs) == 8


def test_save_records_the_answers_and_a_later_change_makes_it_stale(tmp_path, monkeypatch):
    monkeypatch.setattr(rc.paths, "FACTCHECKS", tmp_path)
    (tmp_path / "r1.json").write_text(json.dumps(_report(), ensure_ascii=False), encoding="utf-8")
    qs = rc.checklist(_report())
    answers = [{"id": q["id"], "answer": "符合", "why": "來源寫的一致"} for q in qs]
    with pytest.raises(ValueError):                              # every question answered once
        rc.save({"rid": "r1", "answers": answers[:-1]})
    answers[2] = {"id": 3, "answer": "不符", "why": "摘要標籤與核心主張不同", "where": "summary"}
    v = rc.save({"rid": "r1", "model": "示範模型", "answers": answers}, now="2026-02-01T00:00:00")
    assert v["result"] == "1 項不符" and v["items"][2]["at"] == "summary"
    r = json.loads((tmp_path / "r1.json").read_text(encoding="utf-8"))
    assert r["revisions"][-1]["record"] is True and rc.current(r) is not None
    r["revisions"].append({"date": "2026-03-01T00:00:00", "change": "更正說明"})
    assert rc.current(r) is None
    r["revisions"][-1] = {"date": "2026-03-01T00:00:00", "change": "寫法：來源補上日期", "record": True}
    assert rc.current(r) is not None
