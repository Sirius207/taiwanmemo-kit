from types import SimpleNamespace
import copy

import anthropic
import httpx
import pytest

import twmemokit.timeline_build as tb
import twmemokit.timeline_group as tg
from twmemokit.timeline_llm import Truncated
from twmemokit.timeline_model import CityTimeline, Event
from twmemokit.timeline_select import PostInput

POSTS = [PostInput("A", "2026-10-18", "松機", "s", "", "", "交通"),
         PostInput("B", "2026-10-19", "松機2", "s", "", "", "交通"),
         PostInput("C", "2026-07-02", "南方食品", "s", "", "", "食安")]


def _p(pid, date="2026-10-20", hint="交通"):
    return PostInput(pid, date, f"t{pid}", "s", "", "", hint)


def _status_error(cls, code):
    req = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    return cls("err", response=httpx.Response(code, request=req), body=None)


def _raise(exc):
    def f(*a, **k):
        raise exc
    return f


@pytest.fixture
def llm(monkeypatch):
    """Patch the LLM calls; defaults: no merges, nothing assigned, one event per batch."""
    calls = {"group": [], "assign": []}

    def group(city, batch, client, model, **kw):
        calls["group"].append([p.post_id for p in batch])
        return [{"lane": batch[0].hint or "言論/其他", "title": "新事件",
                 "post_ids": [p.post_id for p in batch]}]

    def assign(city, posts, events, client, model):
        calls["assign"].append([p.post_id for p in posts])
        return [{"post_id": p.post_id, "event_id": None} for p in posts]

    monkeypatch.setattr(tg, "group_batch", group)
    monkeypatch.setattr(tg, "merge_candidates", lambda evs, c, m: [])
    monkeypatch.setattr(tb, "assign_new", assign)
    return calls


def _build(posts, old=None, rebuild=False):
    return tb.build_city("台北", posts, existing=old, rebuild=rebuild, client=None, model="m")


def _old(post_ids=("A",), events=None, last_id=0):
    events = events if events is not None else [
        Event("台北-0003", "交通", "2026-10-18", "event", "松機遷移", "", "", ["A"])]
    return CityTimeline("台北", "t", list(post_ids), events, last_id)


def test_full_build_groups_batches_merges_and_numbers(monkeypatch):
    def fake_group(city, batch, client, model, **kw):
        if batch[0].hint == "交通":
            return [{"lane": "交通", "date": "2026-10-18", "title": "松機遷移",
                     "post_ids": ["A", "B"]}]
        return [{"lane": "食安", "date": "2026-07-02", "title": "南方食品", "post_ids": ["C"]}]
    monkeypatch.setattr(tg, "group_batch", fake_group)
    monkeypatch.setattr(tg, "merge_candidates", lambda evs, c, m: [])
    tl = _build(POSTS)
    assert sorted(tl.post_ids) == ["A", "B", "C"]
    assert [(e.id, e.post_ids) for e in tl.events] == [("台北-0001", ["C"]),
                                                        ("台北-0002", ["A", "B"])]
    assert tl.last_id == 2


def test_full_build_raises_when_every_batch_failed(monkeypatch):
    monkeypatch.setattr(tg, "group_batch", _raise(ValueError("bad json")))
    monkeypatch.setattr(tg, "merge_candidates", lambda evs, c, m: [])
    with pytest.raises(RuntimeError):
        _build(POSTS)


def test_partially_failed_full_build_keeps_singles_but_does_not_record_them(llm, monkeypatch):
    good = tg.group_batch

    def flaky(city, batch, client, model, **kw):
        if batch[0].hint == "食安":
            raise ValueError("bad json")
        return good(city, batch, client, model)
    monkeypatch.setattr(tg, "group_batch", flaky)
    tl = _build(POSTS)
    c = next(e for e in tl.events if e.post_ids == ["C"])
    assert c.uncertain and c.date_source == "post"
    assert sorted(tl.post_ids) == ["A", "B"]


