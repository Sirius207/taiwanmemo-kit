"""Payload for the facts page (/facts/): one card per real-world fact (who said / proposed / cut / did
what), written from the fact-check reports. The same fact mentioned by several posts is one card:
statements share a `key` (a bill uses `policy:<policy id>`), and the canonical wording for a key lives
in timeline/facts.json. Under each fact: every event and post that mentioned it, how each post's
wording differs, the attributed perspectives and the full report. Pure opinion never gets a card."""
from __future__ import annotations
import hashlib
import json
import re
from collections import Counter
from urllib.parse import urlparse
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
from typing import Callable

from twmemokit import brief, paths, settings, taxonomy
from twmemokit.people import PEOPLE_PATH, load_people, party_at
from twmemokit.timeline_data import _events, load_view_paths
from twmemokit.timeline_corrections import load_corrections
from twmemokit.factcheck import VERDICT_COLORS
from twmemokit.topics import INFO_REGION, INFO_TOPIC, normalize as norm_topic
from twmemokit.facts_lint import placeholder
from twmemokit.fact_points import payload_point, point_strings, private_names
from twmemokit.timeline_sources import load_tiers
from twmemokit.evidence_tiers import D_ROLE, republished_name, tier_for
from twmemokit.sensitivity import CATS as SENS_CATS, FIRM as SENS_FIRM, judicial_text, official_record, score as sens_score

ROOT = paths.ROOT
FACTS_FILE = paths.FACTS
# collaborators' checks of single facts (a site's own import writes them): one JSON object per line,
# {"key": fact key, "reviewer": a pseudonymous id, "date", "text_sha": text_sha() of the fact as checked}
HUMAN_CHECKS = "human_checks.jsonl"      # beside the canon facts file
# URL → Internet Archive copy, written by twmemokit/tools/archive_sources.py; covers sources cited only by a fact
# statement or the fact ledger, which have no report evidence entry to carry archive_url
ARCHIVE_RESULTS = paths.TIMELINE / "archive" / "wayback_results.json"
SOURCES_FILE = paths.SOURCES
HIDE_FILE = paths.HIDE      # facts left out of the public page
REDACT_FILE = paths.REDACT  # private names -> titles on the public page


def public_accounts(people: dict, sources_file: Path = SOURCES_FILE) -> set[str]:
    """Accounts whose name may be shown (design spec §2.1): media in timeline_sources.yaml and the
    `threads` handles of public figures in people.yaml. Every other account shows as 「個人帳號」."""
    media = {a for _, accts in load_tiers(sources_file) for a in accts}
    figures = {str(h).lstrip("@") for p in people.values() for h in ([p.get("threads")] if isinstance(p.get("threads"), str) else p.get("threads") or [])}
    return media | figures


def figure_names(people: dict) -> dict[str, str]:
    """{threads handle: name} for public figures in people.yaml; the public page names them, not their handle."""
    return {str(h).lstrip("@"): name for name, p in people.items()
            for h in ([p.get("threads")] if isinstance(p.get("threads"), str) else p.get("threads") or [])}


HANDLE = re.compile(r"@([A-Za-z0-9._]{2,30})( (?=[^\x00-\x7f]))?")     # + the space before Chinese text


def scrub(text: str, public: set[str]) -> str:
    """Replace @handles of personal accounts in our own text with 「作者」 (media and public-figure
    handles stay); the page never names a personal account."""
    return HANDLE.sub(lambda m: m.group(0) if m.group(1).rstrip(".") in public else "作者", text or "")


def sample_of(r: dict, roundup: bool) -> dict | None:
    """Spot-checked roundup posts carry no overall verdict: {checked, total} (total None when the
    report does not say how many items the post listed)."""
    summary = r.get("summary") or ""
    if "抽查" not in summary and not roundup:
        return None
    checked = len([c for c in r.get("claims") or [] if c.get("verdict") != "屬於意見"]) or len(r.get("claims") or [])
    if (m := re.search(r"抽查\s*(\d+)\s*項", summary)):
        checked = int(m.group(1))
    total = None
    if (m := re.search(r"(\d+)\s*項[裡中]的\s*(\d+)\s*項", summary)):
        total, checked = int(m.group(1)), int(m.group(2))
    elif (m := re.search(r"其餘\s*約?\s*(\d+)\s*項", summary)):          # 「其餘約 49 項未查」 too
        total = checked + int(m.group(1))
    return {"checked": checked, "total": total}


def _archive_map(path: Path) -> dict[str, str]:
    try:
        return {r["url"]: r["archive_url"] for r in json.loads(path.read_text(encoding="utf-8")) if r.get("archive_url")}
    except (OSError, ValueError, TypeError, KeyError):
        return {}


def _site(url: str) -> str:
    """The site a URL belongs to, without www./m./news. style prefixes (news.ltn.com.tw and ltn.com.tw are one site)."""
    host = urlparse(url).hostname or ""
    return re.sub(r"^(?:www|m|news|tw|health|ec)\.", "", host)


def _source(e: dict | None, url: str) -> dict:
    e = e or {}
    return {"url": url, "title": e.get("title") or url, "publisher": republished_name(url) or e.get("publisher") or "",
            "tier": tier_for(url, e.get("tier")), "date": e.get("date") or "",
            "archive_url": e.get("archive_url") or ""}            # Internet Archive copy, if the source was archived


def _post_verdicts(r: dict) -> dict[str, dict]:
    pv = r.get("post_verdicts") or {}
    if isinstance(pv, list):                     # older format: [{post_id, verdict_tag, note}]
        pv = {x.get("post_id"): x for x in pv if isinstance(x, dict)}
    return {k: v for k, v in pv.items() if isinstance(v, dict)}


def _policy(policies: dict, pid: str | None) -> dict | None:
    pol = policies.get(pid or "")
    if not pol:
        return None
    return {"id": pid, "name": pol.get("name", ""), "status": pol.get("status", ""),
            "proposer": pol.get("proposer", ""), "status_as_of": pol.get("status_as_of", ""),
            "history": [{"stage": h.get("stage", ""), "date": h.get("date", ""), "source": h.get("source", ""),
                         "url": h.get("source", "") if str(h.get("source", "")).startswith("http") else ""}
                        for h in pol.get("history") or []]}


PARTY_NAMES = ("國民黨", "民進黨", "民眾黨", "時代力量", "新黨", "台灣基進")
CITIES = ("台北", "新北", "桃園", "台中", "台南", "高雄", "基隆", "新竹", "苗栗", "彰化", "南投", "雲林", "嘉義",
          "屏東", "宜蘭", "花蓮", "台東", "澎湖", "金門", "連江")


