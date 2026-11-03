# tests/test_timeline_corrections.py
from twmemokit.timeline_corrections import apply_corrections, parse_corrections, write_review_list
from twmemokit.timeline_model import CityTimeline, Event, save_city


def _evs():
    return [Event("台北-0001", "交通", "2026-10-18", "event", "松機", "", "", ["A", "B"],
                  uncertain=True, uncertain_reason="可能兩件事"),
            Event("台北-0002", "交通", "2026-10-19", "event", "松機2", "", "", ["C"]),
            Event("台北-0003", "食安", "2026-07-02", "event", "南方食品", "", "", ["D"])]


TEXT = """# 手動修正
- move B -> 台北-0003
- merge 台北-0001 台北-0002
- title 台北-0003: 南方食品問題油
- date 台北-0003: 2026-06-30
- lane 台北-0003: 弊案
- split D
- roundup C
- ok 台北-0001
- move X -> 台北-9999
"""


def test_parse_ignores_prose_and_comments():
    cmds = parse_corrections("說明文字\n- title 台北-0003: 新標題  # 註解\n")
    assert cmds == [("title", ["台北-0003", "新標題"])]


def test_apply_all_commands_in_order():
    evs, warnings = apply_corrections(_evs(), parse_corrections(TEXT))
    by = {e.id: e for e in evs}
    assert by["台北-0001"].post_ids == ["A"] and not by["台北-0001"].uncertain   # merged, ok
    assert "台北-0002" not in by                                                   # merged away
    assert by["台北-0003"].title == "南方食品問題油" and by["台北-0003"].date == "2026-06-30"
    assert by["台北-0003"].lane == "弊案" and by["台北-0003"].post_ids == ["B"]
    assert by["台北-D"].post_ids == ["D"]                                          # split
    assert by["台北-C"].post_ids == ["C"] and by["台北-C"].is_roundup             # roundup
    assert any("X" in w for w in warnings)


def test_apply_is_idempotent():
    once, _ = apply_corrections(_evs(), parse_corrections(TEXT))
    twice, _ = apply_corrections(once, parse_corrections(TEXT))
    assert [(e.id, e.post_ids) for e in once] == [(e.id, e.post_ids) for e in twice]


def test_review_list_lists_uncertain_events_after_corrections(tmp_path):
    ev = tmp_path / "events"
    save_city(ev, CityTimeline("台北", "t", ["A", "B", "C", "D"], _evs()))
    (tmp_path / "手動修正.md").write_text("- ok 台北-0002\n", encoding="utf-8")
    path = write_review_list(tmp_path, ev)
    text = path.read_text(encoding="utf-8")
    assert "台北-0001" in text and "可能兩件事" in text and "A, B" in text


def test_event_command_unmarks_roundup_and_set_roundup_rewrites_lines(tmp_path):
    from twmemokit.timeline_corrections import set_roundup
    from twmemokit.timeline_model import Event
    evs = [Event("台北-0001", "交通", "2026-10-01", "event", "彙整", "", "", ["R"], is_roundup=True),
           Event("台北-0002", "交通", "2026-10-02", "event", "單一", "", "", ["S"])]
    out, warn = apply_corrections(evs, parse_corrections("- event R\n- roundup S\n- event X\n"))
    assert [e.is_roundup for e in out] == [False, True] and warn == ["event X: unknown post"]
    set_roundup(tmp_path, "S", True, "2026-10-22")
    set_roundup(tmp_path, "S", False, "2026-10-22")          # replaces the roundup line
    set_roundup(tmp_path, "R", True, "2026-10-22")
    text = (tmp_path / "手動修正.md").read_text(encoding="utf-8")
    assert text.count("## 2026-10-22 網頁修正") == 1
    assert [c for c in parse_corrections(text)] == [("event", ["S"]), ("roundup", ["R"])]
    set_roundup(tmp_path, "R", None, "2026-10-22")
    assert parse_corrections((tmp_path / "手動修正.md").read_text("utf-8")) == [("event", ["S"])]


def test_roundup_on_single_post_event_keeps_its_id():
    from twmemokit.timeline_model import Event
    ev = Event("法案-0056", "其他", "2026-08-08", "event", "t", "", "", ["P"])
    (out,), _ = apply_corrections([ev], parse_corrections("- roundup P\n"))
    assert out.id == "法案-0056" and out.is_roundup


def test_summary_correction():
    from twmemokit.timeline_corrections import apply_corrections, parse_corrections
    from twmemokit.timeline_model import Event
    e = Event(id="法案-0064", lane="x", date="2026-10-13", date_source="post", title="t",
              summary="舊", location="", post_ids=["P"])
    out, warn = apply_corrections([e], parse_corrections("- summary 法案-0064: 新的摘要：含冒號"),
                                  lanes=None)
    assert out[0].summary == "新的摘要：含冒號" and not warn


def test_set_lane_replaces_earlier_lane_and_confirms(tmp_path):
    from twmemokit.timeline_corrections import load_corrections, set_lane
    set_lane(tmp_path, "台北-0013", "治安", "2026-10-24")
    set_lane(tmp_path, "台北-0013", "交通", "2026-10-24")          # a second drag wins, no duplicates
    cmds = load_corrections(tmp_path)
    assert cmds == [("lane", ["台北-0013", "交通"]), ("ok", ["台北-0013"])]
    e = Event(id="台北-0013", lane="治安", date="2026-03-25", date_source="event", title="t", summary="",
              location="", post_ids=["P1"], uncertain=True, uncertain_reason="兩欄皆可")
    out, _ = apply_corrections([e], cmds, lanes=None)
    assert out[0].lane == "交通" and not out[0].uncertain


def test_lane_endpoint(monkeypatch, tmp_path):
    import twmemokit.web as web_mod
    monkeypatch.setattr(web_mod, "TIMELINE_DIR", tmp_path)
    c = web_mod.create_app(history_path=tmp_path / "h.db", session_factory=lambda c: None).test_client()
    assert c.post("/timeline/lane", json={"event_id": "台北-0013", "lane": "交通"}).get_json() == {"ok": True}
    assert "- lane 台北-0013: 交通\n- ok 台北-0013" in (tmp_path / "手動修正.md").read_text(encoding="utf-8")
    assert c.post("/timeline/lane", json={"event_id": "x\n- merge a b", "lane": "交通"}).status_code == 400


def test_roundup_endpoint(monkeypatch, tmp_path):
    import twmemokit.web as web_mod
    monkeypatch.setattr(web_mod, "TIMELINE_DIR", tmp_path)
    c = web_mod.create_app(history_path=tmp_path / "h.db", session_factory=lambda c: None).test_client()
    assert c.post("/timeline/roundup", json={"post_id": "P1", "roundup": True}).get_json() == {"ok": True}
    assert "- roundup P1" in (tmp_path / "手動修正.md").read_text(encoding="utf-8")
    c.post("/timeline/roundup", json={"post_id": "P1", "roundup": False})
    text = (tmp_path / "手動修正.md").read_text(encoding="utf-8")
    assert "- event P1" in text and "- roundup P1" not in text
    assert c.post("/timeline/roundup", json={"post_id": "P1", "roundup": "yes"}).status_code == 400