def test_fatal_api_errors_propagate(llm, monkeypatch):
    monkeypatch.setattr(tg, "group_batch", _raise(_status_error(anthropic.BadRequestError, 400)))
    with pytest.raises(anthropic.BadRequestError):
        _build(POSTS)
    monkeypatch.setattr(tb, "assign_new",
                        _raise(_status_error(anthropic.AuthenticationError, 401)))
    with pytest.raises(anthropic.AuthenticationError):
        _build(POSTS, _old())
    monkeypatch.setattr(tg, "group_batch", lambda c, b, *a, **k: [
        {"title": p.post_id, "post_ids": [p.post_id]} for p in b])
    monkeypatch.setattr(tg, "merge_candidates",
                        _raise(_status_error(anthropic.PermissionDeniedError, 403)))
    with pytest.raises(anthropic.PermissionDeniedError):
        _build(POSTS)


def test_truncated_batch_is_split_in_half(llm, monkeypatch):
    good = tg.group_batch

    def limited(city, batch, client, model, **kw):
        if len(batch) > 2:
            llm["group"].append([p.post_id for p in batch])
            raise Truncated("max_tokens")
        return good(city, batch, client, model)
    monkeypatch.setattr(tg, "group_batch", limited)
    posts = [_p(f"P{i}", f"2026-10-0{i + 1}") for i in range(5)]
    tl = _build(posts)
    assert llm["group"] == [["P0", "P1", "P2", "P3", "P4"], ["P0", "P1"],
                            ["P2", "P3", "P4"], ["P2"], ["P3", "P4"]]
    assert sorted(e.post_ids for e in tl.events) == [["P0", "P1"], ["P2"], ["P3", "P4"]]
    assert len(tl.post_ids) == 5


def test_truncated_single_post_becomes_single_event(llm, monkeypatch):
    monkeypatch.setattr(tg, "group_batch", _raise(Truncated("max_tokens")))
    tl = _build([_p("A")])
    assert [e.post_ids for e in tl.events] == [["A"]] and tl.post_ids == ["A"]


def test_incremental_adds_only_new_posts_and_keeps_ids(llm, monkeypatch):
    monkeypatch.setattr(tb, "assign_new", lambda city, posts, evs, c, m: [
        {"post_id": "B", "event_id": "台北-0003"}, {"post_id": "C", "event_id": None}])
    tl = _build(POSTS, _old())
    ids = {e.id: e.post_ids for e in tl.events}
    assert ids["台北-0003"] == ["A", "B"] and ids["台北-0004"] == ["C"]
    assert sorted(tl.post_ids) == ["A", "B", "C"]
    assert llm["group"] == [["C"]]


def test_incremental_groups_new_posts_with_each_other(llm):
    posts = [POSTS[0], _p("N1", "2026-10-20", "食安"), _p("N2", "2026-10-21", "食安")]
    tl = _build(posts, _old())
    assert [(e.id, e.post_ids) for e in tl.events] == [("台北-0003", ["A"]),
                                                        ("台北-0004", ["N1", "N2"])]
    assert tl.last_id == 4


def test_incremental_assigns_in_chunks_of_100(llm):
    posts = [POSTS[0]] + [_p(f"N{i:03d}") for i in range(250)]
    _build(posts, _old())
    assert [len(c) for c in llm["assign"]] == [100, 100, 50]


def test_incremental_ignores_malformed_decisions(llm, monkeypatch):
    monkeypatch.setattr(tb, "assign_new", lambda *a: [
        "junk", None, {"post_id": ["B"], "event_id": "台北-0003"},
        {"post_id": "B", "event_id": ["台北-0003"]}, {"post_id": "C", "event_id": "台北-0003"}])
    tl = _build(POSTS, _old())
    ids = {e.id: e.post_ids for e in tl.events}
    assert ids["台北-0003"] == ["A", "C"] and ids["台北-0004"] == ["B"]