def region_of(path: str) -> str:
    """Timeline path -> region chip: 縣市 for 地方 views, 中央, 全國 for other 台灣 views, else the top level."""
    parts = path.split("/")
    if parts[0] == INFO_REGION:                     # not a region (twmemokit/topics.py): foreign accounts are 兩岸, the rest 全國
        return "兩岸" if parts[1:2] == ["境外網軍"] else "全國"
    if parts[:2] == ["台灣", "地方"] and len(parts) > 2:
        city = parts[3] if parts[2] == "其他縣市" and len(parts) > 3 else parts[2]
        return "其他縣市" if city in ("其他縣市", "多縣市或其他") else city
    if parts[:2] == ["台灣", "中央"]:
        return "中央"
    if parts[0] == "台灣":
        return "全國"
    return parts[0]


GENERIC_LANES = {"其他", "言論/其他", "多縣市或其他", "其他縣市"}


def topic_of(path: str, lane: str | None) -> str | None:
    """Subcategory under a region: a sub-timeline's own name (台北/行道樹 -> 行道樹), else the event's lane;
    generic lanes and lanes that only repeat the place name are dropped."""
    parts = path.split("/")
    if parts[0] == INFO_REGION:
        return INFO_TOPIC
    if parts[:2] == ["台灣", "地方"] and len(parts) > 3 and parts[2] != "其他縣市":
        return parts[3]
    if not lane or lane in GENERIC_LANES or lane == region_of(path) or lane in parts:
        return None
    return lane


def norm_pairs(pairs) -> list[tuple[str, str]]:
    """[region, topic] pairs -> the fixed topic names (twmemokit/topics.py); pairs whose topic maps to nothing are dropped."""
    return sorted({x for r, t in pairs if (x := norm_topic(r, t))[1]})


