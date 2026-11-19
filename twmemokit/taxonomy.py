"""Regions and sub-topics (D27): one list for the timelines and the facts page, from the profile's taxonomy.yaml.

A timeline is a region (view id 台灣/中央, 台灣/全國, 台灣/地方/<縣市>, 兩岸, 中國, 國際); its lanes are the
region group's sub-topics. place() puts an older category path (a site's own older category tree, or a timeline
file's view) into a region and sub-topic, so existing data shows on the new timelines without being rewritten.
"""
from __future__ import annotations

from twmemokit import profile
from twmemokit.topics import ABROAD, INFO_FOREIGN, INFO_REGION, INFO_TOPIC, TOPICS, group, normalize

OTHER_LANE = "其他"                 # events whose lane maps to no sub-topic


def _tx() -> dict:
    return profile.data("taxonomy")


def taiwan_regions() -> list[str]:
    return list(((_tx().get("groups") or {}).get("台灣") or {}).get("regions") or [])


def regions() -> list[str]:
    """Every region, in sidebar order: 台灣's (中央, 全國, 縣市…), then 兩岸, 中國, 國際."""
    return taiwan_regions() + [g for g in ABROAD if g in TOPICS]


def region_id(region: str) -> str:
    """The timeline view id (sidebar path) of a region."""
    if region in ABROAD:
        return region
    if region in ("中央", "全國"):
        return f"台灣/{region}"
    return f"台灣/地方/{region}"


def region_of_id(view_id: str) -> str:
    return view_id.rsplit("/", 1)[-1]


def sidebar() -> list[str]:
    """Sidebar paths, parents first: 台灣 → 中央, 全國, 地方 → 縣市; then 兩岸, 中國, 國際."""
    tw = taiwan_regions()
    out = ["台灣"] + [region_id(r) for r in tw if r in ("中央", "全國")]
    local = [region_id(r) for r in tw if r not in ("中央", "全國")]
    if local:
        out += ["台灣/地方"] + local
    return out + [g for g in ABROAD if g in TOPICS]


def lanes(region: str) -> list[str]:
    """A region's timeline lanes: its group's sub-topics, then 其他."""
    return list(TOPICS.get(group(region), {})) + [OTHER_LANE]


def desc(view_id: str) -> str:
    groups = _tx().get("groups") or {}
    return (groups.get(view_id) or {}).get("desc", "") if view_id in groups else ""


def lane_descs(region: str) -> dict[str, str]:
    return dict(TOPICS.get(group(region), {}))


def place(path: str) -> tuple[str, str | None]:
    """An older category path → (region, sub-topic or None). Explicit `nodes:` in taxonomy.yaml first (longest
    prefix), then the region named in the path (縣市, 中央, or the top group) and the first name from the leaf up
    that maps to a sub-topic (aliases)."""
    nodes = _tx().get("nodes") or {}
    for prefix in sorted(nodes, key=len, reverse=True):
        if path == prefix or path.startswith(prefix + "/"):
            reg, top = nodes[prefix]
            return reg, top
    parts = path.split("/")
    if parts[0] == INFO_REGION:
        return ("兩岸" if parts[-1] in INFO_FOREIGN else "全國"), INFO_TOPIC
    tw = set(taiwan_regions())
    region = parts[0] if parts[0] in ABROAD else next((p for p in reversed(parts) if p in tw), "全國")
    for leaf in reversed(parts[1:]):
        r, top = normalize(region, leaf)
        if top:
            return r, top
    return region, None