def test_incremental_moves_post_dated_event_earlier(llm, monkeypatch):
    old = _old(events=[Event("台北-0003", "交通", "2026-10-18", "post", "t", "", "", ["A"]),
                       Event("台北-0004", "食安", "2026-10-18", "event", "u", "", "", ["X"])],
               post_ids=("A", "X"))
    monkeypatch.setattr(tb, "assign_new", lambda *a: [
        {"post_id": "E1", "event_id": "台北-0003"}, {"post_id": "E2", "event_id": "台北-0004"}])
    tl = _build([POSTS[0], _p("X"), _p("E1", "2026-10-01"), _p("E2", "2026-10-01")], old)
    dates = {e.id: e.date for e in tl.events}
    assert dates == {"台北-0003": "2026-10-01", "台北-0004": "2026-10-18"}


def test_incremental_drops_vanished_posts_and_never_reuses_ids(llm):
    old = _old(events=[Event("台北-0001", "交通", "2026-10-18", "event", "t", "", "", ["A", "B"]),
                       Event("台北-0002", "食安", "2026-07-02", "event", "u", "", "", ["C"])],
               post_ids=("A", "B", "C"), last_id=2)
    tl = _build([POSTS[0], _p("N")], old)
    assert [(e.id, e.post_ids) for e in tl.events] == [("台北-0001", ["A"]),
                                                        ("台北-0003", ["N"])]
    assert sorted(tl.post_ids) == ["A", "N"]


def test_incremental_does_not_mutate_old(llm, monkeypatch):
    monkeypatch.setattr(tb, "assign_new", lambda *a: [{"post_id": "B", "event_id": "台北-0003"}])
    old = _old()
    snapshot = copy.deepcopy(old)
    _build(POSTS, old)
    assert old == snapshot


def test_incremental_with_nothing_new_makes_no_llm_call(monkeypatch):
    old = CityTimeline("台北", "t", ["A", "B", "C"], [])
    monkeypatch.setattr(tb, "assign_new", lambda *a: (_ for _ in ()).throw(AssertionError()))
    assert _build(POSTS, old) is old


def test_failed_incremental_grouping_is_retried_next_run_without_duplicates(llm, monkeypatch):
    good = tg.group_batch
    monkeypatch.setattr(tg, "group_batch", _raise(ValueError("bad json")))
    posts = [POSTS[0], _p("N1", "2026-10-20", "食安"), _p("N2", "2026-10-21", "食安")]
    first = _build(posts, _old(last_id=3))
    assert sorted(e.post_ids for e in first.events) == [["A"], ["N1"], ["N2"]]
    assert first.post_ids == ["A"]                         # N1/N2 not recorded -> retried
    assert all(e.uncertain for e in first.events if e.id != "台北-0003")
    monkeypatch.setattr(tg, "group_batch", good)
    second = _build(posts, first)
    assert [(e.id, e.post_ids) for e in second.events] == [("台北-0003", ["A"]),
                                                            ("台北-0006", ["N1", "N2"])]
    assert sorted(second.post_ids) == ["A", "N1", "N2"]


def test_main_skips_failed_city_and_exits_nonzero(monkeypatch, tmp_path):
    import sys
    import twmemokit.timeline_corrections as tc
    monkeypatch.setattr(sys, "argv", ["x", "--city", "台北", "--city", "桃園"])
    monkeypatch.setattr(tb, "load_dotenv", lambda: None)
    monkeypatch.setattr(tb, "load_config", lambda p: SimpleNamespace(logs_dir=None))
    monkeypatch.setattr(tb, "_setup_logging", lambda d: None)
    monkeypatch.setattr(tb.keys, "anthropic", lambda *a, **k: None)
    monkeypatch.setattr(tb, "load_inputs", lambda cfg: ([], {}, {}))
    monkeypatch.setattr(tb, "view_posts", lambda view, *a: [_p("A", "2026-10-01")])
    monkeypatch.setattr(tb, "load_city", lambda d, city: None)
    saved, reviewed = [], []

    def build(city, *a):
        if city == "台北":
            raise _status_error(anthropic.BadRequestError, 400)
        return CityTimeline(city, "t", [], [])
    monkeypatch.setattr(tb, "build_city", build)
    monkeypatch.setattr(tb, "save_city", lambda d, tl: saved.append(tl.city))
    monkeypatch.setattr(tc, "write_review_list", lambda *a: reviewed.append(1))
    with pytest.raises(SystemExit) as exc:
        tb.main()
    assert exc.value.code == 1 and saved == ["桃園"] and reviewed == [1]


