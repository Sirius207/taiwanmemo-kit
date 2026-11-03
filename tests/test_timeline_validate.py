from twmemokit.timeline_model import Event
from twmemokit.timeline_select import PostInput
from twmemokit.timeline_validate import assign_ids, merge_groups, repair


def _p(pid, date, hint=""):
    return PostInput(pid, date, f"標題{pid}", "s", "", "", hint)


POSTS = [_p("A", "2026-10-18", "交通"), _p("B", "2026-10-19", "交通"),
         _p("C", "2026-09-01"), _p("D", "2026-08-01", "食安")]


def test_repair_drops_unknown_and_duplicate_posts_and_fixes_fields():
    raw = [
        {"lane": "交通", "date": "2026-10-18", "date_source": "event", "title": "松機遷移" * 10,
         "summary": "x", "location": "松山機場", "post_ids": ["A", "B", "ZZ"]},
        {"lane": "不存在", "date": "bad", "title": "t", "post_ids": ["B", "C"]},   # B is dup
        {"lane": "交通", "date": "2026-12-31", "title": "未來", "post_ids": ["ZZ"]},  # no valid post
    ]
    evs = repair(raw, POSTS)
    a, c, d = evs
    assert a.post_ids == ["A", "B"] and len(a.title) == 20 and a.date_source == "event"
    assert c.post_ids == ["C"] and c.lane == "言論/其他"
    assert c.date == "2026-09-01" and c.date_source == "post"            # bad date -> post date
    assert d.post_ids == ["D"] and d.lane == "食安" and d.title == "標題D"   # missing post added
    assert all(e.id == "" for e in evs)


def test_repair_clamps_event_date_after_latest_post():
    evs = repair([{"lane": "交通", "date": "2026-12-01", "title": "t", "post_ids": ["A"]}],
                 POSTS[:1])
    assert evs[0].date == "2026-10-18" and evs[0].date_source == "post"


def _ev(i, date, pids, **kw):
    return Event(id=i, lane="食安", date=date, date_source="event", title=i, summary="",
                 location="", post_ids=pids, **kw)


def test_merge_groups_unions_posts_keeps_first_and_earliest_date():
    evs = [_ev("t1", "2026-07-02", ["A"]), _ev("t2", "2026-06-30", ["B"], uncertain=True),
           _ev("t3", "2026-01-01", ["C"])]
    out = merge_groups(evs, [["t1", "t2"], ["t9"]])
    assert [e.id for e in out] == ["t1", "t3"]
    assert out[0].post_ids == ["A", "B"] and out[0].date == "2026-06-30" and out[0].uncertain


def test_assign_ids_full_build_by_date_and_incremental_continues_numbering():
    evs = [_ev("", "2026-10-01", ["A"]), _ev("", "2026-01-01", ["B"])]
    assign_ids("台北", evs)
    assert {e.id: e.post_ids for e in evs} == {"台北-0001": ["B"], "台北-0002": ["A"]}
    new = [_ev("", "2026-11-01", ["C"])]
    assign_ids("台北", new, existing_ids=["台北-0001", "台北-0007"])
    assert new[0].id == "台北-0008"


def test_repair_skips_non_dict_items_and_non_str_post_ids():
    raw = ["junk", 5, None, {"title": "t", "post_ids": [["A"], 3, "A", {"x": 1}]},
           {"title": "u", "post_ids": "B"}]
    evs = repair(raw, POSTS)
    assert [e.post_ids for e in evs] == [["A"], ["B"], ["C"], ["D"]]


def test_repair_ignores_empty_post_dates():
    posts = [_p("A", ""), _p("B", "2026-10-19"), _p("C", ""), _p("D", "")]
    evs = repair([{"title": "t", "date": "bad", "post_ids": ["A", "B"]},
                  {"title": "u", "date": "2026-05-01", "post_ids": ["C"]},
                  {"title": "v", "date": "bad", "post_ids": ["D"]}], posts)
    assert evs[0].date == "2026-10-19" and evs[0].date_source == "post"
    assert evs[1].date == "2026-05-01" and evs[1].date_source == "event"
    assert evs[2].date == "" and evs[2].date_source == "post"


def test_repair_empty_title_falls_back_to_first_post_title():
    posts = [PostInput("A", "2026-10-18", "很長的貼文標題" * 5, "s", "", "", "")]
    evs = repair([{"title": "", "post_ids": ["A"]}], posts)
    assert evs[0].title == ("很長的貼文標題" * 5)[:20]


def test_merge_groups_is_transitive():
    evs = [_ev("t0", "2026-07-02", ["A"]), _ev("t1", "2026-07-03", ["B"]),
           _ev("t2", "2026-07-04", ["C"]), _ev("t3", "2026-07-05", ["D"])]
    out = merge_groups(evs, [["t0", "t1"], ["t1", "t2"]])
    assert [e.id for e in out] == ["t0", "t3"] and out[0].post_ids == ["A", "B", "C"]
    evs = [_ev("t0", "2026-07-02", ["A"]), _ev("t1", "2026-07-03", ["B"]),
           _ev("t2", "2026-07-04", ["C"])]
    out = merge_groups(evs, [["t1", "t2"], ["t0", "t1"]])
    assert [e.id for e in out] == ["t0"] and sorted(out[0].post_ids) == ["A", "B", "C"]


def test_merge_takes_date_source_from_earliest_and_flags_lane_conflict():
    head = _ev("t1", "2026-07-02", ["A"])
    other = Event("t2", "弊案", "2026-06-30", "post", "x", "", "", ["B"])
    out = merge_groups([head, other], [["t1", "t2"]])
    assert out[0].date == "2026-06-30" and out[0].date_source == "post"
    assert out[0].lane == "食安" and out[0].uncertain
    assert "合併時欄位不同: 食安/弊案" in out[0].uncertain_reason


def test_multi_post_events_are_never_roundups():
    evs = repair([{"lane": "交通", "title": "t", "post_ids": ["A", "B"], "is_roundup": True},
                  {"lane": "交通", "title": "u", "post_ids": ["C"], "is_roundup": True}], POSTS[:3])
    assert [e.is_roundup for e in evs] == [False, True]


def test_merged_event_is_never_a_roundup():
    a = _ev("a", "2026-10-01", ["A"], is_roundup=True)
    b = _ev("b", "2026-10-02", ["B"])
    (merged,) = merge_groups([a, b], [["a", "b"]])
    assert merged.post_ids == ["A", "B"] and not merged.is_roundup