def _place_region(place: str) -> str | None:
    place = place.replace("臺", "台")
    return next((c for c in CITIES if place.startswith(c)), None)


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def _reports(fc_dir: Path):
    for f in sorted(Path(fc_dir).glob("*.json")):
        try:
            r = json.loads(f.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        if isinstance(r, dict) and (r.get("statements") or r.get("claims")):
            yield f.stem, r


def corrected_titles(events: dict[str, dict], timeline_dir: Path) -> dict[str, dict]:
    """The events with the hand-corrected titles (`- title <event id>: …` in the timeline's 手動修正.md) applied,
    so a title fixed for the timeline page is the one the facts page shows too."""
    out = dict(events)
    for cmd, args in load_corrections(Path(timeline_dir)):
        if cmd == "title" and len(args) == 2 and args[0] in out:
            out[args[0]] = {**out[args[0]], "title": args[1]}
    return out


def _own(persp: list[dict], n_statements: int, cites: dict[str, int], actors: list[str], persons: set[str],
         leads: dict[str, set[str]]) -> list[dict]:
    """A report's 各方說法 belong to its event, not to one fact. `own` marks those about this fact, which the page
    puts on its card: the report has only this fact, or the words come from a source this fact cites (`cites`: url ->
    how many facts cite it). A roundup article several facts cite would put everyone's words on every one of them, so
    from such a source only the fact's own actors count (「國民黨立委何雅婷」 for 何雅婷): an accused's denial stays. When the report
    has a fact citing that source with the speaker as its first-named person (`leads`: url -> those names), the words go
    there and not on the facts that name the speaker second."""
    lead = next((a for a in actors if a in persons), None)

    def about(p: dict) -> bool:
        url = (p["source"] or {}).get("url") or ""
        n = cites.get(url, 0)
        who = re.sub(r"（.*?）", "", p.get("who") or "").strip()
        return n == 1 or n > 1 and any(
            (a == who or a in persons and a in who) and (a == lead or a not in leads.get(url, ())) for a in actors)
    return [{**p, "own": n_statements == 1 or about(p)} for p in persp]


def facts_payload(fc_dir: Path, events_dir: Path, view_paths: dict[str, str] | None = None,
                  post_text: Callable[[str], str] | None = None, facts_file: Path = FACTS_FILE,
                  people_path: Path = PEOPLE_PATH, sources_file: Path = SOURCES_FILE,
                  mode: str = "internal", hide_file: Path = HIDE_FILE, redact_file: Path = REDACT_FILE,
                  archive_file: Path = ARCHIVE_RESULTS, reviewers: bool = False, reports=None) -> dict:
    """post_text(post_id) -> the post's own text (from the local index; used only to link claims to
    posts, never shipped). mode "internal" names every account; "public" names only media and public
    figures (design spec §2.1a). reviewers=True (a review copy for collaborators): each public fact also lists
    the pseudonymous ids of the people who checked it, so a signed-in reviewer can find their own. reports=[(id, report)]
    builds the page from those reports instead of every file in fc_dir (report_io checks one report and the ones that
    share its facts before it is written); the 統計 totals then count only them."""
    events, by_post, path_of = _events(events_dir, load_view_paths() if view_paths is None else view_paths)
    events = corrected_titles(events, Path(events_dir).parent)
    policies, canon = _load(Path(fc_dir) / "policies.json"), _load(Path(facts_file))
    people, alias = load_people(people_path)
    public, names = public_accounts(people, sources_file), figure_names(people)
    given = reports is not None
    reports = list(_reports(fc_dir)) if reports is None else [(s, r) for s, r in reports if r.get("statements") or r.get("claims")]
    # headline and publisher of each source: from the reports' claims, else timeline/source_meta.json (sources added
    # only to a canon fact, which stores bare URLs)
    meta_file = Path(fc_dir).parent / "source_meta.json"
    meta = json.loads(meta_file.read_text(encoding="utf-8")) if meta_file.exists() else {}
    ev_all = {u: {"url": u, "title": t} for u, t in meta.items()}
    ev_all.update({e["url"]: e for _, r in reports for c in r.get("claims") or [] for e in c.get("evidence") or []
                   if e.get("url") and (e.get("title") or "").strip()})
    # an outlet's name for a source known only by its URL (source_meta.json stores headlines): the name the reports
    # use most for that site, so a newly added 自由時報 link shows 「自由時報」, not news.ltn.com.tw
    outlets: dict[str, Counter] = {}
    for e in ev_all.values():
        if (e.get("publisher") or "").strip():
            outlets.setdefault(_site(e["url"]), Counter())[e["publisher"].strip()] += 1
    def site_name(u: str) -> str:
        return outlets[_site(u)].most_common(1)[0][0] if outlets.get(_site(u)) else ""
    for u, e in list(ev_all.items()):
        if not (e.get("publisher") or "").strip() and site_name(u):
            ev_all[u] = {**e, "publisher": site_name(u)}
    facts: dict[str, dict] = {}
    n_statements: dict[str, int] = {}              # facts written from each report
    unverified: list[dict] = []                     # 未證實說法: 無法確認／證據不足 claims with their search trail
    for stem, r in reports:
        rid = r.get("report_id") or stem
        claims = r.get("claims") or []
        eids = {e for p in r.get("post_ids", []) for e in by_post.get(p, [])}
        eid = r.get("event_id") if r.get("event_id") in events else min(eids, default=None)
        event = events.get(eid) or {}
        all_eids = eids | ({eid} if eid else set())
        region_topics = norm_pairs((region_of(path_of[e]), t) for e in all_eids if e in path_of
                                   if not (events.get(e) or {}).get("is_roundup")   # a roundup's lane says nothing about each item
                                   if (t := topic_of(path_of[e], (events.get(e) or {}).get("lane"))))
        topics = sorted({t for _, t in region_topics})
        mention_base = {
            "topics": topics, "region_topics": [list(x) for x in region_topics],
            "report_id": rid, "event_id": eid, "event_title": event.get("title") or r.get("event_title", ""),
            "date": event.get("date", ""), "draft": r.get("checked_by") != "human-confirmed",
            # the region timelines the events show on (D27); region_topics above come from the full view path
            "paths": sorted({taxonomy.region_id(region_of(path_of[e])) for e in eids | ({eid} if eid else set()) if e in path_of}),
        }
        sample = sample_of(r, any((events.get(e) or {}).get("is_roundup") for e in all_eids))
        posts = _posts(r, post_text, public, sample, mode, names)
        persp = [{**p, "says": scrub(p.get("says", ""), public), "who": scrub(p.get("who", ""), public), "source": _source(ev_all.get(p["source"]), p["source"]) if p.get("source") else None}
                 for p in r.get("perspectives") or []]
        report = _report(r, claims, posts, sample, public)
        reviews = _reviews(r)
        # what each post claimed: the checked claims taken from that post (claims[].text follow the
        # principles' §1 reading of the post itself), or their 網傳 paraphrase once `public_claim` is filled
        said = {}
        for c in claims:
            if c.get("verdict") == "屬於意見":     # an opinion is not a checkable statement: listing it under the post's
                continue                            # verdict would read as if 本站 endorsed it (「某立委是法盲」 under 事件屬實)
            for cp in claim_posts(c.get("text", ""), posts):    # several posts in an event often say the same thing
                # an unverified claim under a post judged otherwise would read as covered by that verdict
                # (「經理有歧視言行」 under 大致屬實); it stays in the 未證實說法 list instead
                if c.get("verdict") in TRAIL_VERDICTS and cp.get("verdict") in SOUND_VERDICTS:
                    continue
                if cp["post_id"] in (c.get("not_posts") or []):   # matched by wording, but that post doesn't say it
                    continue
                said.setdefault(cp["post_id"], []).append(scrub(c.get("public_claim") or c.get("text", ""), public))
        pv = r.get("post_verdicts") or {}
        posts = [{**{k: v for k, v in p.items() if k != "text"},                   # never ship post text
                  "claims": said.get(p["post_id"]) or ([scrub(own, public)] if (own := (pv.get(p["post_id"]) or {}).get("said")) else [])}
                 for p in posts]                                                    # no claim matched: the post's own 網傳 line
        for i, c in enumerate(claims):
            if c.get("verdict") in TRAIL_VERDICTS and not c.get("private_subject"):
                cp = claim_post(c.get("text", ""), posts)
                unverified.append({
                    "key": f"u:{rid}#{i}", "kind": "unverified", "verdict": c["verdict"],
                    "claim": scrub(c.get("public_claim") or c.get("text", ""), public),
                    **{k: scrub(c.get(k) or "", public) for k in TRAIL_FIELDS},
                    "date": mention_base["date"] or (cp or {}).get("date", "") or "", "event_id": eid,
                    "event_title": mention_base["event_title"], "report_id": rid, "draft": mention_base["draft"],
                    "regions": sorted({rg for rg, _ in region_topics}), "region_topics": mention_base["region_topics"],
                    "topics": topics, "summary": report["summary"],
                    # personal accounts are never linked (design spec 2.1a (1c)); internal builds keep the link
                    "post": {"who": cp["who"], "date": cp["date"], "url": cp["url"] if (mode == "internal" or cp["public"]) else ""} if cp else None,
                })
        n_statements[rid] = len(r.get("statements") or [])
        for s in r.get("statements") or []:
            key = s.get("key") or f"{rid}#{s.get('id')}"
            c = canon.get(key, {})
            base = c or s
            fact = facts.setdefault(key, {
                "key": key, "text": base.get("text", ""), "points": base.get("points", []), "type": base.get("type", "其他"),
                "actors": base.get("actors", []), "date": base.get("date", ""), "place": base.get("place", ""),
                "status": base.get("status", "已證實"), "unverified": base.get("unverified", ""),
                # 說法不一: sources or parties give different figures; the text gives each with who said it (§8.7)
                "disputed": base.get("disputed", ""),
                "sources": [], "policy": _policy(policies, base.get("policy")), "mentions": [],
                # explicit [region, subcategory] pairs written with the fact win over what the events imply
                "explicit_rt": c.get("region_topics") or s.get("region_topics") or [],
                # canonical facts keep their own edit log (timelines, corrections) beside the reports'
                "changes": _changes(c.get("revisions")),
                "review_log": [{"by": "Claude", "kind": "複查", "date": (v.get("date") or "")[:10], "note": v.get("note") or ""}
                               for v in c.get("revisions") or [] if RECHECK.search(v.get("note") or "")],
            })
            if not fact["text"] and base.get("text"):   # read first was a statement linked by key only: take this wording
                fact.update({k: base.get(k, fact[k]) for k in ("text", "points", "type", "actors", "date", "place",
                                                             "status", "unverified", "disputed")})
                fact["explicit_rt"] = fact["explicit_rt"] or s.get("region_topics") or []
            fact["review_log"] += [x for x in reviews if not x.get("key") or x["key"] == key]
            for u in (c.get("evidence") or []) + (s.get("evidence") or []):
                if u not in {x["url"] for x in fact["sources"]}:
                    fact["sources"].append(_source(ev_all.get(u) or {"publisher": site_name(u)}, u))
            fact["mentions"].append({**mention_base, "differs": s.get("differs", []), "posts": posts,
                                     "perspectives": persp, "report": report,
                                     "fact_claims": [i for i in s.get("claims") or [] if isinstance(i, int)]})  # report claims this fact came from
    out = list(facts.values())
    checks = load_human_checks(Path(facts_file).parent / HUMAN_CHECKS)
    for f in out:                                   # a check counts only for the text that was checked
        f["review_log"] += [{"by": "人工", "kind": "確認", "date": (c.get("date") or "")[:10], "note": "", "who": c.get("reviewer") or "整理者"}
                            for c in checks.get(f["key"], []) if not c.get("text_sha") or c["text_sha"] == text_sha(f["text"])]
    archived = _archive_map(Path(archive_file))
    persons = {n for n, e in people.items() if e.get("kind") == "人物"}
    cited = Counter(x["url"] for f in out for x in f["sources"])      # each fact lists a source once
    leads: dict[str, dict[str, set[str]]] = {}                          # report -> url -> first-named person of each fact citing it
    for f in out:
        f["_actors"] = [alias.get(a, a) for a in f["actors"]]
        if lead := next((a for a in f["_actors"] if a in persons), None):
            for m in f["mentions"]:
                for x in f["sources"]:
                    leads.setdefault(m["report_id"], {}).setdefault(x["url"], set()).add(lead)
    for f in out:
        actors = f.pop("_actors")
        for x in f["sources"]:
            x["archive_url"] = x["archive_url"] or archived.get(x["url"], "")
        for m in f["mentions"]:                     # once every report has added its sources
            m["perspectives"] = _own(m["perspectives"], n_statements[m["report_id"]], {x["url"]: cited[x["url"]] for x in f["sources"]},
                                     actors, persons, leads.get(m["report_id"], {}))
        f["mentions"].sort(key=lambda m: m["date"], reverse=True)
        f["last"] = f["mentions"][0]["date"] if f["mentions"] else ""
        when = f["date"] or f["last"]
        parties, f["actor_parties"] = set(), []
        for a in f["actors"]:
            name = alias.get(a, a)
            hit = next((p for p in PARTY_NAMES if name.startswith(p)), None) or party_at(people.get(name), when)[0]
            f["actor_parties"].append({"name": name, "party": hit or ""})     # shown so readers see why a party chip applies
            if hit:
                parties.add(hit)
        f["parties"] = sorted(parties)
        # structured points: actor tags with each one's title on the point's date (twmemokit/fact_points.py)
        f["points"] = [payload_point(p, people, alias, f["date"] or f["last"], set(names.values())) for p in f["points"] or []]
        explicit = [norm_topic(r, t) for r, t in f.pop("explicit_rt")]   # old names map onto the fixed list
        if explicit:
            regions = {r for r, _ in explicit}
            f["region_topics"] = [list(x) for x in sorted({x for x in explicit if x[1]})]
        else:
            regions = {region_of(p) for m in f["mentions"] for p in m["paths"]}
            f["region_topics"] = [list(x) for x in sorted({tuple(x) for m in f["mentions"] for x in m.get("region_topics", [])})]
        if (pr := _place_region(f.get("place") or "")):
            regions.add(pr)
        f["regions"] = sorted(regions)
        # source strength (principles §2.2/§8.1): C sources need an A/B source to cross-check
        tiers = [x["tier"] for x in f["sources"]] + (["A"] if f.get("policy") and any(h["url"] for h in f["policy"]["history"]) else [])
        main = [t for t in tiers if t != "D"]            # D sources are reference only (§2.2): they don't count
        f["needs_sources"] = ("none" if not tiers else "" if any(t in ("A", "B", "中國官方") for t in tiers)
                              else "d_only" if not main else "single" if len(main) == 1 else "c_only")
        f["topics"] = sorted({t for _, t in f["region_topics"]})
        f["reviews"] = review_summary(f.pop("review_log"))    # internal only: public_payload's whitelist drops it
    out.sort(key=lambda f: (f["last"], f["date"]), reverse=True)
    unverified.sort(key=lambda u: u["date"], reverse=True)
    stats = {"posts": len(by_post), "events": len(events),
             **({"reports": len(reports), "from": "", "to": ""} if given else _report_totals(fc_dir))}   # the 統計 dialog's first row
    if mode == "public":
        return {**public_payload(out, public, load_hide(hide_file), load_redact(redact_file), stats, reviewers), "generated": generated()}
    hidden = load_hide_reasons(hide_file)
    people = load_people(PEOPLE_PATH)[0]
    sens_attach(out, people)                        # 敏感度 1–5 on facts and reports (twmemokit/sensitivity.py)
    from twmemokit.tools.panel_log import fact_status, load as panel_load
    panel = panel_load(Path(fc_dir).parent / "reviews" / "panel.jsonl")   # three-role review panel (internal only)
    for f in out:                                   # internal page shows which facts the public page leaves out
        f["risk"] = risk_reasons(f, people)
        f["panel"] = fact_status([m["report_id"] for m in f["mentions"] if m.get("report_id")], panel)
        pk = public_key("f", f["key"])          # takedown.py writes the public key (the one readers report)
        if f["key"] in hidden or pk in hidden:
            f["public_hidden"] = hidden.get(f["key"]) or hidden.get(pk) or "公開版隱藏"
    return {"facts": out, "unverified": unverified, "verdict_colors": VERDICT_COLORS, "mode": mode, "stats": stats,
            "sens_cats": [{"k": k, "label": lbl, "level": lv, "desc": d} for k, lbl, lv, d in SENS_CATS],   # 敏感度 legend
            "generated": generated(),
            "counts": {"facts": len(out), "unverified": len(unverified), "mentions": sum(len(f["mentions"]) for f in out),
                       "drafts": sum(1 for f in out if any(m["draft"] for m in f["mentions"]))}}


# 待人工審 (internal filter): what the lawyer and fact-checker reviews asked a person to read before launch —
# claims judged wrong or unsupported, named people tied to a criminal case, and 2026 candidates
RISK_WRONG = {"錯誤", "部分錯誤", "證據不足"}
RISK_CRIME = re.compile(r"起訴|判刑|判決有罪|定讞|貪污|貪汙|收賄|行賄|詐騙|詐欺|洗錢|性侵|猥褻|性騷|共諜|間諜|洩密|外患|叛國"
                        r"|羈押|收押|偵辦|涉案|黑道|幫派|殺人|毒品|背信|侵占|偽造")


def risk_incumbents() -> set[str]:
    """People running for re-election (config.yaml risk.incumbents); people.yaml lists only 參選人 roles."""
    return set(settings.risk()["incumbents"] or ())


RISK_SINCE = "2025-06"                        # candidate facts from the campaign period


def risk_reasons(f: dict, people: dict[str, dict]) -> list[str]:
    """Why a fact is in the 待人工審 set: 判錯, 人物＋刑案, 2026 候選人 (empty when none applies)."""
    persons = {n for n, e in people.items() if e.get("kind") == "人物"}
    cands = risk_incumbents() | {n for n in persons if any("參選" in (a.get("role") or "") for a in people[n].get("affiliations") or [])}
    actors = set(f.get("actors") or [])
    out = set()
    for m in f.get("mentions") or []:
        claims = (m.get("report") or {}).get("claims") or []
        for i in m.get("fact_claims") or range(len(claims)):
            if i >= len(claims):
                continue
            c = claims[i]
            if c.get("verdict") in RISK_WRONG:
                out.add("判錯")
            if actors & persons and RISK_CRIME.search(f"{c.get('text', '')} {c.get('explanation', '')} {f.get('text', '')}"):
                out.add("人物＋刑案")
            if actors & cands and str(f.get("date") or f.get("last") or "") >= RISK_SINCE:
                out.add("2026 候選人")
    return [r for r in ("判錯", "人物＋刑案", "2026 候選人") if r in out]


def _candidates(people: dict[str, dict]) -> tuple[set[str], set[str]]:
    persons = {n for n, e in people.items() if e.get("kind") == "人物"}
    return persons, risk_incumbents() | {n for n in persons if any("參選" in (a.get("role") or "") for a in people[n].get("affiliations") or [])}


def _judicial_a(c: dict) -> bool:
    return any(e.get("tier") == "A" and official_record(e.get("url") or "") for e in c.get("evidence") or [])


def _judicial_no_ab(jud_claims: list[dict], claims: list[dict], fact_tiers: list[str]) -> bool:
    """A fact with a court or prosecutor claim and no A- or B-tier source anywhere (its own sources or any claim's):
    general media or less, nothing like 中央社 or a judgment. These get a B-tier source first."""
    tiers = set(fact_tiers) | {tier_for(e.get("url") or "", e.get("tier")) for c in claims for e in c.get("evidence") or []}
    return bool(jud_claims) and not tiers & {"A", "B"}


def _waived(c: dict) -> bool:
    return bool(c.get("no_official_record") or c.get("judicial_exempt"))


def sens_attach(facts: list[dict], people: dict[str, dict]) -> None:
    """Internal payload only: `sens` on every fact and on every report a fact cites (shared report dicts get one)."""
    persons, cands = _candidates(people)
    by_report: dict[int, set[str]] = {}
    for f in facts:
        for m in f["mentions"]:
            by_report.setdefault(id(m["report"]), set()).update(f.get("actors") or [])
    for f in facts:
        actors = set(f.get("actors") or [])
        texts, verdicts, tags, tiers = [f.get("text", ""), *(x for p in f.get("points") or [] for x in point_strings(p))], [], set(), [s["tier"] for s in f["sources"]]
        jud_a = False                               # an A-tier record on a claim that states a court or prosecutor step
        jud_claims = []
        for m in f["mentions"]:
            claims = m["report"]["claims"]
            for i in m.get("fact_claims") or range(len(claims)):
                if i < len(claims):
                    texts.append(claims[i]["text"])            # the explanation's background words would flag everything
                    jud_a |= _judicial_a(claims[i])
                    if judicial_text(claims[i]["text"]):
                        jud_claims.append(claims[i])
                    verdicts.append(claims[i]["verdict"])
            verdicts += [p.get("verdict") or "" for p in m["posts"]]
            tags.update(m["report"].get("tags") or [])
        pol = f.get("policy") or {}
        any_a = "A" in tiers or any(e.get("tier") == "A" for m in f["mentions"] for i in (m.get("fact_claims") or [])
                                     if i < len(m["report"]["claims"]) for e in m["report"]["claims"][i]["evidence"])
        f["sens"] = sens_score(texts, named=bool(actors & persons), candidate=bool(actors & cands),
                               campaign=str(f.get("date") or f.get("last") or "") >= RISK_SINCE, kind=f.get("type", ""),
                               tags=tags, tiers=tiers + (["A"] if pol.get("history") else []), verdicts=verdicts,
                               needs_sources=f.get("needs_sources", ""), judicial_a=jud_a,
                               waived=bool(jud_claims) and all(_waived(c) for c in jud_claims),
                               followup=bool(pol) and not re.search(r"三讀|公布|施行|失效|撤回", pol.get("status") or ""))
        f["sens"]["has_a"] = any_a                   # any A-tier source (government, court, legislature): 官方來源（所有分類）
        all_claims = [m["report"]["claims"][i] for m in f["mentions"] for i in (m.get("fact_claims") or range(len(m["report"]["claims"])))
                      if i < len(m["report"]["claims"])]
        if not f["sens"].get("historical") and _judicial_no_ab(jud_claims, all_claims, [s["tier"] for s in f["sources"]]):
            f["sens"]["no_ab"] = True                # 司法案件沒有 B 級以上來源 in the internal filter
        for m in f["mentions"]:
            r = m["report"]
            if "sens" in r:
                continue
            ra = by_report.get(id(r), set())
            rt = [r.get("summary", "")] + [c["text"] for c in r["claims"]]
            rv = [r.get("verdict") or ""] + [c["verdict"] for c in r["claims"]]
            r["sens"] = sens_score(rt, named=bool(ra & persons), candidate=bool(ra & cands),
                                   campaign=str(m.get("date") or "") >= RISK_SINCE, tags=r.get("tags") or [],
                                   tiers=[e["tier"] for c in r["claims"] for e in c["evidence"]], verdicts=rv,
                                   unsourced_firm=any(c["verdict"] in SENS_FIRM and not c["evidence"] for c in r["claims"]),
                                   judicial_a=any(_judicial_a(c) for c in r["claims"]),
                                   waived=all(_waived(c) for c in r["claims"] if judicial_text(c["text"])) and any(judicial_text(c["text"]) for c in r["claims"]))


def _report_totals(fc_dir: Path) -> dict:
    """Every checked report (opinion-only ones too) and the span of the posts' own dates — event dates
    reach back into history, so they say nothing about when the posts were collected."""
    n, dates = 0, []
    for f in Path(fc_dir).glob("*.json"):
        try:
            r = json.loads(f.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        if isinstance(r, dict) and "claims" in r and r.get("post_ids"):
            n += 1
            dates += [str(p.get("posted_at"))[:7] for p in r.get("posts") or [] if p.get("posted_at")]
    dates.sort()
    return {"reports": n, "from": dates[0] if dates else "", "to": dates[-1] if dates else ""}


def _posts(r: dict, post_text, public: set[str], sample: dict | None, mode: str = "internal",
           names: dict[str, str] | None = None) -> list[dict]:
    """Posts of a report, as the page shows them: the account name only for media and public figures
    (others are 「個人帳號」), our own one-line summary instead of the post's text (`text` stays
    internal, for linking claims to posts), and no verdict for spot-checked roundups."""
    pvs, out = _post_verdicts(r), []
    single = len(r.get("post_ids", [])) == 1
    summary = re.sub(r"^[^：:]{1,12}[：:]", "", r.get("summary") or "").strip()
    for p in r.get("posts") or [{"post_id": x} for x in r.get("post_ids", [])]:
        pid = p.get("post_id")
        # a single post takes the report's verdict unless its own entry gives one (an entry with only a note or
        # said line, or an empty verdict, must not blank the verdict out)
        own = {k: x for k, x in (pvs.get(pid) or {}).items() if x}
        v = {**({"verdict_tag": r.get("verdict_tag")} if single else {}), **own}
        tag = "" if sample else v.get("verdict_tag") or ""
        author = p.get("author") or ""
        note = v.get("note") or ""
        if placeholder(note):                  # 「見先前報告」「同上」 say nothing on their own (facts_lint)
            note = ""
        note = scrub(note or (summary if single else ""), public)
        out.append({"post_id": pid, "url": p.get("url") or "", "who": _who(author, public, mode, names or {}),
                    "public": author in public, "date": p.get("posted_at") or "",
                    "text": (post_text(pid) if post_text else "") or "", "sample": sample,
                    "verdict": tag, "color": VERDICT_COLORS.get(tag, "light"), "note": note})
    return out


def _who(author: str, public: set[str], mode: str, names: dict[str, str]) -> str:
    """Internal: @handle. Public: a public figure's name, a media account's @handle, else 「個人帳號」."""
    if not author:
        return "個人帳號"
    if mode == "internal":
        return f"@{author}"
    return names.get(author) or (f"@{author}" if author in public else "個人帳號")


THREADS_URL = re.compile(r"https?://(?:www\.)?threads\.(?:com|net)/\S*")


def _pick(d: dict, keys: tuple[str, ...], clean=None) -> dict:
    return {k: (clean(d[k]) if clean and isinstance(d.get(k), str) else d.get(k)) for k in keys if k in d}


def data_signature(fc_dir: Path, events_dir: Path) -> tuple:
    """What the facts payload is built from: (file count, newest mtime) of the report and event folders, the
    mtimes of the canon facts, roster, sources and public lists, and today's date (for `generated`). The web
    server rebuilds its cached payload only when this changes."""
    def folder(d: Path) -> tuple:
        n, newest = 0, 0.0
        for f in Path(d).glob("*.json"):
            n += 1; newest = max(newest, f.stat().st_mtime)
        return n, newest
    files = (FACTS_FILE, FACTS_FILE.parent / HUMAN_CHECKS, PEOPLE_PATH, SOURCES_FILE, HIDE_FILE, REDACT_FILE, ARCHIVE_RESULTS, Path(fc_dir) / "policies.json")
    return (folder(fc_dir), folder(events_dir), tuple(f.stat().st_mtime if f.exists() else 0 for f in files), generated())


def text_sha(text: str) -> str:
    """Short hash of a fact's text: a human check records it, and a rewrite of the fact no longer matches."""
    return hashlib.sha1((text or "").encode("utf-8")).hexdigest()[:12]


def load_human_checks(path: Path) -> dict[str, list[dict]]:
    """{fact key: [checks]} from human_checks.jsonl; one per reviewer and fact (the latest line wins)."""
    if not Path(path).exists():
        return {}
    latest: dict[tuple[str, str], dict] = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        c = json.loads(line)
        if c.get("key"):
            latest[(c["key"], c.get("reviewer") or "")] = c
    out: dict[str, list[dict]] = {}
    for (key, _), c in latest.items():
        out.setdefault(key, []).append(c)
    return out


def generated() -> str:
    """Export date (Asia/Taipei): the 資料版本 sent with error reports."""
    return datetime.now(ZoneInfo("Asia/Taipei")).date().isoformat()


def public_checks(reviews: list[dict]) -> dict:
    """The public card's 查核 line: when the fact was first checked and re-checked, and whether a person has
    confirmed it. Model names and review notes stay internal; every model is just 「AI」."""
    rows: dict[tuple[str, str], dict] = {}
    for r in reviews:
        by = "人工" if r.get("by") == "人工" else "AI"
        row = rows.setdefault((r.get("kind") or "", by), {"kind": r.get("kind") or "", "by": by, "n": 0, "last": ""})
        row["n"] += r.get("n") or 1
        row["last"] = max(row["last"], r.get("last") or "")
        if r.get("people"):                 # people who checked it; a fact with several reports shows the most
            row["people"] = max(row.get("people", 0), r["people"])
    order = {"初查": 0, "複查": 1, "複核": 2, "確認": 3}
    return {"rows": sorted(rows.values(), key=lambda x: order.get(x["kind"], 9)),
            "confirmed": any(k == "確認" for k, _ in rows)}


def load_hide_reasons(path: Path) -> dict[str, str]:
    """{fact key: reason} from public-hide.txt (one key per line, the reason after `#`)."""
    if not Path(path).exists():
        return {}
    out = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        key, _, rest = line.strip().partition(" ")       # keys contain # (R1#s1): the reason follows a space and #
        out[key] = rest.strip().lstrip("#").strip()
    return out


def load_hide(path: Path) -> set[str]:
    """Fact keys from public-hide.txt (one per line, `#` starts a comment)."""
    return set(load_hide_reasons(path))


def load_redact(path: Path) -> list[tuple[re.Pattern, str]]:
    """public-redact.txt lines `name | replacement | title regex` -> (pattern, replacement); a title
    written just before the name is folded into the replacement so it is not doubled."""
    out = []
    if not Path(path).exists():
        return out
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        name, repl, title = ([x.strip() for x in line.split("|", 2)] + ["", ""])[:3]   # the title regex may contain |
        pre = f"(?:{title})?" if title else ""
        out.append((re.compile(pre + re.escape(name)), repl))
    return out


def public_key(prefix: str, key: str) -> str:
    """Opaque public id of a fact ("f…") or report ("r…"): a raw key can be a post id, which points back at the post."""
    return prefix + hashlib.sha1(key.encode()).hexdigest()[:10]


def public_payload(facts: list[dict], public: set[str], hide: set[str] = frozenset(),
                   redact: list[tuple[re.Pattern, str]] = (), stats: dict | None = None, reviewers: bool = False) -> dict:
    """The public page's payload (design spec §2.1a (0), §2.2), rebuilt from a whitelist so nothing new
    leaks by default: no post ids, report or event ids, Threads links (original posts, claim links,
    report post lists) or 未證實說法 list; fact keys become opaque hashes (post-id keys would point back
    at the post); personal accounts stay 「個人帳號」."""
    def clean(t: str) -> str:
        t = THREADS_URL.sub("", scrub(t, public))
        for pat, repl in redact:
            t = pat.sub(repl, t)
        return t

    def source(x: dict) -> dict:                # headlines too: names of private people are replaced
        return {**_pick(x, ("url", "publisher", "tier", "date", "role", "archive_url")), "title": clean(x.get("title") or "")}

    def citable(x: dict) -> bool:               # evidence on Threads only from media / public-figure accounts
        if "cofacts.tw" in (x.get("url") or ""):     # Cofacts is a lead, never a public source (principles §2.2)
            return False
        m = re.match(r"https?://(?:www\.)?threads\.(?:com|net)/@([^/]+)", x.get("url") or "")
        return not m or m.group(1) in public

    def trail(t: str) -> str:                   # the search record is public; its Cofacts leads are not
        return "".join(x for x in re.split(r"(?<=[；;。])", clean(t)) if not re.search(r"cofacts", x, re.I)).strip("；; ")

    def report(rp: dict) -> dict:
        out = _pick(rp, ("verdict", "color", "sample", "summary", "tags", "checked_at", "checked_by", "updated_at"), clean)
        out["changes"] = [{"date": x["date"], "note": clean(x["note"])} for x in rp.get("changes") or []]
        if b := rp.get("brief"):                 # a source left out of the public page is left out here too: no link
            out["brief"] = {"end": clean(b["end"]),
                            **{k: [{"text": clean(p["text"]), "cites": [_pick(c, ("name", "url")) for c in p["cites"] if citable(c)]}
                                   for p in b[k]] for k in brief.SECTIONS if b.get(k)}}
        out["claims"] = [{**_pick(c, ("text", "verdict", "color", "explanation"), clean), **_pick(c, TRAIL_FIELDS, trail),
                          **({"attack_checked": True} if c.get("attack_checked") else {}),
                          "evidence": [source(e) for e in c.get("evidence") or [] if citable(e)]} for c in rp.get("claims") or []]
        return out

    def mention(m: dict) -> dict:
        return {**_pick(m, ("topics", "region_topics", "event_title", "date", "draft", "paths", "fact_claims"), clean),
                "rkey": public_key("r", m["report_id"]) if m.get("report_id") else "",       # click counts (/hit)
                "differs": [{k: clean(v) if isinstance(v, str) else v for k, v in d.items()} if isinstance(d, dict) else clean(str(d))
                            for d in m.get("differs") or []],
                "posts": [{**_pick(p, ("who", "public", "date", "sample", "verdict", "color", "note"), clean),
                           "claims": [clean(c) for c in p.get("claims") or []]} for p in m.get("posts") or []],
                "perspectives": [{**_pick(p, ("stance", "who", "says"), clean), "own": bool(p.get("own")),
                                  "source": source(p["source"]) if p.get("source") else None} for p in m.get("perspectives") or []],
                "report": report(m.get("report") or {})}

    out = []
    for f in facts:
        if f["key"] in hide or public_key("f", f["key"]) in hide:     # internal key or the public one
            continue
        g = _pick(f, ("text", "points", "type", "actors", "date", "place", "status", "unverified", "disputed", "policy", "last",
                      "actor_parties", "parties", "region_topics", "regions", "needs_sources", "topics"))
        hidden = private_names(f.get("points"))     # private people tagged on a point: never named on the public page

        def fclean(t: str, instead: str = "〇〇〇", hidden: list[str] = hidden) -> str:
            t = clean(t)
            for n in hidden:
                t = t.replace(n, instead)
            return t
        g["text"], g["unverified"] = fclean(g.get("text") or ""), fclean(g.get("unverified") or "")
        g["disputed"] = fclean(g.get("disputed") or "")
        g["points"] = [public_point(x, clean, fclean) for x in g.get("points") or []]
        g["actors"] = [fclean(a) for a in g.get("actors") or [] if a not in hidden]
        g["actor_parties"] = [{**a, "name": fclean(a.get("name", ""))} for a in g.get("actor_parties") or [] if a.get("name") not in hidden]
        g["key"] = public_key("f", f["key"])
        g["checks"] = public_checks(f.get("reviews") or [])
        if reviewers:                           # review copy only: who checked it, as pseudonymous ids
            g["reviewers"] = sorted({w for r in f.get("reviews") or [] if r.get("kind") == "確認" for w in r.get("who") or []})
        g["changes"] = [{"date": x["date"], "note": clean(x["note"])} for x in f.get("changes") or []]
        g["sources"] = [source(x) for x in f.get("sources") or [] if citable(x)]
        g["mentions"] = [mention(m) for m in f.get("mentions") or []]
        out.append(g)
    return {"facts": out, "unverified": [], "verdict_colors": VERDICT_COLORS, "mode": "public",
            "stats": {k: (stats or {}).get(k) for k in ("posts", "events", "reports", "from", "to")},
            "counts": {"facts": len(out), "unverified": 0, "mentions": sum(len(f["mentions"]) for f in out),
                       "drafts": sum(1 for f in out if any(m.get("draft") for m in f["mentions"]))}}


def public_point(p, clean, fclean):
    """A point on the public page: plain points cleaned; structured ones keep only the tags of public figures and
    organisations (no `public` flag, so a point built elsewhere shows no tags), and a private actor's name in the
    point's text becomes its role."""
    if not isinstance(p, dict):
        return fclean(str(p or ""))
    role = fclean(p.get("role") or "")
    tags = [{"label": clean(t.get("label") or ""), "title": clean(t.get("title") or "")} for t in p.get("tags") or []
            if isinstance(t, dict) and t.get("public") is True and t.get("label") and clean(t["label"]) == t["label"]]
    text = fclean(p.get("text") or "", role or "〇〇〇")
    return {"date": str(p.get("date") or ""), "role": role, "tags": tags, "text": text, "side": p.get("side") or "",
            "marks": [m for m in (fclean(m) for m in p.get("marks") or []) if m and m in text], "src": list(p.get("src") or [])}


def _bigrams(t: str) -> set[str]:
    t = "".join(ch for ch in t if ch.isalnum())
    return {t[i:i + 2] for i in range(len(t) - 1)}


def claim_post(claim_text: str, posts: list[dict], min_share: float = 0.35) -> dict | None:
    """The post a claim was taken from: the only post, or the post whose text shares the most of the
    claim's character pairs (at least min_share of them). None when no post clearly matches."""
    if len(posts) == 1:
        return posts[0]
    want = _bigrams(claim_text)
    if not want:
        return None
    best, score = None, 0.0
    for p in posts:
        share = len(want & _bigrams(p.get("text", ""))) / len(want)
        if share > score:
            best, score = p, share
    return best if score >= min_share else None


def claim_posts(claim_text: str, posts: list[dict], min_share: float = 0.35) -> list[dict]:
    """Every post that clearly says the claim (at least min_share of its character pairs), so each of
    them gets its 網傳 line; the best match (claim_post) is always included."""
    best = claim_post(claim_text, posts, min_share)
    if not best:
        return []
    want = _bigrams(claim_text)
    return [p for p in posts if p is best or (want and len(want & _bigrams(p.get("text", ""))) / len(want) >= min_share)]


# the search trail shown for 無法確認／證據不足 claims
# revisions that searched again or corrected something — not wording, tier, field or privacy edits
RECHECK = re.compile(r"交叉比對|重新查核|重查|補查|更正|修正|釐清|時間軸|來源查證|擴大查證|未查證|證據|→")
# revisions shown to readers as 修改紀錄 and on 更正紀錄 (corrections.html): verdict changes, corrected facts and
# added or re-tiered sources. Privacy edits and notes about defendants or victims stay out: the note itself could
# say what was removed or name a company or title (principles §9).
CHANGE = re.compile(r"改判|判定|更正|不符|補上.{0,8}來源|補來源|錯誤|下修|降為|改列|移除不相符")
# a correction note about a person's privacy is left off the public 更正紀錄 (the note itself would reveal what was
# removed); schools and ages under 18 count too, so a minor can't be identified from a note like 「更正年齡為 15 歲」
PRIVATE_NOTE = re.compile(r"隱私|個資|姓名|名字|身分|帳號|下架|§9|被害|受害|未成年|[男女幼學]童|兒子|女兒|外甥|姪|家屬|去識別|死因|自殺|輕生|主嫌|嫌犯|被告|槍手|姓|公司|負責人"
                          r"|國中|國小|高中|高職|學生|校園|幼兒園|托嬰|(?<![\d.])(?:[1-9]|1[0-7])\s*歲")


def _changes(revisions: list[dict] | None) -> list[dict]:
    """Corrections from a revision log, oldest first, one row per (date, note)."""
    out, seen = [], set()
    for v in revisions or []:
        note, date = (v.get("change") or v.get("note") or "").strip(), str(v.get("date") or "")[:10]
        if CHANGE.search(note) and not PRIVATE_NOTE.search(note) and (date, note) not in seen:
            seen.add((date, note))
            out.append({"date": date, "note": note})
    return sorted(out, key=lambda x: x["date"])


MODELS = (("opus-5-5", "Claude Opus 5.5"), ("opus-5", "Claude Opus 5"), ("sonnet-5", "Claude Sonnet 5"))


def _model_name(model: str | None) -> str:
    m = (model or "").lower()
    return next((v for k, v in MODELS if k in m), "Claude" if "claude" in m else (model or "AI"))


WITHDRAWN = "撤回人工確認"       # the tools' revision when a confirmed report is changed (principles §8.9)


def _reviews(r: dict) -> list[dict]:
    """Who checked a report and when (查核 line): the first check, Claude's later re-checks
    from the revision log, reviews by another model (`reviews`), and human checks. A human check is a
    「人工確認」 revision, an entry in `human_checks` ({"reviewer": a pseudonymous id, "date"}; one per person
    who opened the sources and checked the fact), or `checked_by: human-confirmed`. A 「撤回人工確認」 revision
    withdraws every human check before it (§8.9): only checks after the last withdrawal count, and the withdrawal
    itself is none."""
    out = [{"by": _model_name(r.get("model")), "kind": "初查", "date": (r.get("checked_at") or "")[:10], "note": ""}]
    revs = [v for v in r.get("revisions") or [] if isinstance(v, dict)]
    ch_of = lambda v: v.get("change") or v.get("note") or ""   # noqa: E731
    last_out = max((i for i, v in enumerate(revs) if ch_of(v).startswith(WITHDRAWN)), default=-1)
    out_date = revs[last_out].get("date") or "" if last_out >= 0 else ""
    for i, v in enumerate(revs):
        ch = ch_of(v)
        if ch.startswith(WITHDRAWN):
            continue
        if "人工確認" in ch:
            if i > last_out:
                out.append({"by": "人工", "kind": "確認", "date": (v.get("date") or "")[:10], "note": ch,
                            "who": v.get("by") or "整理者"})
        elif RECHECK.search(ch):
            out.append({"by": "Claude", "kind": "複查", "date": (v.get("date") or "")[:10], "note": ch})
    for v in r.get("reviews") or []:                 # `key`: the review covers one fact, not the whole report
        out.append({"by": v.get("by") or "其他模型", "kind": v.get("kind") or "複查", "date": (v.get("date") or "")[:10],
                    "note": v.get("summary") or "", "key": v.get("key") or ""})
    for v in r.get("human_checks") or []:            # a check dated on or before the withdrawal was withdrawn with it
        if not out_date or (v.get("date") or "") > out_date:
            out.append({"by": "人工", "kind": "確認", "date": (v.get("date") or "")[:10], "note": "",
                        "who": v.get("reviewer") or "整理者"})
    if r.get("checked_by") == "human-confirmed" and not any(x["by"] == "人工" for x in out):
        out.append({"by": "人工", "kind": "確認", "date": "", "note": "", "who": "整理者"})
    return out


def review_summary(items: list[dict]) -> list[dict]:
    """One row per (who, kind): how many times, the latest date, the latest few notes and, for human
    checks, how many different people (`people`; reviewer ids are counted, never exported)."""
    rows: dict[tuple, dict] = {}
    for x in sorted(items, key=lambda x: x["date"]):
        row = rows.setdefault((x["by"], x["kind"]), {"by": x["by"], "kind": x["kind"], "n": 0, "last": "", "notes": []})
        row["n"] += 1
        row["last"] = x["date"] or row["last"]
        if x.get("who"):
            row.setdefault("_who", set()).add(x["who"])
        if x["note"] and x["note"] not in row["notes"]:
            row["notes"] = (row["notes"] + [x["note"]])[-3:]
    for row in rows.values():
        if "_who" in row:
            row["who"] = sorted(row.pop("_who"))
            row["people"] = len(row["who"])
    order = {"初查": 0, "複查": 1, "複核": 2, "確認": 3}
    return sorted(rows.values(), key=lambda r: (order.get(r["kind"], 3), r["by"] != "Claude" and not r["by"].startswith("Claude")))


TRAIL_FIELDS = ("search_summary", "closest_finding", "missing")
TRAIL_VERDICTS = ("無法確認", "證據不足")
# a post judged one of these shouldn't list an unverified claim on its 網傳 line (a 部分錯誤 post keeps it: it may be why)
SOUND_VERDICTS = ("正確", "數據正確", "事件屬實", "確實說過", "政策屬實", "大致屬實", "事實釐清")


def _brief(b: dict, public: set[str]) -> dict:
    """The 重點 bullets as the page shows them: names scrubbed like the rest of the report."""
    return {"end": scrub(b["end"], public),
            **{k: [{"text": scrub(p["text"], public), "cites": p.get("cites") or []} for p in b[k]] for k in brief.SECTIONS if b.get(k)}}


def _report(r: dict, claims: list, posts: list[dict], sample: dict | None = None, public: set[str] = frozenset()) -> dict:
    def link(c):
        p = claim_post(c.get("text", ""), posts)
        return {"post_url": p.get("url", ""), "post_author": p.get("who", "")} if p else {"post_url": "", "post_author": ""}
    return {"verdict": r.get("verdict_tag"), "color": VERDICT_COLORS.get(r.get("verdict_tag"), "light"), "sample": sample,
            "summary": scrub(r.get("summary", ""), public), "tags": r.get("tags") or [],
            "checked_at": r.get("checked_at") or "", "checked_by": r.get("checked_by") or "",
            # last revision (corrections, added sources, second-model fixes): shown as 更新於 beside 查核於
            "updated_at": max((str(v.get("date") or "") for v in r.get("revisions") or []), default=""),
            "changes": _changes(r.get("revisions")),
            **({"brief": _brief(b, public)} if (b := brief.current(r)) else {}),
            "claims": [{"text": scrub(c.get("text", ""), public), "verdict": c.get("verdict", ""), **link(c),
                        "color": VERDICT_COLORS.get(c.get("verdict"), "light"), "explanation": scrub(c.get("explanation", ""), public),
                        **{k: scrub(c.get(k) or "", public) for k in TRAIL_FIELDS},
                        **({"attack_checked": True} if c.get("attack_checked") else {}),   # facts_lint.attack_beside_true
                        **{k: c[k] for k in ("no_official_record", "judicial_exempt") if c.get(k)},   # §3.5, internal scores
                        "evidence": [_source(e, e["url"]) | {"role": D_ROLE if tier_for(e["url"], e.get("tier")) == "D" and e.get("role") != "被查核對象"
                                                               else e.get("role", "")}
                                     for e in c.get("evidence") or [] if e.get("url")]}
                       for c in claims]}