def test_main_warns_on_rebuild_with_corrections(monkeypatch, tmp_path, caplog):
    import sys
    import twmemokit.timeline_corrections as tc
    (tmp_path / "手動修正.md").write_text("- ok 台北-0001\n", encoding="utf-8")
    monkeypatch.setattr(tb, "TIMELINE_DIR", tmp_path)
    monkeypatch.setattr(sys, "argv", ["x", "--city", "台北", "--rebuild"])
    monkeypatch.setattr(tb, "load_dotenv", lambda: None)
    monkeypatch.setattr(tb, "load_config", lambda p: SimpleNamespace(logs_dir=None))
    monkeypatch.setattr(tb, "_setup_logging", lambda d: None)
    monkeypatch.setattr(tb.keys, "anthropic", lambda *a, **k: None)
    monkeypatch.setattr(tb, "load_inputs", lambda cfg: ([], {}, {}))
    monkeypatch.setattr(tb, "view_posts", lambda view, *a: [])
    monkeypatch.setattr(tb, "load_city", lambda d, city: None)
    monkeypatch.setattr(tb, "build_city", lambda city, *a: CityTimeline(city, "t", [], []))
    monkeypatch.setattr(tb, "save_city", lambda d, tl: None)
    monkeypatch.setattr(tc, "write_review_list", lambda *a: None)
    with caplog.at_level("WARNING"):
        tb.main()
    assert "手動修正" in caplog.text


def test_main_skips_views_with_no_posts_and_no_file(monkeypatch):
    import sys
    import twmemokit.timeline_corrections as tc
    monkeypatch.setattr(sys, "argv", ["x", "--city", "台北"])
    monkeypatch.setattr(tb, "load_dotenv", lambda: None)
    monkeypatch.setattr(tb, "load_config", lambda p: SimpleNamespace(logs_dir=None))
    monkeypatch.setattr(tb, "_setup_logging", lambda d: None)
    monkeypatch.setattr(tb.keys, "anthropic", lambda *a, **k: None)
    monkeypatch.setattr(tb, "load_inputs", lambda cfg: ([], {}, {}))
    monkeypatch.setattr(tb, "view_posts", lambda view, *a: [])
    monkeypatch.setattr(tb, "load_city", lambda d, city: None)
    built = []
    monkeypatch.setattr(tb, "build_city", lambda *a: built.append(a))
    monkeypatch.setattr(tc, "write_review_list", lambda *a: None)
    tb.main()
    assert built == []


def test_incremental_moves_event_to_its_posts_new_subcategory():
    from twmemokit.timeline_select import PostInput
    from twmemokit.timeline_views import View
    view = View("兩岸/統獨", "統獨", "統獨", "統獨", ("兩岸/統獨",), ("統一後果", "台獨論述"), True,
                "兩岸/統獨")
    old = CityTimeline("統獨", "t", ["A"], [Event("統獨-0001", "統一後果", "2026-10-01", "event",
                                                  "x", "", "", ["A"])], 1)
    posts = [PostInput("A", "2026-10-01", "t", "s", "c", "", "台獨論述")]   # re-sorted
    tl = tb.build_city("統獨", posts, old, False, None, "m", view)        # no model call needed
    assert tl.events[0].lane == "台獨論述" and old.events[0].lane == "統一後果"
