import json

from twmemokit import paths
from twmemokit.tools import stmt


def test_first_fact_in_a_new_data_folder(tmp_path, monkeypatch):
    """No timeline/facts.json yet (nothing shared so far): writing a statement still works."""
    fc = tmp_path / "factchecks"; fc.mkdir()
    (fc / "R1.json").write_text(json.dumps({"report_id": "R1", "claims": [
        {"text": "延伸線動工", "verdict": "事件屬實", "evidence": [{"url": "https://www.example.gov.tw/news/1"}]}]}), encoding="utf-8")
    monkeypatch.setattr(paths, "FACTS", tmp_path / "facts.json")
    monkeypatch.setattr(stmt, "FC", str(fc) + "/")
    monkeypatch.setattr(stmt, "save_lock", __import__("contextlib").nullcontext)
    stmt.write({"R1": ([stmt.S("示範市捷運延伸線 2026-10-12 動工。", "行政作為", ["示範市政府"], [0], ev=["example.gov.tw"],
                               rt=[["台中", "交通與建設"]])], [])})
    r = json.loads((fc / "R1.json").read_text(encoding="utf-8"))
    assert r["statements"][0]["evidence"] == ["https://www.example.gov.tw/news/1"]


def test_text_check_runs_before_any_shared_fact(tmp_path, monkeypatch):
    """A fresh data folder has reports but no timeline/facts.json yet: lint_text still runs."""
    from twmemokit.tools import lint_text
    monkeypatch.setattr(lint_text, "FACTS_FILE", tmp_path / "facts.json")
    monkeypatch.setattr(lint_text, "FC", tmp_path)
    assert lint_text.main([]) == 0
