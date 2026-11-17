"""Load everything the timeline page needs (shared by /timeline/ and the static export)."""
from __future__ import annotations
from dataclasses import replace
from pathlib import Path
from typing import Callable

from twmemokit import ext, paths, taxonomy
from twmemokit.timeline_build import EVENTS_DIR, TIMELINE_DIR, load_inputs
from twmemokit.timeline_corrections import apply_corrections, load_corrections
from twmemokit.timeline_data import build_payload, post_meta, tree_counts
from twmemokit.timeline_model import CityTimeline, Event, load_city
from twmemokit.topics import normalize
from twmemokit.timeline_sources import load_tiers
from twmemokit.timeline_views import View, display_path, load_views

STATIC_DIR = Path(__file__).resolve().parent / "static" / "timeline"


def region_timelines(timelines, corrections) -> list[tuple[View, CityTimeline]]:
    """One timeline per region (D27): every older view's events (corrections applied), each placed in a region
    with its lane mapped to the region's sub-topic (taxonomy.place / topics.normalize; else 其他). The files
    on disk keep their own views; nothing is rewritten."""
    by_region: dict[str, list[Event]] = {}
    built: dict[str, str] = {}
    shown: set[tuple] = set()                   # (region, sub-topic, posts): overlapping views group the same posts
    counties = set(taxonomy.taiwan_regions())
    for view, tl in timelines:
        events, _ = apply_corrections(tl.events, corrections, lanes=None)   # lanes set on the page are sub-topics
        v_region, v_topic = taxonomy.place(view.id)
        for e in events:
            region, topic = v_region, None
            if view.is_city:                            # fixed city lanes (交通, 行道樹, 弊案 …)
                topic = normalize(region, e.lane)[1]
            elif v_region == "其他縣市" and e.lane in counties:
                region = e.lane                         # 其他縣市's columns are counties
            else:
                region, topic = taxonomy.place(f"{view.lane_base or view.id}/{e.lane}")
                topic = topic or normalize(region, e.lane)[1] or (v_topic if region == v_region else None)
            lane = topic or taxonomy.OTHER_LANE
            key = (region, lane, frozenset(e.post_ids))
            if key in shown:                            # same posts, same column: show the first only
                continue
            shown.add(key)
            by_region.setdefault(region, []).append(replace(e, lane=lane))
            built[region] = max(built.get(region, ""), tl.built_at or "")
    out = []
    for region in taxonomy.regions():
        if region in by_region:
            view = View(taxonomy.region_id(region), region, region, region, (), tuple(taxonomy.lanes(region)), True)
            out.append((view, CityTimeline(region, built[region], [], by_region[region])))
    return out


def timeline_payload(cfg, shot_url: Callable[[str], str | None]) -> dict:
    entries, assignments, text = load_inputs(cfg)
    timelines = [(v, tl) for v in load_views() if (tl := load_city(EVENTS_DIR, v.key)) is not None]
    # extra lanes a site tags city posts with (台灣備忘錄: 台北局處), through the extension hook `timeline_tags`
    tags = ext.first("timeline_tags")
    dept_order, departments = tags(cfg, [tl.city for v, tl in timelines if v.is_city]) if tags else ([], {})
    regions = region_timelines(timelines, load_corrections(TIMELINE_DIR))
    tree = taxonomy.sidebar()
    meta = post_meta(entries, text)
    payload = build_payload(regions, meta, load_tiers(paths.SOURCES), [], shot_url, tree, departments, dept_order)
    for v, _ in regions:                          # descriptions from the taxonomy
        payload["timelines"][v.id].update(desc=taxonomy.desc(v.id), lane_desc=taxonomy.lane_descs(v.title),
                                          depts=bool(departments.get(v.title)))
    by_region = {pid: [taxonomy.region_id(taxonomy.place(p)[0]) for p in ps] for pid, ps in assignments.items()}
    payload["tree_counts"] = tree_counts(tree, by_region)
    payload["total_posts"] = len(meta)                    # unique 政治 posts
    payload["search"] = search_index(tree, meta, by_region)
    return payload


def search_index(tree: list[str], meta: dict, assignments: dict[str, list[str]]) -> list:
    """[[post title, [sidebar node indices], post id], …] for every 政治 post. Each path maps to its
    deepest node shown in the sidebar; the page adds the ancestors when counting matches."""
    index = {n: i for i, n in enumerate(tree)}
    out = []
    for pid, m in meta.items():
        nodes = set()
        for path in assignments.get(pid, []):
            parts = display_path(path).split("/")
            for i in range(len(parts), 0, -1):
                node = "/".join(parts[:i])
                if node in index:
                    nodes.add(index[node])
                    break
        out.append([m.title, sorted(nodes), pid])
    return out
