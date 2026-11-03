import pytest

from twmemokit.tools import edit_cap


def _report(n: int) -> dict:
    return {"revisions": [{"date": f"2026-10-29T00:0{k}:00", "change": "x"} for k in range(n)]
                         + [{"date": "2026-10-20T00:00:00", "change": "before the cap"}, {"date": "2026-10-29", "change": "fact day"}]}


def test_the_sixth_run_needs_approval(tmp_path, monkeypatch):
    monkeypatch.setattr(edit_cap, "APPROVALS", tmp_path / "a.jsonl")
    edit_cap.check("R", _report(4))
    with pytest.raises(edit_cap.CapReached):
        edit_cap.check("R", _report(5))
    edit_cap.approve("R", 2)
    edit_cap.check("R", _report(6))
    with pytest.raises(edit_cap.CapReached):
        edit_cap.check("R", _report(7))


def test_the_run_in_progress_is_not_counted():
    r = _report(5)
    edit_cap.check("R", r, now="2026-10-29T00:04:00")      # several edits in one run share a timestamp
