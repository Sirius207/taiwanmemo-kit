import pytest

from twmemokit.tools.report_edit import one


def test_statement_fact_text_can_attach_a_source(tmp_path, monkeypatch):
    from twmemokit.tools import report_edit
    monkeypatch.setattr(report_edit, "FC", tmp_path / "factchecks")
    r = {"claims": [], "statements": [{"id": "s1", "text": "據自由時報報導，舊", "evidence": ["https://a"]}]}
    before, after, note, correction = one(r, {}, {"op": "fact_text", "sid": "s1", "new": "依移民署統計，新",
                                              "add_evidence": ["https://b", "https://a"], "why": "改依原始統計",
                                              "titles": {"https://a": "示範甲", "https://b": "示範乙"}}, "2026-10-27T00:00:00")
    assert r["statements"][0]["evidence"] == ["https://a", "https://b"]
    assert (before, after, correction) == ("據自由時報報導，舊", "依移民署統計，新", True)


def test_a_second_run_of_the_same_edit_is_refused():
    import pytest
    r = {"claims": [{"text": "x", "explanation": "a", "evidence": [{"url": "u", "date": ""}]}], "post_verdicts": {}}
    fix = {"op": "fix_evidence", "i": 0, "url": "u", "set": {"date": "2025-01-01"}, "why": "測試原因"}
    pv = {"op": "post_verdict", "pid": "P", "verdict": "正確", "note": "n", "why": "測試原因"}
    ex = {"op": "explanation", "i": 0, "new": "b", "why": "測試原因"}
    for e in (fix, pv, ex):
        one(r, {}, e, "2026-10-27T00:00:00")
        with pytest.raises(ValueError):
            one(r, {}, e, "2026-10-27T00:00:01")


def test_a_second_run_of_the_same_fact_text_is_refused(tmp_path, monkeypatch):
    from twmemokit.tools import report_edit
    monkeypatch.setattr(report_edit, "FC", tmp_path / "factchecks")
    r = {"claims": [], "statements": [{"id": "s1", "text": "舊"}]}
    canon = {"k": {"text": "舊"}}
    for e in ({"op": "fact_text", "sid": "s1", "new": "新", "why": "測試原因"},
              {"op": "fact_text", "key": "k", "new": "新", "why": "測試原因"}):
        one(r, canon, e, "2026-10-27T00:00:00")
        with pytest.raises(ValueError):           # unchanged text: no second 更正事實 line
            one(r, canon, e, "2026-10-27T00:00:00")
    assert len(canon["k"]["revisions"]) == 1
    one(r, canon, {"op": "fact_text", "sid": "s1", "new": "新", "add_evidence": ["https://c"], "why": "測試原因", "titles": {"https://c": "示範丙"}}, "t")  # same text, new source
    assert r["statements"][0]["evidence"] == ["https://c"]


def test_search_summary_is_recorded_as_a_record_not_a_correction():
    r = {"claims": [{"text": "x", "search_summary": "未另行搜尋"}]}
    _, after, note, correction = one(r, {}, {"op": "search_summary", "i": 0, "new": "2026-10-27 WebSearch：x（沒有找到）", "why": "測試原因"}, "t")
    assert r["claims"][0]["search_summary"].startswith("2026-10-27") and not correction and "查詢紀錄" in note


def test_claim_text_is_a_correction():
    r = {"claims": [{"text": "托育中心集體虐童，影像多段施暴"}]}
    _, after, note, correction = one(r, {}, {"op": "claim_text", "i": 0, "new": "托育中心集體不當對待幼童", "why": "§9.2"}, "t")
    assert correction and r["claims"][0]["text"] == after and "更正主張文字" in note


def test_fact_point_on_a_statement_of_the_report():
    r = {"claims": [], "statements": [{"id": "s1", "text": "t", "points": ["小組決議請主管機關處理", "其他"]}]}
    before, after, note, correction = one(r, {}, {"op": "fact_point", "sid": "s1", "old": "小組決議", "new": "據報導，小組決議",
                                              "why": "改寫成引述"}, "2026-10-28T00:00:00")
    assert r["statements"][0]["points"][0] == "據報導，小組決議請主管機關處理" and correction


