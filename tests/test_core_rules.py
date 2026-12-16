import json

from twmemokit import core_rules
from twmemokit.tools import review_check as rc
from twmemokit.tools import sample_audit as sa


def test_every_checklist_question_is_a_must_keep_rule():
    rules = {r["id"]: r for r in core_rules.load()}
    r = {"summary": "部分錯誤：示範議員指示範局長收賄，檢方已起訴。",
         "claims": [{"text": "示範局長收賄", "verdict": "部分錯誤", "explanation": "示範地檢署起訴，一審尚未判決。"}]}
    qs = rc.checklist(r)
    assert 8 <= len(qs) <= 12
    assert all(q["core"] in rules and rules[q["core"]]["q"] == q["q"] for q in qs)


def test_the_page_lists_every_rule_before_the_principles():
    from twmemokit.factcheck import principles_for_model
    page = core_rules.page()
    n = len(core_rules.load())
    assert page.startswith(f"## 必守 {n} 條") and page.count("\n") == n + 1
    assert principles_for_model().startswith(page)


def test_allocate_spreads_the_sample_over_levels_highest_first():
    assert sa.allocate({5: 100, 4: 100, 3: 100, 2: 100, 1: 100}, 20) == {5: 4, 4: 4, 3: 4, 2: 4, 1: 4}
    assert sa.allocate({5: 100, 4: 100, 3: 100}, 20) == {5: 7, 4: 7, 3: 6}
    assert sa.allocate({5: 2, 4: 100, 1: 0}, 10) == {5: 2, 4: 8}


def test_draw_and_score(tmp_path, monkeypatch):
    fc = tmp_path / "factchecks"
    fc.mkdir()
    monkeypatch.setattr(sa.paths, "FACTCHECKS", fc)
    by = {}
    for i in range(6):
        rid = f"R{i}"
        (fc / f"{rid}.json").write_text(json.dumps({"summary": "事件屬實：示範公園開幕。", "claims": [
            {"text": "示範公園開幕", "verdict": "事件屬實", "explanation": "據示範日報。"}]}, ensure_ascii=False), encoding="utf-8")
        by[rid] = 5 if i < 2 else 3
    sheet = sa.draw(4, seed=7, by_report=by)
    assert sheet["n"] == 4 and sorted(it["sens"] for it in sheet["items"]) == [3, 3, 5, 5]
    assert sa.draw(4, seed=7, by_report=by)["items"] == sheet["items"]       # the seed draws the same sample
    out = tmp_path / "audit"
    sa.write_sheet(sheet, out)
    first = sheet["items"][0]["rid"]
    qs = json.loads((out / f"{first}.questions.json").read_text(encoding="utf-8"))["questions"]
    answers = [{"id": q["id"], "answer": "不符" if q["core"] == "R06" else "符合", "why": "示範"} for q in qs]
    (out / f"{first}.answers.json").write_text(json.dumps({"rid": first, "answers": answers}, ensure_ascii=False), encoding="utf-8")
    res = sa.score([out])
    assert res["rules"]["R06"] == {"checked": 1, "broken": 1, "rate": 1.0}
    assert len(res["missing"]) == 3 and "R06" in sa.table(res)
