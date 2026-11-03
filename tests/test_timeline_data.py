from twmemokit.politics_index import PostEntry
from twmemokit.timeline_data import PostMeta, build_payload, post_meta
from twmemokit.timeline_model import CityTimeline, Event
from twmemokit.timeline_views import View, city_view

TP = "台灣/地方/台北"


def _v(tl):
    return (city_view(tl.city), tl)


def test_post_meta_joins_notes_and_text():
    e = PostEntry(post_id="A", title="標題", author="cnanews_tw", posted_at="2026-10-18",
                  url="https://www.threads.com/@cnanews_tw/post/A", summary="摘要")
    meta = post_meta([e, e], {"A": ("主文", "圖片字")})
    assert meta == {"A": PostMeta("A", "https://www.threads.com/@cnanews_tw/post/A",
                                  "cnanews_tw", "2026-10-18", "標題", "主文 圖片字")}


def test_payload_orders_posts_by_tier_then_date_and_applies_corrections():
    ev = Event("台北-0001", "交通", "2026-10-18", "event", "松機", "s", "松山機場",
               ["P1", "M1", "P2"])
    tl = CityTimeline("台北", "t", ["P1", "M1", "P2"], [ev])
    meta = {"P1": PostMeta("P1", "u1", "someone", "2026-10-17", "t", "x"),
            "P2": PostMeta("P2", "u2", "someone", "2026-10-19", "t", "x"),
            "M1": PostMeta("M1", "u3", "cnanews_tw", "2026-10-20", "t", "x")}
    tiers = [("公共/非營利", {"cnanews_tw"})]
    out = build_payload([_v(tl)], meta, tiers, [("title", ["台北-0001", "松機遷移"])],
                        shot_url=lambda pid: f"shots/{pid}.jpg" if pid != "P2" else None,
                        tree=["台灣", "台灣/地方", "台灣/地方/台北"])
    city = out["timelines"][TP]
    e = city["events"][0]
    assert e["title"] == "松機遷移"
    assert [p["post_id"] for p in e["posts"]] == ["M1", "P2", "P1"]       # tier, then newest
    assert e["posts"][0]["tier_label"] == "公共/非營利" and e["posts"][0]["tier"] == 1
    assert e["posts"][1]["shot"] is None and e["posts"][2]["shot"] == "shots/P1.jpg"
    assert out["cities"] == [TP] and out["lanes"][0] == "交通" and city["lanes"] == out["lanes"]
    assert out["tree"] == ["台灣", "台灣/地方", "台灣/地方/台北"]


def test_lanes_ordered_by_taipei_event_count():
    from twmemokit.timeline_data import build_payload
    def ev(i, lane, roundup=False):
        return Event(i, lane, "2026-10-01", "event", i, "", "", [i], is_roundup=roundup)
    tp = CityTimeline("台北", "t", [], [ev("a", "兒虐"), ev("b", "兒虐"), ev("c", "食安"),
                                       ev("d", "交通", roundup=True), ev("e", "交通", roundup=True)])
    tc = CityTimeline("台中", "t", [], [ev("f", "交通"), ev("g", "交通"), ev("h", "交通")])
    out = build_payload([_v(tc), _v(tp)], {}, [], [], shot_url=lambda p: None, tree=[])
    assert out["lanes"][:2] == ["兒虐", "食安"]                     # Taipei counts, roundups excluded
    assert out["lanes"].index("交通") < out["lanes"].index("言論/其他")  # ties keep the default order


def test_departments_union_per_event_and_dept_lanes_by_taipei_count():
    from twmemokit.timeline_data import build_payload
    def ev(i, pids):
        return Event(i, "交通", "2026-10-01", "event", i, "", "", pids)
    tp = CityTimeline("台北", "t", [], [ev("e1", ["A", "B"]), ev("e2", ["C"]), ev("e3", ["D"])])
    meta = {p: PostMeta(p, "u", "x", "2026-10-01", "t", "") for p in "ABCD"}
    depts = {"台北": {"A": ["社會局"], "B": ["工務局", "社會局"], "C": ["社會局"], "D": []}}
    out = build_payload([_v(tp)], meta, [], [], shot_url=lambda p: None, tree=[], departments=depts,
                        dept_order=["工務局", "社會局", "警察局"])
    evs = {e["id"]: e for e in out["timelines"][TP]["events"]}
    assert evs["e1"]["departments"] == ["工務局", "社會局"]          # union, list order
    assert evs["e3"]["departments"] == []
    assert {p["post_id"]: p["departments"] for p in evs["e1"]["posts"]} == {"A": ["社會局"], "B": ["工務局", "社會局"]}
    assert out["dept_lanes"] == ["社會局", "工務局"]                  # 2 events vs 1


def test_tree_counts_unique_posts_under_each_node():
    from twmemokit.timeline_data import tree_counts
    tree = ["台灣", "台灣/地方", "台灣/地方/台北", "中國"]
    asg = {"A": ["台灣/地方/台北/弊案", "台灣/地方/台北/2026選舉"],     # counted once per node
           "B": ["台灣/地方/台中"], "C": ["中國/人權迫害"], "D": ["兩岸"]}
    assert tree_counts(tree, asg) == {"台灣": 2, "台灣/地方": 2, "台灣/地方/台北": 1, "中國": 1}


def test_central_view_lanes_ordered_by_its_own_post_count():
    view = View("台灣/中央/立法院/預算審查", "立法院 預算審查", "立法院-預算審查", "預算",
                ("台灣/中央/立法院/預算審查",), ("國防", "總預算", "其他"), True,
                "台灣/中央/立法院/預算審查")
    def ev(i, lane, pids):
        return Event(i, lane, "2026-10-01", "event", i, "", "", pids)
    tl = CityTimeline("立法院-預算審查", "t", [], [ev("預算-0001", "總預算", ["A", "B"]),
                                                  ev("預算-0002", "國防", ["C"])])
    out = build_payload([(view, tl)], {}, [], [("lane", ["預算-0002", "其他"])],
                        shot_url=lambda p: None, tree=[])
    t = out["timelines"]["台灣/中央/立法院/預算審查"]
    assert t["title"] == "立法院 預算審查" and t["is_city"] is False
    assert t["lanes"] == ["總預算", "其他", "國防"]      # 2 posts, 1 (corrected lane), 0
    assert out["lanes"][0] == "交通"                    # city lane order untouched


def test_tree_counts_fold_executive_children_under_other():
    from twmemokit.timeline_data import tree_counts
    tree = ["台灣/中央/行政院", "台灣/中央/行政院/衛福", "台灣/中央/行政院/其他"]
    asg = {"A": ["台灣/中央/行政院/國防"], "B": ["台灣/中央/行政院/衛福/健保"],
           "C": ["台灣/中央/行政院/教育", "台灣/中央/行政院/國防"]}
    assert tree_counts(tree, asg) == {"台灣/中央/行政院": 3, "台灣/中央/行政院/衛福": 1,
                                      "台灣/中央/行政院/其他": 2}
