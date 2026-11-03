"""Timeline views: which posts a timeline covers and what its lanes are.

City views (台北…高雄) use the fixed LANES, chosen per event by the LLM. Central-government
views take their lanes from the 政治 tree: each lane is a child category, and an event's lane is
the child most of its posts are filed under (the LLM only groups posts into events).
"""
from __future__ import annotations
from dataclasses import dataclass

from twmemokit.timeline_model import CITIES, FALLBACK_LANE, LANES

CITY_VIEWS = CITIES + ["高雄"]
EXECUTIVE = "台灣/中央/行政院"
EXEC_OTHER = f"{EXECUTIVE}/其他"            # virtual node: 行政院 children other than 衛福
TPE_TREES = "台灣/地方/台北/近年市政/行道樹與綠地"
TPE_TREES_NODE = "台灣/地方/台北/行道樹"        # virtual sidebar node right under 台北
OTHER_COUNTIES = "台灣/地方/其他縣市"           # its counties are listed in the sidebar too


@dataclass(frozen=True)
class View:
    id: str                 # sidebar path, e.g. "台灣/地方/台北", "台灣/中央/立法院/法案"
    title: str              # shown in the toolbar
    key: str                # events file name (timeline/events/<key>.json)
    id_prefix: str          # event ids: <id_prefix>-NNNN
    prefixes: tuple[str, ...]   # tree paths whose posts belong to this view
    lanes: tuple[str, ...]      # allowed lanes
    tree_lanes: bool        # True: lane comes from the tree (lane_base child); False: LLM picks
    lane_base: str = ""     # tree path whose children are the lanes (tree_lanes views)

    @property
    def is_city(self) -> bool:
        return not self.tree_lanes

    @property
    def fallback_lane(self) -> str:
        """Lane for posts with no lane of their own (filed only at the view's root)."""
        if not self.tree_lanes:
            return FALLBACK_LANE
        return "其他" if "其他" in self.lanes else self.lanes[0]


def city_view(city: str) -> View:
    return View(f"台灣/地方/{city}", city, city, city, (f"台灣/地方/{city}",), tuple(LANES), False)


# Descriptions for views whose tree node has none of its own (the yaml only describes the
# categories posts are filed under; adding parents there would invite non-leaf filing).
VIEW_DESC = {
    "台灣/地方/台北": "台北市政、市府施政、台北相關事件與市長選舉",
    "台灣/地方/桃園": "桃園市政、市府施政、桃園相關事件與市長選舉",
    "台灣/地方/台中": "台中市政、市府施政、台中相關事件與市長選舉",
    "台灣/中央/立法院/法案": "立法院審議與通過的法案",
    "台灣/中央/立法院/議事運作": "院會與程序委員會運作、立法院長與院務、立委質詢與言行",
    "台灣/中央/立法院/預算審查": "中央政府總預算與各部會預算的審查、刪減與凍結",
    "台灣/中央/行政院/衛福": "衛福部與所屬機關:健保、生育與性別、食安、防疫、長照與兒少等",
    OTHER_COUNTIES: "六都與花蓮以外的縣市,依縣市分欄",
    TPE_TREES_NODE: "台北市行道樹與綠地:砍樹爭議與數據、個別地點回報、陳情與監督方法",
    EXEC_OTHER: "衛福以外的行政院部會:經濟財政、內政治安、國防、教育、法務、外交、兩岸、"
                "交通環境、文化媒體,以及院長與內閣",
}
# City lanes that come from a tree node other than 近年市政/<lane>.
_CITY_LANE_NODE = {"行道樹": "近年市政/行道樹與綠地", "弊案": "弊案", "選舉": "2026選舉"}


def view_desc(view: "View", tree: dict[str, str]) -> str:
    return tree.get(view.id) or VIEW_DESC.get(view.id, "")


def lane_descs(view: "View", tree: dict[str, str]) -> dict[str, str]:
    """{lane: description from the 政治 tree} for the lanes that have one."""
    out = {}
    for lane in view.lanes:
        if view.tree_lanes:
            node = f"{view.lane_base}/{lane}" if len(view.lanes) > 1 else view.id
        else:
            node = f"{view.id}/{_CITY_LANE_NODE.get(lane, '近年市政/' + lane)}"
        if tree.get(node):
            out[lane] = tree[node]
        else:                                   # a parent node: list its children instead
            kids = [k.rsplit("/", 1)[1] for k in tree if k.startswith(node + "/")]
            if kids:
                out[lane] = "、".join(kids)
    return out


def _children(tree_nodes: list[str], parent: str) -> list[str]:
    depth = parent.count("/") + 1
    return [n.rsplit("/", 1)[1] for n in tree_nodes
            if n.startswith(parent + "/") and n.count("/") == depth]


def _sub_view(tree_nodes, path: str, title: str, key: str, id_prefix: str) -> View:
    return View(path, title, key, id_prefix, (path,), tuple(_children(tree_nodes, path)),
                True, path)


