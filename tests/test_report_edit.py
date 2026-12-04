import pytest

from twmemokit.tools.report_edit import one


def test_statement_fact_text_can_attach_a_source():
    r = {"claims": [], "statements": [{"id": "s1", "text": "據自由時報報導，舊", "evidence": ["https://a"]}]}
    before, after, note, correction = one(r, {}, {"op": "fact_text", "sid": "s1", "new": "依移民署統計，新",
                                              "add_evidence": ["https://b", "https://a"], "why": "改依原始統計"}, "2026-10-27T00:00:00")
    assert r["statements"][0]["evidence"] == ["https://a", "https://b"]
    assert (before, after, correction) == ("據自由時報報導，舊", "依移民署統計，新", True)


def test_a_second_run_of_the_same_edit_is_refused():
    import pytest
    r = {"claims": [{"text": "x", "explanation": "a", "evidence": [{"url": "u", "date": ""}]}], "post_verdicts": {}}
    fix = {"op": "fix_evidence", "i": 0, "url": "u", "set": {"date": "2025-01-01"}, "why": "w"}
    pv = {"op": "post_verdict", "pid": "P", "verdict": "正確", "note": "n", "why": "w"}
    ex = {"op": "explanation", "i": 0, "new": "b", "why": "w"}
    for e in (fix, pv, ex):
        one(r, {}, e, "2026-10-27T00:00:00")
        with pytest.raises(ValueError):
            one(r, {}, e, "2026-10-27T00:00:01")


def test_search_summary_is_recorded_as_a_record_not_a_correction():
    r = {"claims": [{"text": "x", "search_summary": "未另行搜尋"}]}
    _, after, note, correction = one(r, {}, {"op": "search_summary", "i": 0, "new": "2026-10-27 WebSearch：x（沒有找到）", "why": "w"}, "t")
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
        one(r, {}, {"op": "event_title", "new": "某議員收賄", "why": "w"}, "t")
    with pytest.raises(ValueError):                    # same title again: nothing to change
        one(r, {}, {"op": "event_title", "new": "舊標題", "why": "w"}, "t")
    assert r["event_title"] == "舊標題"


def test_link_key_points_a_statement_at_the_canonical_fact():
    r = {"statements": [{"id": "s1", "text": "青松市停課", "evidence": []}], "revisions": []}
    canon = {"k": {"text": "青松市停課爭議", "evidence": []}}
    before, after, note, correction = one(r, canon, {"op": "link_key", "sid": "s1", "key": "k", "why": "同一件事"}, "t")
    assert r["statements"][0]["key"] == "k" and note.startswith("寫法：事實陳述併入") and correction is False
    with pytest.raises(ValueError):
        one(r, canon, {"op": "link_key", "sid": "s1", "key": "k", "why": "x"}, "t")
    with pytest.raises(ValueError):
        one(r, canon, {"op": "link_key", "sid": "s1", "key": "missing", "why": "x"}, "t")
