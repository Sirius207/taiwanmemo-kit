import json

import pytest

from twmemokit.tools import edit_cap, merge_reports


def _keep() -> dict:
    return {
        "report_id": "g-keep", "summary": "無法確認：清單抽查 2 項", "verdict_tag": "無法確認", "checked_by": "human-confirmed",
        "post_ids": ["P1", "P2"],
        "posts": [{"post_id": "P1", "author": "example_a"}, {"post_id": "P2", "author": "example_a"}],
        "post_verdicts": {"P1": {"verdict_tag": "大致屬實", "note": "keep note"}},
        "claims": [{"text": "王小明說過甲", "verdict": "大致屬實", "evidence": []},
                   {"text": "李小華提案乙", "verdict": "正確", "evidence": []}],
        "statements": [{"id": "s1", "text": "王小明說過甲。", "claims": [0], "evidence": ["https://a"]},
                       {"id": "s2", "key": "policy:example-bill", "text": "", "claims": [1], "evidence": ["https://b"]}],
        "searches": ["王小明 甲"], "fetches": [{"url": "https://a", "ok": True, "error": None}],
        "revisions": [],
    }


def _drop() -> dict:
    return {
        "report_id": "g-drop", "summary": "缺乏脈絡：另一份", "verdict_tag": "缺乏脈絡",
        "post_ids": ["P2", "P3"],
        "posts": [{"post_id": "P2", "author": "example_a"}, {"post_id": "P3", "author": "example_b"}],
        "post_verdicts": {"P1": {"verdict_tag": "錯誤", "note": "drop note"}, "P3": {"verdict_tag": "證據不足", "note": "p3"}},
        "claims": [{"text": "陳大同稱丙", "verdict": "證據不足", "evidence": []},
                   {"text": "李小華提案乙", "verdict": "正確", "evidence": []},
                   {"text": "張美玲說丁", "verdict": "缺乏脈絡", "evidence": []}],
        "statements": [{"id": "s1", "text": "陳大同稱丙。", "claims": [0, 2], "evidence": ["https://c"]},
                       {"id": "s2", "key": "policy:example-bill", "text": "", "claims": [1], "evidence": ["https://b", "https://d"]}],
        "searches": ["王小明 甲", "陳大同 丙"],
        "fetches": [{"url": "https://a", "ok": True, "error": None}, {"url": "https://c", "ok": True, "error": None}],
        "revisions": [{"date": "2026-11-01T00:00:00", "change": "x"}],
    }


@pytest.fixture
def fc(tmp_path, monkeypatch):
    d = tmp_path / "factchecks"
    d.mkdir()
    monkeypatch.setattr(merge_reports, "FC", d)
    monkeypatch.setattr(merge_reports, "LOG", tmp_path / "rewrites" / "merges.jsonl")
    monkeypatch.setattr(edit_cap, "APPROVALS", tmp_path / "rewrites" / "edit-approvals.jsonl")
    (d / "g-keep.json").write_text(json.dumps(_keep(), ensure_ascii=False), encoding="utf-8")
    (d / "g-drop.json").write_text(json.dumps(_drop(), ensure_ascii=False), encoding="utf-8")
    return d


def test_merge_moves_posts_claims_and_statements_into_keep():
    k, d = _keep(), _drop()
    out = merge_reports.merge(k, d, "同一份清單", "2026-12-07T10:00:00")
    assert k["post_ids"] == ["P1", "P2", "P3"]
    assert [p["post_id"] for p in k["posts"]] == ["P1", "P2", "P3"]
    assert k["post_verdicts"]["P1"]["note"] == "keep note"           # KEEP's own verdict wins
    assert k["post_verdicts"]["P3"]["note"] == "p3"
    assert [c["text"] for c in k["claims"]] == ["王小明說過甲", "李小華提案乙", "陳大同稱丙", "張美玲說丁"]
    assert out["claims"] == {0: 2, 1: 1, 2: 3}                       # same text → KEEP's claim; others appended
    moved = k["statements"][2]
    assert moved["claims"] == [2, 3] and moved["id"] == "s3"         # renumbered, ids don't clash
    assert out["statements"] == {"s1": "s3"}
    bill = k["statements"][1]                                         # same key: one statement
    assert len(k["statements"]) == 3
    assert bill["evidence"] == ["https://b", "https://d"] and bill["claims"] == [1]
    assert k["searches"] == ["王小明 甲", "陳大同 丙"]
    assert [f["url"] for f in k["fetches"]] == ["https://a", "https://c"]
    assert k["summary"] == "無法確認：清單抽查 2 項" and k["verdict_tag"] == "無法確認"