def all_views(tree_nodes: list[str]) -> list[View]:
    """Every timeline view, given the 政治 tree's node paths (valid_nodes)."""
    views = [city_view(c) for c in CITY_VIEWS]
    if TPE_TREES in tree_nodes:                 # 台北 → 行道樹: lanes = 行道樹與綠地's children
        views.append(View(TPE_TREES_NODE, "台北 行道樹", "台北-行道樹", "行道樹", (TPE_TREES,),
                          tuple(_children(tree_nodes, TPE_TREES)), True, TPE_TREES))
    for sub, short in (("法案", "法案"), ("議事運作", "議事"), ("預算審查", "預算")):
        views.append(_sub_view(tree_nodes, f"台灣/中央/立法院/{sub}", f"立法院 {sub}",
                               f"立法院-{sub}", short))
    views.append(_sub_view(tree_nodes, f"{EXECUTIVE}/衛福", "行政院 衛福", "行政院-衛福", "衛福"))
    others = [c for c in _children(tree_nodes, EXECUTIVE) if c != "衛福"]
    views.append(View(EXEC_OTHER, "行政院 其他", "行政院-其他", "行政院",
                      tuple(f"{EXECUTIVE}/{c}" for c in others), tuple(others), True, EXECUTIVE))
    for name in ("司法", "總統府"):
        views.append(View(f"台灣/中央/{name}", name, name, name, (f"台灣/中央/{name}",),
                          (name,), True, f"台灣/中央/{name}"))
    counties = _children(tree_nodes, OTHER_COUNTIES)
    if counties:                                # overview: one column per county
        views.append(View(OTHER_COUNTIES, "其他縣市", "其他縣市", "其他縣市", (OTHER_COUNTIES,),
                          tuple(counties), True, OTHER_COUNTIES))
    return views + _generic_views(tree_nodes, {v.id for v in views})


TREE_ROOTS = ("中國", "兩岸", "台灣", "國際", "資訊戰與網軍")
SHALLOW_ROOTS = ("中國", "兩岸", "國際", "資訊戰與網軍")   # sidebar stops one level below these
# The sidebar goes one level deeper for 立法院's four parts, 行政院's 衛福/其他 and the counties
# in 其他縣市.
DEEP_PARENTS = ("台灣/中央/立法院", EXECUTIVE, OTHER_COUNTIES)


def sidebar_tree(nodes: list[str]) -> list[str]:
    """Tree paths shown in the sidebar, parents before children. 行政院's children other than
    衛福 are folded into a virtual 行政院/其他 node (their timelines become its lanes)."""
    out = []
    for n in nodes:
        if n.split("/")[0] not in TREE_ROOTS:
            continue
        parent = n.rsplit("/", 1)[0]
        if n.split("/")[0] in SHALLOW_ROOTS and n.count("/") > 1:
            continue                           # e.g. 兩岸/軍事威脅: its children become columns
        if n.count("/") <= 2:
            out.append(n)
            if n == "台灣/地方/台北" and TPE_TREES in nodes:
                out.append(TPE_TREES_NODE)
        elif parent == EXECUTIVE:
            if EXEC_OTHER not in out:              # first 行政院 child: emit 衛福, 其他
                out += [p for p in (f"{EXECUTIVE}/衛福",) if p in nodes] + [EXEC_OTHER]
        elif parent in DEEP_PARENTS:
            out.append(n)
    return out



def _generic_views(tree_nodes: list[str], taken: set[str]) -> list[View]:
    """A timeline for every sidebar leaf that has none yet: its columns are its own (hidden)
    subcategories, or a single column named after it when it has none (like 司法)."""
    shown = sidebar_tree(tree_nodes)
    out = []
    for n in shown:
        if n in taken or any(m.startswith(n + "/") for m in shown):
            continue
        parts = n.split("/")
        key = "-".join(parts)
        kids = _children(tree_nodes, n)
        title = parts[-1] if n.startswith(OTHER_COUNTIES + "/") else " ".join(parts[-2:])
        out.append(View(n, title, key, key, (n,), tuple(kids or [parts[-1]]), True, n))
    return out


def in_view(view: View, path: str) -> bool:
    return any(path == p or path.startswith(p + "/") for p in view.prefixes)


def tree_lane(view: View, paths: list[str]) -> str:
    """The lane a post belongs to in a tree-lane view ("" when filed only at the view root)."""
    if len(view.lanes) == 1:
        return view.lanes[0]
    for p in paths:
        if in_view(view, p) and p.startswith(view.lane_base + "/"):
            child = p[len(view.lane_base) + 1:].split("/")[0]
            if child in view.lanes:
                return child
    return ""


def display_path(path: str) -> str:
    """Sidebar path: 行政院 children other than 衛福 sit under the virtual 行政院/其他 node, and
    台北's 近年市政/行道樹與綠地 under the virtual 台北/行道樹 node."""
    if path == TPE_TREES or path.startswith(TPE_TREES + "/"):
        return TPE_TREES_NODE + path[len(TPE_TREES):]
    if path.startswith(EXECUTIVE + "/") and not path.startswith(f"{EXECUTIVE}/衛福"):
        return f"{EXEC_OTHER}/{path[len(EXECUTIVE) + 1:]}"
    return path


def region_views() -> list[View]:
    """One timeline per region (D27): lanes are the region group's sub-topics; posts are filed at
    <region id>/<sub-topic> (twmemokit/classify.py)."""
    from twmemokit import taxonomy
    out = []
    for r in taxonomy.regions():
        rid = taxonomy.region_id(r)
        out.append(View(rid, r, r, r, (rid,), tuple(taxonomy.lanes(r)), True, rid))
    return out


def load_views() -> list[View]:
    """The timelines to build and show: a site's own (extension hook `views`), else one per region."""
    from twmemokit import ext
    provider = ext.first("views")
    return provider() if provider else region_views()
