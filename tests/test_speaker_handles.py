import contextlib
import json

from twmemokit.tools import speaker_handles as sh

PUBLIC = {"example_mp", "example_news"}


def test_a_personal_handle_alone_is_cleared():
    assert sh.propose({"type": "一般民眾", "name": "@alex.lin_99"}, PUBLIC) == ("清除", "")
    assert sh.propose({"type": "一般民眾", "name": "@alex.lin_99、@ming0101；@chen.w"}, PUBLIC) == ("清除", "")
    assert sh.propose({"type": "匿名", "name": "@alex.lin_99"}, PUBLIC) == ("清除", "")


def test_public_handles_and_plain_names_are_left_alone():
    assert sh.propose({"type": "公眾人物", "name": "@example_mp"}, PUBLIC) is None
    assert sh.propose({"type": "媒體", "name": "示範新聞（@example_news）"}, PUBLIC) is None
    assert sh.propose({"type": "公眾人物", "name": "吳俊賢"}, PUBLIC) is None
    assert sh.propose({"type": "一般民眾", "name": ""}, PUBLIC) is None


def test_mixed_names_and_public_types_go_to_review():
    assert sh.propose({"type": "公眾人物", "name": "議員吳俊賢（@alex.lin_99 轉貼）"}, PUBLIC) == \
        ("人工", "議員吳俊賢（個人帳號轉貼）")
    assert sh.propose({"type": "一般民眾", "name": "@alex.lin_99、@example_mp（立委吳俊賢）、@ming0101"}, PUBLIC) == \
        ("人工", "個人帳號、@example_mp（立委吳俊賢）、個人帳號")
    assert sh.propose({"type": "公眾人物", "name": "@alex.lin_99、@ming0101"}, PUBLIC) == ("人工", "個人帳號")


def _setup(tmp_path, monkeypatch, reports):
    fc = tmp_path / "factchecks"
    fc.mkdir()
    for rid, r in reports.items():
        (fc / f"{rid}.json").write_text(json.dumps(r, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(sh, "FC", fc)
    monkeypatch.setattr(sh, "LOG", tmp_path / "rewrites" / "speaker_handles.jsonl")
    monkeypatch.setattr(sh, "save_lock", contextlib.nullcontext)
    monkeypatch.setattr(sh, "check", lambda rid, r, now: None)
    monkeypatch.setattr(sh, "write", lambda f, r: open(f, "w", encoding="utf-8").write(json.dumps(r, ensure_ascii=False)))
    return fc


def test_apply_clears_only_the_listed_names_and_logs_them(tmp_path, monkeypatch):
    fc = _setup(tmp_path, monkeypatch, {
        "A": {"speaker": {"type": "一般民眾", "name": "@alex.lin_99"}, "checked_by": "human-confirmed"},
        "B": {"speaker": {"type": "公眾人物", "name": "議員吳俊賢（@alex.lin_99 轉貼）"}},
        "C": {"speaker": {"type": "公眾人物", "name": "@example_mp"}},
    })
    rows = sh.scan(PUBLIC)
    assert [(r["rid"], r["action"]) for r in rows] == [("A", "清除"), ("B", "人工")]
    done = sh.apply(rows, now="2026-01-02T03:04:05")
    assert done == {"changed": ["A"], "skipped": []}
    a = json.loads((fc / "A.json").read_text(encoding="utf-8"))
    assert a["speaker"]["name"] == ""
    assert a["checked_by"] == "human-confirmed"                    # wording only: the confirmation stays
    assert a["revisions"] == [{"date": "2026-01-02T03:04:05", "change": sh.WHY}]
    assert json.loads((fc / "B.json").read_text(encoding="utf-8"))["speaker"]["name"] == "議員吳俊賢（@alex.lin_99 轉貼）"
    log = [json.loads(x) for x in (tmp_path / "rewrites" / "speaker_handles.jsonl").read_text(encoding="utf-8").splitlines()]
    assert log == [{"date": "2026-01-02T03:04:05", "rid": "A", "field": "speaker.name", "before": "@alex.lin_99", "after": ""}]


def test_the_revision_note_stays_off_the_public_corrections():
    from twmemokit.facts_data import PRIVATE_NOTE
    assert PRIVATE_NOTE.search(sh.WHY)


def test_a_name_changed_since_the_scan_is_skipped(tmp_path, monkeypatch):
    fc = _setup(tmp_path, monkeypatch, {"A": {"speaker": {"type": "一般民眾", "name": "@alex.lin_99"}}})
    rows = sh.scan(PUBLIC)
    (fc / "A.json").write_text(json.dumps({"speaker": {"type": "一般民眾", "name": "@ming0101"}}), encoding="utf-8")
    assert sh.apply(rows)["changed"] == []


def test_set_changes_one_speaker_name_and_type(tmp_path, monkeypatch):
    import pytest
    fc = _setup(tmp_path, monkeypatch, {"A": {"speaker": {"type": "公眾人物", "name": "@alex.lin_99"}}})
    with pytest.raises(ValueError):
        sh.set_row("A", "@ming0101", None, PUBLIC)                 # still a personal handle
    with pytest.raises(ValueError):
        sh.set_row("A", "", "路人", PUBLIC)                         # not a speaker type
    assert sh.apply([sh.set_row("A", "", "一般民眾", PUBLIC)], now="2026-01-02T03:04:05")["changed"] == ["A"]
    a = json.loads((fc / "A.json").read_text(encoding="utf-8"))
    assert a["speaker"] == {"type": "一般民眾", "name": ""}
    log = json.loads((tmp_path / "rewrites" / "speaker_handles.jsonl").read_text(encoding="utf-8"))
    assert (log["type_before"], log["type_after"]) == ("公眾人物", "一般民眾")