def test_fact_drop_evidence_removes_a_source_from_a_canonical_fact():
    import pytest
    canon = {"k": {"text": "t", "evidence": ["https://a", "https://zh.wikipedia.org/x"]}}
    one({"claims": []}, canon, {"op": "fact_drop_evidence", "key": "k", "url": "https://zh.wikipedia.org/x", "why": "D 級"}, "2026-10-28T00:00:00")
    assert canon["k"]["evidence"] == ["https://a"]
    with pytest.raises(ValueError):
        one({"claims": []}, canon, {"op": "fact_drop_evidence", "key": "k", "url": "https://zh.wikipedia.org/x", "why": "D 級"}, "t")


def test_event_title_is_a_wording_fix():
    r = {"claims": [], "event_title": "某市長回嗆議員"}
    before, after, note, correction = one(r, {}, {"op": "event_title", "new": "某市長回應議員質詢", "why": "標題改中性用字"}, "t")
    assert (before, after) == ("某市長回嗆議員", "某市長回應議員質詢") and r["event_title"] == after
    assert not correction and "只改用字" in note


def test_event_title_that_still_breaks_the_title_rule_is_refused():
    import pytest
    r = {"claims": [], "event_title": "舊標題"}
    with pytest.raises(ValueError):
        one(r, {}, {"op": "event_title", "new": "某議員收賄", "why": "測試原因"}, "t")
    with pytest.raises(ValueError):                    # same title again: nothing to change
        one(r, {}, {"op": "event_title", "new": "舊標題", "why": "測試原因"}, "t")
    assert r["event_title"] == "舊標題"


def test_link_key_points_a_statement_at_the_canonical_fact():
    r = {"statements": [{"id": "s1", "text": "青松市停課", "evidence": []}], "revisions": []}
    canon = {"k": {"text": "青松市停課爭議", "evidence": []}}
    before, after, note, correction = one(r, canon, {"op": "link_key", "sid": "s1", "key": "k", "why": "同一件事"}, "t")
    assert r["statements"][0]["key"] == "k" and note.startswith("寫法：事實陳述併入") and correction is False
    with pytest.raises(ValueError):
        one(r, canon, {"op": "link_key", "sid": "s1", "key": "k", "why": "測試原因"}, "t")
    with pytest.raises(ValueError):
        one(r, canon, {"op": "link_key", "sid": "s1", "key": "missing", "why": "測試原因"}, "t")


def test_drop_unchecked_removes_the_list_and_renumbers_statement_claims():
    r = {"claims": [{"text": "甲", "verdict": "正確"}, {"text": "未查證項目：遊行人數、攤位數", "verdict": "無法確認"},
                    {"text": "乙", "verdict": "錯誤"}],
         "statements": [{"id": "s1", "claims": [0, 1, 2]}, {"id": "s2", "claims": [2]}]}
    before, after, note, correction = one(r, {}, {"op": "drop_unchecked", "i": 1, "why": "移到摘要的本次未查"}, "t")
    assert [c["text"] for c in r["claims"]] == ["甲", "乙"]
    assert [s["claims"] for s in r["statements"]] == [[0, 1], [1]]
    assert before["text"].startswith("未查證項目") and after is None
    assert not correction and note.startswith("寫法：")


def test_drop_unchecked_refuses_a_real_claim_or_another_verdict():
    for c in ({"text": "甲", "verdict": "無法確認"}, {"text": "未查證項目：甲", "verdict": "證據不足"}):
        r = {"claims": [c], "statements": []}
        with pytest.raises(ValueError):
            one(r, {}, {"op": "drop_unchecked", "i": 0, "why": "測試原因"}, "t")
        assert r["claims"] == [c]


def test_drop_unchecked_refuses_when_a_statement_rests_on_that_claim_alone():
    r = {"claims": [{"text": "未查證項目：甲", "verdict": "無法確認"}], "statements": [{"id": "s1", "claims": [0]}]}
    with pytest.raises(ValueError):
        one(r, {}, {"op": "drop_unchecked", "i": 0, "why": "測試原因"}, "t")
    assert len(r["claims"]) == 1


