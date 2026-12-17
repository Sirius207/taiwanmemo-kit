import pytest

from twmemokit.tools import edit_cap


def _report(n: int) -> dict:
    return {"revisions": [{"date": f"2026-10-29T00:0{k}:00", "change": "x"} for k in range(n)]
                         + [{"date": "2026-10-20T00:00:00", "change": "before the cap"}, {"date": "2026-10-29", "change": "fact day"}]}


def _runs(n: int) -> list[dict]:
    return [{"date": f"2026-10-29T00:{k:02d}:00", "change": "x"} for k in range(n)]


def test_the_run_after_the_cap_needs_approval(tmp_path, monkeypatch):
    monkeypatch.setattr(edit_cap, "APPROVALS", tmp_path / "a.jsonl")
    assert edit_cap.CAP == 12
    edit_cap.check("R", {"revisions": _runs(11)})
    with pytest.raises(edit_cap.CapReached):
        edit_cap.check("R", {"revisions": _runs(12)})
    edit_cap.approve("R", 2)                                # approvals add up
    edit_cap.approve("R", 1)
    edit_cap.check("R", {"revisions": _runs(14)})
    with pytest.raises(edit_cap.CapReached):
        edit_cap.check("R", {"revisions": _runs(15)})


def test_the_run_in_progress_is_not_counted():
    r = _report(5)
    edit_cap.check("R", r, now="2026-10-29T00:04:00")      # several edits in one run share a timestamp


def test_record_only_runs_are_not_counted():
    rec = [{"date": f"2026-10-30T00:{k:02d}:00", "change": "寫法：查詢紀錄（w，只改紀錄）", "record": True} for k in range(4)]
    assert edit_cap.runs({"revisions": _runs(2) + rec}) == 2
    mixed = [{"date": "2026-10-31T00:00:00", "change": "更正說明（w）"},
             {"date": "2026-10-31T00:00:00", "change": "寫法：查詢紀錄（w，只改紀錄）", "record": True}]
    assert edit_cap.runs({"revisions": mixed}) == 1        # a run mixing records with other edits counts once


def test_record_notes_written_before_the_flag_are_recognised():
    old = [{"date": "2026-11-01T00:00:00", "change": "寫法：查詢紀錄（補查詢，只改紀錄）"},
           {"date": "2026-11-01T00:01:00", "change": "寫法：查核紀錄（只有一家媒體，只改紀錄）"},
           {"date": "2026-11-01T00:02:00", "change": "§3.5 官方來源查詢紀錄：查無"},
           {"date": "2026-11-01T00:03:00", "change": "寫法：主張不列在沒說這句話的貼文（w，只改配對）"}]
    assert edit_cap.runs({"revisions": old}) == 1


def test_a_round_approves_every_report_in_the_file(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(edit_cap, "APPROVALS", tmp_path / "a.jsonl")
    ids = tmp_path / "ids.txt"
    ids.write_text("R1\n\n# a comment\nR2.json\nR1\n", encoding="utf-8")
    edit_cap.main(["approve", "--round", "panel-1", "--file", str(ids)])
    assert edit_cap.allowed("R1") == edit_cap.allowed("R2") == edit_cap.CAP + 3 and edit_cap.allowed("R3") == edit_cap.CAP
    out = capsys.readouterr().out.strip().splitlines()
    assert out == ["panel-1: 2 reports, 3 more edits each"]
    import json
    rows = [json.loads(x) for x in (tmp_path / "a.jsonl").read_text(encoding="utf-8").splitlines()]
    assert {(x["rid"], x["extra"], x["round"]) for x in rows} == {("R1", 3, "panel-1"), ("R2", 3, "panel-1")}
    edit_cap.main(["approve", "--round", "panel-2", "--file", str(ids), "1"])
    assert edit_cap.allowed("R1") == edit_cap.CAP + 4


def test_approve_one_report_is_unchanged(tmp_path, monkeypatch):
    monkeypatch.setattr(edit_cap, "APPROVALS", tmp_path / "a.jsonl")
    edit_cap.main(["approve", "R9"])
    assert edit_cap.allowed("R9") == 2 * edit_cap.CAP


def test_recording_a_search_is_allowed_at_the_cap_and_not_counted(tmp_path, monkeypatch):
    import json
    from twmemokit.tools import judicial_a
    monkeypatch.setattr(edit_cap, "APPROVALS", tmp_path / "a.jsonl")
    monkeypatch.setattr(judicial_a, "FC", tmp_path)
    r = {"report_id": "R1", "claims": [{"text": "某甲遭起訴", "verdict": "正確"}], "revisions": _runs(edit_cap.CAP)}
    (tmp_path / "R1.json").write_text(json.dumps(r, ensure_ascii=False), encoding="utf-8")
    judicial_a.searched("R1", 0, "地檢署新聞稿列表", "查無")
    r = json.loads((tmp_path / "R1.json").read_text(encoding="utf-8"))
    assert r["claims"][0]["official_search"]["result"] == "查無" and r["revisions"][-1]["record"] is True
    assert edit_cap.runs(r) == edit_cap.CAP
    with pytest.raises(edit_cap.CapReached):              # anything else still needs approval
        judicial_a.exempt("R1", 0, "不是司法程序")


def test_archive_link_revisions_do_not_count():
    from twmemokit.tools.edit_cap import runs
    r = {"revisions": [{"date": "2026-11-02T10:00:00", "change": "更正事實：甲"},
                       {"date": "2026-11-03T10:00:00", "change": "來源補上 Internet Archive 存檔連結（8 筆）"},
                       {"date": "2026-11-04T10:00:00", "change": "來源補上 Internet Archive 存檔連結（2 筆）", "record": True}]}
    assert runs(r) == 1                         # archiving links records copies; it isn't an edit to the report
