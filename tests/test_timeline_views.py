from twmemokit.timeline_views import EXEC_OTHER, all_views, display_path, in_view, tree_lane

TREE = ["台灣", "台灣/地方", "台灣/地方/台北", "台灣/地方/高雄",
        "台灣/中央", "台灣/中央/立法院", "台灣/中央/立法院/法案", "台灣/中央/立法院/法案/國防安全",
        "台灣/中央/立法院/法案/其他", "台灣/中央/立法院/議事運作", "台灣/中央/立法院/預算審查",
        "台灣/中央/立法院/預算審查/國防", "台灣/中央/行政院", "台灣/中央/行政院/衛福",
        "台灣/中央/行政院/衛福/健保", "台灣/中央/行政院/國防", "台灣/中央/行政院/教育",
        "台灣/中央/司法", "台灣/中央/總統府"]


def _views():
    return {v.id: v for v in all_views(TREE)}


def test_views_cover_cities_including_kaohsiung_and_central_nodes():
    views = _views()
    assert "台灣/地方/高雄" in views and views["台灣/地方/高雄"].is_city
    assert views["台灣/中央/立法院/法案"].lanes == ("國防安全", "其他")
    assert views[EXEC_OTHER].lanes == ("國防", "教育")                     # 衛福 excluded
    assert views["台灣/中央/司法"].lanes == ("司法",)
    assert "台灣/中央/立法院/人事同意權" not in views
    assert len({v.key for v in views.values()}) == len(views)            # unique files


def test_tree_lane_and_membership():
    v = _views()
    law, other, court = v["台灣/中央/立法院/法案"], v[EXEC_OTHER], v["台灣/中央/司法"]
    assert tree_lane(law, ["台灣/中央/立法院/法案/國防安全", "兩岸"]) == "國防安全"
    assert tree_lane(law, ["台灣/中央/立法院/法案"]) == ""
    assert tree_lane(other, ["台灣/中央/行政院/教育"]) == "教育"
    assert tree_lane(court, ["台灣/中央/司法"]) == "司法"
    assert in_view(other, "台灣/中央/行政院/國防") and not in_view(other, "台灣/中央/行政院/衛福/健保")


def test_display_path_moves_non_health_executive_nodes_under_other():
    assert display_path("台灣/中央/行政院/國防") == f"{EXEC_OTHER}/國防"
    assert display_path("台灣/中央/行政院/衛福/健保") == "台灣/中央/行政院/衛福/健保"
    assert display_path("台灣/中央/行政院") == "台灣/中央/行政院"
    assert display_path("台灣/地方/台北") == "台灣/地方/台北"


def test_view_posts_use_tree_child_as_hint_and_repair_forces_majority_lane():
    from twmemokit.politics_index import PostEntry
    from twmemokit.timeline_select import view_posts
    from twmemokit.timeline_validate import repair
    law = _views()["台灣/中央/立法院/法案"]
    entries = [PostEntry(post_id=i, title=f"t{i}", author="x", posted_at="2026-10-0" + d, url="",
                         summary="") for i, d in (("A", "1"), ("B", "2"), ("C", "3"), ("D", "4"))]
    asg = {"A": ["台灣/中央/立法院/法案/國防安全"], "B": ["台灣/中央/立法院/法案/國防安全"],
           "C": ["台灣/中央/立法院/法案/其他"], "D": ["台灣/中央/立法院/法案"], "E": ["台灣/中央/司法"]}
    posts = view_posts(law, entries, asg, {})
    assert {p.post_id: p.hint for p in posts} == {"A": "國防安全", "B": "國防安全", "C": "其他",
                                                   "D": ""}
    evs = repair([{"lane": "交通", "title": "x", "post_ids": ["A", "C", "B"]}], posts, law)
    assert [e.lane for e in evs] == ["國防安全", "其他"]     # majority; D (root only) -> 其他


def test_group_batch_without_lane_field_for_central_views():
    from types import SimpleNamespace
    from twmemokit.timeline_llm import group_batch
    from twmemokit.timeline_select import PostInput
    seen = {}

    class Stream:
        def __init__(self, **kw): seen.update(kw)
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def get_final_message(self):
            return SimpleNamespace(stop_reason="end_turn",
                                   content=[SimpleNamespace(type="text", text='{"events": []}')])

    client = SimpleNamespace(messages=SimpleNamespace(stream=Stream))
    p = PostInput("A", "2026-10-01", "t", "s", "c", "", "國防安全")
    group_batch("立法院 法案", [p], client, "m", with_lane=False)
    prompt = seen["messages"][0]["content"]
    assert "「立法院 法案」" in prompt and "lane(" not in prompt


def test_sidebar_tree_folds_executive_and_keeps_legislature_parts():
    from twmemokit.timeline_views import sidebar_tree
    out = sidebar_tree(TREE)
    assert out.index("台灣/中央/行政院/衛福") + 1 == out.index(EXEC_OTHER)
    assert "台灣/中央/行政院/國防" not in out and "台灣/中央/行政院/衛福/健保" not in out
    assert "台灣/中央/立法院/法案" in out and "台灣/中央/立法院/法案/國防安全" not in out


def test_search_index_maps_paths_to_deepest_sidebar_node():
    from types import SimpleNamespace
    from twmemokit.timeline_serve import search_index
    tree = ["台灣", "台灣/地方", "台灣/地方/台北", "台灣/中央", "台灣/中央/行政院",
            "台灣/中央/行政院/其他"]
    meta = {"A": SimpleNamespace(title="台北鮮乳"), "B": SimpleNamespace(title="國防預算"),
            "C": SimpleNamespace(title="無分類")}
    asg = {"A": ["台灣/地方/台北/近年市政/食安"], "B": ["台灣/中央/行政院/國防", "國際"]}
    assert search_index(tree, meta, asg) == [["台北鮮乳", [2], "A"], ["國防預算", [5], "B"],
                                                  ["無分類", [], "C"]]


def test_taipei_trees_view_and_sidebar_node():
    from twmemokit.timeline_views import sidebar_tree
    from twmemokit.timeline_views import TPE_TREES, TPE_TREES_NODE
    tree = TREE + [TPE_TREES, f"{TPE_TREES}/砍樹爭議與數據", f"{TPE_TREES}/個別地點回報"]
    v = {x.id: x for x in all_views(tree)}[TPE_TREES_NODE]
    assert v.key == "台北-行道樹" and v.lanes == ("砍樹爭議與數據", "個別地點回報")
    assert tree_lane(v, [f"{TPE_TREES}/個別地點回報/x"]) == "個別地點回報"
    out = sidebar_tree(tree)
    assert out.index(TPE_TREES_NODE) == out.index("台灣/地方/台北") + 1
    assert display_path(f"{TPE_TREES}/砍樹爭議與數據") == f"{TPE_TREES_NODE}/砍樹爭議與數據"