def test_drop_unchecked_refuses_claim_references_it_cannot_renumber():
    r = {"claims": [{"text": "未查證項目：甲", "verdict": "無法確認"}, {"text": "乙", "verdict": "正確"}],
         "statements": [{"id": "s1", "claims": ["1"]}]}       # not an integer index: left for a person
    with pytest.raises(ValueError):
        one(r, {}, {"op": "drop_unchecked", "i": 0, "why": "測試原因"}, "t")
    assert len(r["claims"]) == 2


def test_drop_unchecked_refuses_when_a_later_unverified_claim_is_hidden(tmp_path, monkeypatch):
    from twmemokit.tools import report_edit
    hide = tmp_path / "public-hide.txt"
    hide.write_text("u:R1#2  # 個資\n", encoding="utf-8")   # claim 2 would become claim 1 and show
    monkeypatch.setattr(report_edit, "HIDE", hide)
    r = {"report_id": "R1", "claims": [{"text": "甲", "verdict": "正確"}, {"text": "未查證項目：乙", "verdict": "無法確認"},
                                       {"text": "丙", "verdict": "無法確認"}], "statements": []}
    with pytest.raises(ValueError):
        one(r, {}, {"op": "drop_unchecked", "i": 1, "why": "測試原因"}, "t")
    hide.write_text("u:R1#0  # 個資\n", encoding="utf-8")   # an earlier claim keeps its number
    one(r, {}, {"op": "drop_unchecked", "i": 1, "why": "測試原因"}, "t")
    assert len(r["claims"]) == 2


def test_event_title_writes_the_timeline_correction(tmp_path, monkeypatch):
    from twmemokit.tools import report_edit
    monkeypatch.setattr(report_edit, "TIMELINE", tmp_path)
    r = {"claims": [], "event_title": "某市長回嗆議員", "event_id": "青松-0007"}
    one(r, {}, {"op": "event_title", "new": "某市長回應議員質詢", "why": "測試原因"}, "2026-01-02T00:00:00")
    text = (tmp_path / "手動修正.md").read_text(encoding="utf-8")
    assert text.count("- title 青松-0007: 某市長回應議員質詢\n") == 1
    from twmemokit.timeline_corrections import load_corrections
    assert ("title", ["青松-0007", "某市長回應議員質詢"]) in load_corrections(tmp_path)
    r["event_title"] = "又一個標題"                        # the report changed back by hand: the same line is not written twice
    one(r, {}, {"op": "event_title", "new": "某市長回應議員質詢", "why": "測試原因"}, "2026-01-02T00:00:01")
    assert (tmp_path / "手動修正.md").read_text(encoding="utf-8").count("- title 青松-0007:") == 1


def test_event_title_without_an_event_id_writes_no_correction(tmp_path, monkeypatch):
    from twmemokit.tools import report_edit
    monkeypatch.setattr(report_edit, "TIMELINE", tmp_path)
    one({"claims": [], "event_title": "舊標題"}, {}, {"op": "event_title", "new": "新標題", "why": "測試原因"}, "t")
    assert not (tmp_path / "手動修正.md").exists()


def test_confidence_is_a_record_and_only_takes_the_schema_values():
    r = {"claims": [{"text": "x", "confidence": "中"}]}
    before, after, note, correction = one(r, {}, {"op": "confidence", "i": 0, "new": "低", "why": "只有一家媒體"}, "t")
    assert (before, after, r["claims"][0]["confidence"]) == ("中", "低", "低") and not correction and note.startswith("寫法：")
    for bad in ("低", "很低", 0.3):                         # no change, or not 高／中／低
        with pytest.raises(ValueError):
            one(r, {}, {"op": "confidence", "i": 0, "new": bad, "why": "測試原因"}, "t")


