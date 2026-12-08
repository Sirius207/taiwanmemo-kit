import json

from twmemokit import fact_match as fm


def _unit(uid, text, date="2026-01-05", actors=(), ev=()):
    return fm.make_unit(uid, {"text": text, "date": date, "actors": list(actors), "evidence": list(ev)})


def test_the_same_matter_from_two_reports_is_a_pair():
    a = _unit("R1#s1", "示範市議會 2026-01-05 三讀示範條例，限制夜間施工噪音", ev=["https://news.example/1"])
    b = _unit("R2#s1", "示範市議會 2026-01-05 三讀通過示範條例，夜間施工噪音受限", ev=["https://news.example/1"])
    assert fm.pair_reason(a, b) is not None


def test_different_days_without_a_shared_source_are_different_matters():
    a = _unit("R1#s1", "示範市 2026-01-05 夜間偵獲示範機 30 架次", date="2026-01-05")
    b = _unit("R2#s1", "示範市 2026-01-20 夜間偵獲示範機 30 架次", date="2026-01-20")
    assert fm.conflict(a, b) == "日期不同" and fm.pair_reason(a, b) is None


def test_different_places_are_different_matters():
    if not fm.PLACE:
        return
    p1, p2 = fm._PLACES[0], fm._PLACES[-1]
    a = _unit("R1#s1", f"{p1}市長選舉投票率 72%，甲當選")
    b = _unit("R2#s1", f"{p2}市長選舉投票率 72%，乙當選")
    assert fm.conflict(a, b) == "地點不同"


def test_a_decision_holds_after_a_statement_is_linked_to_a_key(tmp_path):
    fc = tmp_path / "factchecks"
    fc.mkdir()
    text = "示範市議會 2026-01-05 三讀示範條例，限制夜間施工噪音"
    for rid in ("R1", "R2"):
        (fc / f"{rid}.json").write_text(json.dumps({"report_id": rid, "statements": [
            {"id": "s1", "text": text, "date": "2026-01-05", "evidence": ["https://news.example/1"]}]}), encoding="utf-8")
    units = fm.load_units(fc, tmp_path / "facts.json")
    assert fm.candidate_pairs(units, decisions=[])
    assert not fm.candidate_pairs(units, decisions=[{"a": "R1#s1", "b": "R2#s1"}])
    (tmp_path / "facts.json").write_text(json.dumps({"demo-key": {"text": text, "date": "2026-01-05"}}), encoding="utf-8")
    r1 = json.loads((fc / "R1.json").read_text())
    r1["statements"][0]["key"] = "demo-key"
    (fc / "R1.json").write_text(json.dumps(r1), encoding="utf-8")
    units = fm.load_units(fc, tmp_path / "facts.json")
    assert not fm.candidate_pairs(units, decisions=[{"a": "R1#s1", "b": "R2#s1"}])   # R1#s1 is now an alias of demo-key


def test_matches_for_a_new_statement():
    units = {"k": _unit("k", "示範市議會 2026-01-05 三讀示範條例，限制夜間施工噪音", ev=["https://news.example/1"])}
    got = fm.matches_for({"text": "示範市議會 2026-01-05 三讀通過示範條例，夜間施工噪音受限", "date": "2026-01-05",
                          "evidence": ["https://news.example/1"]}, units, decisions=[])
    assert got and got[0][0] == "k"


def test_near_duplicate_points_need_the_same_numbers():
    have = [{"date": "2026-08-26", "text": "示範掩埋場堆置量增至約 47.6 萬噸。"}]
    assert fm.near_duplicate_point({"date": "2026-08-26", "text": "堆置量增至 47.6 萬噸（據示範日報）。"}, have)
    assert not fm.near_duplicate_point({"date": "2026-03", "text": "堆置量增至 45 萬噸（據示範日報）。"}, have)
    assert not fm.near_duplicate_point({"date": "2026-09-01", "text": "示範掩埋場堆置量增至約 47.6 萬噸。"}, have)


def test_a_new_statement_that_repeats_a_fact_is_refused_unless_linked_or_explained(tmp_path):
    import pytest
    from twmemokit.report_io import LintRefused, refuse_duplicates
    units = {"k": fm.make_unit("k", {"text": "示範市議會 2026-01-05 三讀示範條例，限制夜間施工噪音", "date": "2026-01-05",
                                      "evidence": ["https://news.example/1"]})}
    s = {"id": "s1", "text": "示範市議會 2026-01-05 三讀通過示範條例，夜間施工噪音受限", "date": "2026-01-05",
         "evidence": ["https://news.example/1"]}
    with pytest.raises(LintRefused, match="可能和既有事實重複"):
        refuse_duplicates({"report_id": "R9", "statements": [s]}, units)
    refuse_duplicates({"report_id": "R9", "statements": [{**s, "key": "k"}]}, units)
    refuse_duplicates({"report_id": "R9", "statements": [{**s, "new_matter": "同名條例的另一次修正"}]}, units)