def test_merge_is_a_wording_note_and_withdraws_nothing():
    k = _keep()
    merge_reports.merge(k, _drop(), "同一份清單", "2026-12-07T10:00:00")
    assert k["revisions"] == [{"date": "2026-12-07T10:00:00", "change": "寫法：合併同一事件的另一份查核報告（同一份清單）"}]
    assert k["checked_by"] == "human-confirmed"


def test_run_moves_drop_to_superseded_and_logs(fc):
    merge_reports.run("g-keep", "g-drop", "同一份清單")
    assert not (fc / "g-drop.json").exists()
    assert json.loads((fc / "superseded" / "g-drop.json").read_text(encoding="utf-8"))["report_id"] == "g-drop"
    k = json.loads((fc / "g-keep.json").read_text(encoding="utf-8"))
    assert "P3" in k["post_ids"] and len(k["revisions"]) == 1
    log = [json.loads(x) for x in merge_reports.LOG.read_text(encoding="utf-8").splitlines()]
    assert log[0]["keep"] == "g-keep" and log[0]["drop"] == "g-drop" and log[0]["why"] == "同一份清單"
    assert log[0]["before"]["keep"]["claims"] == 2 and log[0]["after"]["claims"] == 4


@pytest.mark.parametrize("keep,drop", [("g-keep", "g-keep"), ("g-keep", "g-none"), ("g-none", "g-drop")])
def test_run_refuses_same_or_missing_reports(fc, keep, drop):
    with pytest.raises(SystemExit):
        merge_reports.run(keep, drop, "w")
    assert (fc / "g-drop.json").exists() and not (fc / "superseded").exists()


def test_run_counts_as_one_edit_on_keep(fc):
    k = _keep()
    k["revisions"] = [{"date": f"2026-11-{n:02d}T00:00:00", "change": "x"} for n in range(1, edit_cap.CAP + 1)]
    (fc / "g-keep.json").write_text(json.dumps(k, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(SystemExit):
        merge_reports.run("g-keep", "g-drop", "w")
    assert (fc / "g-drop.json").exists()
    edit_cap.approve("g-keep", 1)
    merge_reports.run("g-keep", "g-drop", "w")
    assert (fc / "superseded" / "g-drop.json").exists()


def test_claims_and_statements_named_the_same_are_merged_into_keep():
    k, d = _keep(), _drop()
    d["statements"].append({"id": "s3", "text": "王小明說過甲。", "claims": [2], "evidence": ["https://e"]})   # word for word
    out = merge_reports.merge(k, d, "w", "t", same_claims={2: 0}, same_statements={"s1": "s1"})
    assert [c["text"] for c in k["claims"]] == ["王小明說過甲", "李小華提案乙", "陳大同稱丙"]
    assert out["claims"] == {0: 2, 1: 1, 2: 0} and out["same_claims"] == [1, 2]
    s1 = k["statements"][0]
    assert s1["text"] == "王小明說過甲。"                                 # KEEP's wording stays
    assert s1["claims"] == [0, 2] and s1["evidence"] == ["https://a", "https://c", "https://e"]
    assert len(k["statements"]) == 2 and out["statements"] == {"s1": "s1", "s3": "s1"}


def test_same_mapping_to_a_missing_claim_or_statement_is_refused():
    with pytest.raises(ValueError):
        merge_reports.merge(_keep(), _drop(), "w", "t", same_claims={2: 9})
    with pytest.raises(ValueError):
        merge_reports.merge(_keep(), _drop(), "w", "t", same_statements={"s1": "s9"})


def test_a_why_naming_a_report_id_is_refused(fc):
    with pytest.raises(SystemExit):                 # the revision note is public (更正紀錄): no report or post ids
        merge_reports.run("g-keep", "g-drop", "併入 g-drop")
    assert (fc / "g-drop.json").exists()