def test_trail_edits_a_search_trail_field_shown_on_the_page():
    r = {"claims": [{"text": "x", "missing": "沒有官方紀錄"}]}
    before, after, note, correction = one(r, {}, {"op": "trail", "i": 0, "field": "missing", "new": "沒有找到市府公告",
                                              "why": "寫明查了哪裡"}, "t")
    assert (before, after) == ("沒有官方紀錄", "沒有找到市府公告") and not correction and note.startswith("寫法：")
    one(r, {}, {"op": "trail", "i": 0, "field": "closest_finding", "new": "議會質詢紀錄", "why": "測試原因"}, "t")
    assert r["claims"][0]["closest_finding"] == "議會質詢紀錄"
    with pytest.raises(ValueError):                    # no change
        one(r, {}, {"op": "trail", "i": 0, "field": "missing", "new": "沒有找到市府公告", "why": "測試原因"}, "t")
    with pytest.raises(ValueError):                    # not a trail field (text and explanation have their own ops)
        one(r, {}, {"op": "trail", "i": 0, "field": "text", "new": "y", "why": "測試原因"}, "t")


def test_source_date_fills_an_empty_date_as_a_record():
    r = {"claims": [{"text": "x", "evidence": [{"url": "https://news.example/1", "date": ""},
                                                {"url": "https://news.example/2", "date": "2026-01-02"}]}]}
    before, after, note, correction = one(r, {}, {"op": "source_date", "i": 0, "url": "https://news.example/1",
                                              "date": "2026-03-04", "why": "依報導頁面"}, "t")
    assert r["claims"][0]["evidence"][0]["date"] == "2026-03-04" and not correction and note.startswith("寫法：來源補上日期")
    for url, date in (("https://news.example/2", "2026-05-06"),       # already dated: fix_evidence corrects a date
                      ("https://news.example/1", "2026/03/04")):      # filled now; and not a YYYY-MM-DD date anyway
        with pytest.raises(ValueError):
            one(r, {}, {"op": "source_date", "i": 0, "url": url, "date": date, "why": "測試原因"}, "t")
    from twmemokit.tools.edit_cap import record_only
    assert record_only(["source_date", "trail"])


def test_verdict_op_rejudges_one_claim_like_rejudge():
    r = {"summary": "正確：甲。", "verdict_tag": "正確", "color": "green", "checked_by": "ai-draft",
         "claims": [{"text": "x", "verdict": "正確", "explanation": "共 120 人", "search_log": ["示範日報 新橋"]}]}
    before, after, note, correction = one(r, {}, {"op": "verdict", "i": 0, "verdict": "部分錯誤", "explanation": "共 120 人，其中 3 人",
                                              "summary": ["正確：", "部分錯誤："], "why": "新判決"}, "2026-12-01T00:00:00")
    from twmemokit.factcheck import VERDICT_COLORS
    assert correction and note == "改判：正確 → 部分錯誤（新判決）"
    assert r["claims"][0]["verdict"] == "部分錯誤" and r["claims"][0]["explanation"] == "共 120 人，其中 3 人"
    assert r["verdict_tag"] == "部分錯誤" and r["color"] == VERDICT_COLORS["部分錯誤"]
    assert r["revisions"][-1]["change"] == "改判：總判定 正確 → 部分錯誤（新判決）"
    assert before["verdict"] == "正確" and after["verdict"] == "部分錯誤"


def test_verdict_op_refuses_what_rejudge_refuses():
    r = {"summary": "正確：甲。", "claims": [{"text": "x", "verdict": "正確", "explanation": "共 120 人"}]}
    for e in ({"verdict": "很對"}, {"verdict": "錯誤", "explanation": "人數不明"}, {"verdict": "錯誤", "summary": ["沒有這句", "y"]}):
        with pytest.raises(ValueError):
            one(r, {}, {"op": "verdict", "i": 0, "why": "測試原因", **e}, "t")
    assert r["claims"][0] == {"text": "x", "verdict": "正確", "explanation": "共 120 人"} and "revisions" not in r


def _report_files(tmp_path, monkeypatch, n_runs: int):
    import json
    from twmemokit.tools import edit_cap, rejudge, report_edit
    d = tmp_path / "factchecks"
    d.mkdir()
    monkeypatch.setattr(report_edit, "FC", d)
    monkeypatch.setattr(report_edit, "CANON", tmp_path / "facts.json")
    monkeypatch.setattr(report_edit, "LOG", tmp_path / "rewrites" / "report-edits.jsonl")
    monkeypatch.setattr(rejudge, "LOG", tmp_path / "rewrites" / "rejudge.jsonl")
    monkeypatch.setattr(edit_cap, "APPROVALS", tmp_path / "rewrites" / "edit-approvals.jsonl")
    r = {"report_id": "R1", "summary": "正確：甲。", "verdict_tag": "正確", "checked_by": "human-confirmed",
         "claims": [{"text": "x", "verdict": "正確", "explanation": "a", "confidence": "中"}],
         "revisions": [{"date": f"2026-11-0{k + 1}T00:00:00", "change": "x"} for k in range(n_runs)]}
    (d / "R1.json").write_text(json.dumps(r, ensure_ascii=False), encoding="utf-8")
    return d / "R1.json"


def _run(tmp_path, edits):
    import json
    from twmemokit.tools import report_edit
    p = tmp_path / "edits.json"
    p.write_text(json.dumps(edits, ensure_ascii=False), encoding="utf-8")
    report_edit.apply(str(p))


def test_a_record_only_run_is_allowed_at_the_cap_and_not_counted(tmp_path, monkeypatch):
    import json
    from twmemokit.tools import edit_cap
    f = _report_files(tmp_path, monkeypatch, edit_cap.CAP)
    _run(tmp_path, [{"op": "search_summary", "rid": "R1", "i": 0, "new": "查了甲", "why": "測試原因"},
                    {"op": "confidence", "rid": "R1", "i": 0, "new": "低", "why": "測試原因"},
                    {"op": "trail", "rid": "R1", "i": 0, "field": "missing", "new": "沒有公告", "why": "測試原因"}])
    r = json.loads(f.read_text(encoding="utf-8"))
    assert r["claims"][0]["search_summary"] == "查了甲" and r["claims"][0]["confidence"] == "低"
    assert all(v.get("record") for v in r["revisions"][edit_cap.CAP:]) and len(r["revisions"]) == edit_cap.CAP + 3
    assert edit_cap.runs(r) == edit_cap.CAP and r["checked_by"] == "human-confirmed"
    assert len((tmp_path / "rewrites" / "report-edits.jsonl").read_text(encoding="utf-8").splitlines()) == 3   # still logged
    _run(tmp_path, [{"op": "explanation", "rid": "R1", "i": 0, "new": "b", "why": "測試原因"}])       # anything else: refused
    assert json.loads(f.read_text(encoding="utf-8"))["claims"][0]["explanation"] == "a"


def test_a_fix_round_with_text_and_verdict_is_one_run(tmp_path, monkeypatch):
    import json
    from twmemokit.tools import edit_cap
    f = _report_files(tmp_path, monkeypatch, 1)
    _run(tmp_path, [{"op": "search_summary", "rid": "R1", "i": 0, "new": "查了甲", "why": "測試原因"},
                    {"op": "summary", "rid": "R1", "old": "甲", "new": "乙", "why": "測試原因"},
                    {"op": "verdict", "rid": "R1", "i": 0, "verdict": "部分錯誤", "explanation": "b", "why": "新資料",
                     "summary": ["正確：", "部分錯誤："]}])
    r = json.loads(f.read_text(encoding="utf-8"))
    assert r["claims"][0]["verdict"] == "部分錯誤" and r["summary"] == "部分錯誤：乙。"
    assert edit_cap.runs(r) == 2 and r["checked_by"] == "ai-draft"
    log = [json.loads(x) for x in (tmp_path / "rewrites" / "rejudge.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [(x["rid"], x["i"], x["before"]["verdict"], x["after"]["verdict"]) for x in log] == [("R1", 0, "正確", "部分錯誤")]


def test_rejudge_still_works_on_its_own(tmp_path, monkeypatch):
    import json
    from twmemokit.tools import rejudge
    f = _report_files(tmp_path, monkeypatch, 0)
    monkeypatch.setattr(rejudge, "FC", f.parent)
    p = tmp_path / "rj.json"
    p.write_text(json.dumps([{"rid": "R1", "i": 0, "verdict": "部分錯誤", "why": "測試原因", "summary": ["正確：", "部分錯誤："],
                              "search_summary": "查示範市議會議事錄：預算三讀版本"}],
                            ensure_ascii=False), encoding="utf-8")
    rejudge.apply(str(p))
    r = json.loads(f.read_text(encoding="utf-8"))
    assert r["claims"][0]["verdict"] == "部分錯誤" and r["verdict_tag"] == "部分錯誤" and r["checked_by"] == "ai-draft"
    assert [v["change"] for v in r["revisions"]] == ["改判：總判定 正確 → 部分錯誤（測試原因）", "改判：正確 → 部分錯誤（測試原因）", "撤回人工確認：確認後又修改內容"]


def test_a_verdict_change_needs_a_search_record():
    claim = {"text": "示範市去年新增 3 座公園", "verdict": "大致屬實", "explanation": "據報導新增 3 座"}
    r = {"claims": [dict(claim)], "summary": "大致屬實：示範市新增 3 座公園"}
    with pytest.raises(ValueError, match="沒有查詢紀錄"):
        one(r, {}, {"op": "verdict", "i": 0, "verdict": "證據不足", "why": "查無公告"}, "t")
    assert r["claims"][0] == claim
    one(r, {}, {"op": "verdict", "i": 0, "verdict": "證據不足", "why": "查無公告",
                "search_summary": "示範市政府公報 2026 年：查無公園啟用公告"}, "t")
    assert r["claims"][0]["search_summary"] == "示範市政府公報 2026 年：查無公園啟用公告"
    for rec in ({"search_summary": "示範日報"}, {"search_log": ["示範市 公園"]}, {"official_search": {"where": "示範地院"}}):
        r = {"claims": [{**claim, **rec}], "summary": "大致屬實：示範市新增 3 座公園"}
        one(r, {}, {"op": "verdict", "i": 0, "verdict": "證據不足", "why": "查無公告"}, "t")
        assert r["claims"][0]["verdict"] == "證據不足"


def test_a_verdict_op_to_the_same_verdict_is_refused():
    r = {"claims": [{"text": "甲市去年新增 3 座公園", "verdict": "大致屬實", "explanation": "據報導新增 3 座"}],
         "summary": "大致屬實：甲市新增 3 座公園"}
    with pytest.raises(ValueError):             # a second run must not log 「改判：大致屬實 → 大致屬實」
        one(r, {}, {"op": "verdict", "i": 0, "verdict": "大致屬實", "why": "測試原因"}, "t")


def test_differ_splits_an_item_into_its_two_columns_and_drops_a_repeat():
    r = {"claims": [], "statements": [{"id": "s1", "text": "示範市", "differs": [
        {"post": "Dx1aBcDeFgH", "fact": "示範市蓋了 3 座橋 → 示範市蓋了 2 座橋"}, {"post": "蓋了 3 座橋", "fact": "蓋了 2 座橋"}]}]}
    with pytest.raises(ValueError, match="numbers missing"):
        one(r, {}, {"op": "differ", "sid": "s1", "i": 0, "post": "示範市蓋橋", "fact": "示範市蓋了 2 座橋", "why": "格式"}, "t")
    _, after, note, correction = one(r, {}, {"op": "differ", "sid": "s1", "i": 0, "post": "示範市蓋了 3 座橋",
                                             "fact": "示範市蓋了 2 座橋", "why": "格式"}, "t")
    assert after == {"post": "示範市蓋了 3 座橋", "fact": "示範市蓋了 2 座橋"} and not correction and "只改格式" in note
    one(r, {}, {"op": "differ", "sid": "s1", "i": 1, "drop": True, "why": "與上一項相同"}, "t")
    assert r["statements"][0]["differs"] == [{"post": "示範市蓋了 3 座橋", "fact": "示範市蓋了 2 座橋"}]


def test_add_claim_keeps_the_search_trail_of_an_unverified_claim():
    r = {"claims": []}
    one(r, {}, {"op": "add_claim", "verdict": "證據不足", "text": "示範市長說謊", "explanation": "查無紀錄。",
                "search_summary": "查過：示範日報", "missing": "示範市政府的會議紀錄", "why": "拆出主張"}, "t")
    assert r["claims"][0]["search_summary"] == "查過：示範日報" and r["claims"][0]["missing"] == "示範市政府的會議紀錄"


def test_revision_note_rewords_one_note_and_keeps_numbers():
    r = {"claims": [], "revisions": [{"date": "t0", "change": "s3：依政策庫更正第 17 條修法階段"}]}
    one(r, {}, {"op": "revision_note", "old": "依政策庫更正", "new": "依立法院議事紀錄更正", "why": "內部資料名稱"}, "t")
    assert r["revisions"][0]["change"] == "s3：依立法院議事紀錄更正第 17 條修法階段"
    for bad in ({"old": "第 17 條", "new": "第 18 條"}, {"old": "不存在", "new": "x"}):
        with pytest.raises(ValueError):
            one(r, {}, {"op": "revision_note", **bad, "why": "測試原因"}, "t")


def test_a_statement_can_drop_a_source_and_fix_its_date():
    r = {"claims": [], "statements": [{"id": "s1", "date": "2025", "evidence": ["https://news.example/1", "https://news.example/2"]}]}
    one(r, {}, {"op": "fact_drop_evidence", "sid": "s1", "url": "https://news.example/2", "why": "另一件事的報導"}, "t")
    assert r["statements"][0]["evidence"] == ["https://news.example/1"]
    before, after, note, correction = one(r, {}, {"op": "fact_date", "sid": "s1", "date": "2025-08-25", "why": "一審宣判日"}, "t")
    assert (before, after, r["statements"][0]["date"]) == ("2025", "2025-08-25", "2025-08-25") and correction
    with pytest.raises(ValueError):
        one(r, {}, {"op": "fact_date", "sid": "s1", "date": "2025/08/25", "why": "測試原因"}, "t")


def test_a_perspective_is_corrected_to_what_its_source_says():
    r = {"claims": [], "perspectives": [{"who": "示範律師", "says": "稱是意外，「鐵鎚」只是外號。", "source": "https://news.example/3"}]}
    before, after, note, correction = one(r, {}, {"op": "perspective", "i": 0, "new": "稱是意外。", "why": "來源沒有說外號"}, "t")
    assert r["perspectives"][0]["says"] == "稱是意外。" and correction and note.startswith("更正說明")
    with pytest.raises(ValueError):
        one(r, {}, {"op": "perspective", "i": 0, "new": "稱是意外。", "why": "測試原因"}, "t")


def test_drop_subject_removes_a_name_the_sources_dont_carry():
    r = {"claims": [{"subjects": [{"name": "示範甲", "role": "被提及"}, {"name": "示範乙", "role": "被提及"}]}],
         "statements": [{"id": "s1", "actors": ["示範甲", "示範乙"]}]}
    one(r, {}, {"op": "drop_subject", "i": 0, "name": "示範乙", "why": "來源沒有他"}, "t")
    one(r, {}, {"op": "drop_subject", "sid": "s1", "name": "示範乙", "why": "來源沒有他"}, "t")
    assert r["claims"][0]["subjects"] == [{"name": "示範甲", "role": "被提及"}] and r["statements"][0]["actors"] == ["示範甲"]
    with pytest.raises(ValueError):
        one(r, {}, {"op": "drop_subject", "sid": "s1", "name": "示範乙", "why": "測試原因"}, "t")


def test_stmt_claims_unlinks_a_claim_the_statement_says_nothing_about():
    r = {"claims": [{"text": "示範市修了甲法"}, {"text": "示範市修了乙法"}], "statements": [{"id": "s1", "text": "甲法修正", "claims": [0, 1]}]}
    before, after, note, correction = one(r, {}, {"op": "stmt_claims", "sid": "s1", "claims": [0], "why": "乙法與這則事實無關"}, "t")
    assert (before, after, correction) == ([0, 1], [0], False) and r["statements"][0]["claims"] == [0]
    for bad in ([0], [], [2], [True], "0"):
        with pytest.raises(ValueError):
            one(r, {}, {"op": "stmt_claims", "sid": "s1", "claims": bad, "why": "測試原因"}, "t")


def test_key_date_fixes_a_source_pointing_at_another_post():
    r = {"claims": [], "key_dates": [{"date": "2025-01-02", "event": "貼文發布", "source_url": "https://example.com/other"}]}
    before, after, note, correction = one(r, {}, {"op": "key_date", "j": 0, "set": {"source_url": "https://example.com/this"},
                                              "why": "連到另一則貼文"}, "t")
    assert r["key_dates"][0]["source_url"] == "https://example.com/this" and correction and "關鍵日期" in note
    for bad in ({"j": 0, "set": {"source_url": "https://example.com/this"}}, {"j": 3, "set": {"date": "2025"}},
                {"j": 0, "set": {"date": "1/2"}}, {"j": 0, "set": {"who": "x"}}):
        with pytest.raises(ValueError):
            one(r, {}, {"op": "key_date", **bad, "why": "測試原因"}, "t")


def test_key_dates_can_be_added_and_dropped_on_a_claim_or_the_report():
    r = {"claims": [{"text": "示範市停辦活動"}], "key_dates": [{"date": "2025-01-02", "event": "別件事", "source_url": ""}]}
    one(r, {}, {"op": "add_key_date", "i": 0, "date": "2025-03", "event": "示範市宣布停辦", "source_url": "https://example.com/a",
                "why": "主張沒有關鍵日期"}, "t")
    assert r["claims"][0]["key_dates"] == [{"date": "2025-03", "event": "示範市宣布停辦", "source_url": "https://example.com/a"}]
    one(r, {}, {"op": "key_date", "i": 0, "j": 0, "set": {"date": "2025-03-04"}, "why": "查到日期"}, "t")
    assert r["claims"][0]["key_dates"][0]["date"] == "2025-03-04"
    before, after, note, correction = one(r, {}, {"op": "drop_key_date", "j": 0, "why": "說的是別件事"}, "t")
    assert r["key_dates"] == [] and before["event"] == "別件事" and correction
    for bad in ({"op": "add_key_date", "date": "3/4", "event": "x"}, {"op": "add_key_date", "date": "2025", "event": ""},
                {"op": "drop_key_date", "j": 5}):
        with pytest.raises(ValueError):
            one(r, {}, {**bad, "why": "測試原因"}, "t")


def test_an_added_key_date_goes_in_date_order():
    r = {"claims": [], "key_dates": [{"date": "2025-01-02", "event": "甲", "source_url": ""},
                                     {"date": "2026-01-06", "event": "丙", "source_url": ""},
                                     {"date": "日期不明", "event": "丁", "source_url": ""}]}
    one(r, {}, {"op": "add_key_date", "date": "2025-10-23", "event": "乙", "why": "漏了這天"}, "t")
    one(r, {}, {"op": "add_key_date", "date": "日期不明", "event": "戊", "why": "漏了這件"}, "t")
    assert [d["event"] for d in r["key_dates"]] == ["甲", "乙", "丙", "丁", "戊"]


def test_drop_perspective_takes_the_name_off_with_the_words():
    r = {"claims": [], "perspectives": [{"who": "王小明", "says": "來源沒有的話"}, {"who": "示範市府", "says": "有來源"}]}
    before, after, note, correction = one(r, {}, {"op": "drop_perspective", "i": 0, "why": "來源沒有這句話"}, "t")
    assert [p["who"] for p in r["perspectives"]] == ["示範市府"] and "王小明" in note and correction
    with pytest.raises(ValueError):
        one(r, {}, {"op": "drop_perspective", "i": 4, "why": "測試原因"}, "t")


def test_drop_subject_on_a_canonical_fact():
    canon = {"demo-case": {"text": "示範幼兒園案", "actors": ["示範市府", "某某幼兒園"]}}
    one({"claims": []}, canon, {"op": "drop_subject", "key": "demo-case", "name": "某某幼兒園", "why": "§9 被害人就讀的學校"}, "t")
    assert canon["demo-case"]["actors"] == ["示範市府"]
