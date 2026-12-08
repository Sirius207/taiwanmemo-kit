"""Find facts that are the same matter (principles §8.5: one matter, one key), for the merge-candidate sweep
(twmemokit/tools/merge_candidates.py) and for the check when a report is written (twmemokit/report_io.py).

A fact here is a unit: a canonical fact (timeline/facts.json) with the report statements linked to it, or a report
statement with no key. Two units are a candidate pair when one of these holds and nothing conflicts:

    shared source    they cite the same article and the wording overlaps
    same wording     nearly the same text, dates compatible (within MAX_DAYS, or one is undated)
    same people      a shared actor, dates within MAX_DAYS, and overlapping wording
    same topic       several uncommon terms in common and overlapping wording

Conflicts that rule a pair out: both name a place and no place is shared (election results of two different cities),
both name people and no person is shared (two legislators' attendance records), or both dated more than MAX_DAYS apart
without a shared source (the same kind of case on different days is a different case).

Decisions the organizer made are kept in paths.MERGE_DECISIONS ({"not_same": [{"a", "b", "why", "date"}]}); a pair
decided not the same is never proposed again. A decision names facts by canonical key or "<report id>#<statement id>"
and still applies after either side is linked to another key.
"""
from __future__ import annotations

import datetime as dt
import json
import re
from collections import defaultdict
from itertools import combinations
from pathlib import Path

from twmemokit import paths, profile
from twmemokit.fact_points import point_text

MAX_DAYS = 3
CJK = re.compile(r"[一-鿿]")
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
CASE_NO = re.compile(r"\d{2,3}\s?年度?\s?[一-鿿]{1,4}字第\s?\d+\s?號")
_PLACES = [p for p in (profile.data("lint").get("places") or []) if len(p) >= 2]
PLACE = re.compile("|".join(sorted(map(re.escape, _PLACES), key=len, reverse=True))) if _PLACES else None


def bigrams(t: str) -> set[str]:
    t = "".join(CJK.findall(t or ""))
    return {t[i:i + 2] for i in range(len(t) - 1)}


def trigrams(t: str) -> set[str]:
    t = "".join(CJK.findall(t or ""))
    return {t[i:i + 3] for i in range(len(t) - 2)}


def jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def _date(f: dict) -> dt.date | None:
    for s in (str(f.get("date") or ""), f.get("text") or ""):
        m = DATE.search(s)
        if m:
            try:
                return dt.date.fromisoformat(m.group(0))
            except ValueError:
                pass
    return None


def load_units(fc_dir: Path | None = None, facts_file: Path | None = None) -> dict[str, dict]:
    """id → unit: canonical facts with their linked statements, and statements without a key."""
    fc_dir = Path(fc_dir or paths.FACTCHECKS)
    facts_file = Path(facts_file or paths.FACTS)
    canon = json.loads(facts_file.read_text(encoding="utf-8")) if facts_file.exists() else {}
    units: dict[str, dict] = {}
    for p in sorted(fc_dir.glob("*.json")):
        try:
            r = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(r, dict):
            continue
        rid = r.get("report_id") or p.stem
        for s in r.get("statements") or []:
            ref = f"{rid}#{s.get('id')}"
            k = s.get("key")
            if k:
                u = units.get(k) or units.setdefault(k, make_unit(k, canon.get(k) or s))
                u["aliases"].add(ref)
                u["reports"].add(rid)
                u["ev"] |= set(s.get("evidence") or [])
            else:
                u = make_unit(ref, s)
                u["reports"].add(rid)
                units[ref] = u
    return units


_PERSONS: set[str] | None = None


def persons() -> set[str]:
    """Names of people (kind 人物) in people.yaml, with their aliases: institutions are not compared for 人物不同."""
    global _PERSONS
    if _PERSONS is None:
        try:
            from twmemokit.people import PEOPLE_PATH, load_people
            people, alias = load_people(PEOPLE_PATH)[:2]
            _PERSONS = {n for n, p in people.items() if (p or {}).get("kind", "人物") == "人物"}
            _PERSONS |= {a for a, n in alias.items() if n in _PERSONS}
        except Exception:
            _PERSONS = set()
    return _PERSONS


def make_unit(uid: str, f: dict) -> dict:
    text = f.get("text") or ""
    full = text + " " + " ".join(point_text(p) for p in f.get("points") or [])
    return {"id": uid, "text": text, "date": _date(f), "actors": set(f.get("actors") or []),
            "ev": set(f.get("evidence") or []), "bg": bigrams(text), "tri": trigrams(full),
            "places": set(PLACE.findall(text)) if PLACE else set(), "cases": set(CASE_NO.findall(text)),
            "npoints": len(f.get("points") or []), "aliases": {uid}, "reports": set()}


def load_decisions(path: Path | None = None) -> list[dict]:
    p = Path(path or paths.MERGE_DECISIONS)
    return (json.loads(p.read_text(encoding="utf-8")).get("not_same") or []) if p.exists() else []


def not_same_pairs(decisions: list[dict]) -> set[frozenset]:
    return {frozenset((d["a"], d["b"])) for d in decisions}


def decided(u: dict, v: dict, pairs: set[frozenset]) -> bool:
    return any(frozenset((a, b)) in pairs for a in u["aliases"] for b in v["aliases"])


def conflict(u: dict, v: dict) -> str:
    """Why two facts cannot be the same matter, or ""."""
    if u["places"] and v["places"] and not (u["places"] & v["places"]):
        return "地點不同"
    pu, pv = u["actors"] & persons(), v["actors"] & persons()
    if pu and pv and not (pu & pv):
        return "人物不同"
    if u["cases"] and v["cases"] and not (u["cases"] & v["cases"]):
        return "案號不同"
    if u["date"] and v["date"] and abs((u["date"] - v["date"]).days) > MAX_DAYS and not (u["ev"] & v["ev"]):
        return "日期不同"
    return ""


def pair_reason(u: dict, v: dict, df: dict[str, int] | None = None) -> tuple[str, float] | None:
    """(reason, score) when u and v look like the same matter, else None."""
    if conflict(u, v):
        return None
    j = jaccard(u["bg"], v["bg"])
    shared = len(u["ev"] & v["ev"])
    if shared and (j >= 0.25 or (shared >= 2 and j >= 0.15)):
        return f"同來源 {shared} 筆、用字相近 {j:.2f}", j + 0.1 * shared
    if j >= 0.45:
        return f"用字相近 {j:.2f}", j + 0.2
    act = u["actors"] & v["actors"]
    if act and j >= 0.3:
        return f"同一人物（{'、'.join(sorted(act))}）、日期相近、用字相近 {j:.2f}", j + 0.05
    if df is not None:                 # undated facts too: the conflicts above keep different cases apart
        rare = {g for g in u["tri"] & v["tri"] if 2 <= df.get(g, 0) <= 6}
        if len(rare) >= 6 and jaccard(bigrams(" ".join(u["tri"])), bigrams(" ".join(v["tri"]))) >= 0.12:
            return f"同一主題：共同的少見詞 {len(rare)} 個", 0.25 + 0.03 * min(len(rare), 10)
    return None


def doc_freq(units: dict[str, dict]) -> dict[str, int]:
    df: dict[str, int] = defaultdict(int)
    for u in units.values():
        for g in u["tri"]:
            df[g] += 1
    return df


def candidate_pairs(units: dict[str, dict], decisions: list[dict] | None = None) -> dict[tuple[str, str], tuple[str, float]]:
    """All candidate pairs, without the ones the organizer decided are not the same."""
    pairs = not_same_pairs(decisions if decisions is not None else load_decisions())
    df = doc_freq(units)
    seen: set[tuple[str, str]] = set()
    out = {}
    # only compare units that share something: a source, an actor, a rare term, or a date within MAX_DAYS
    index: dict[str, set[str]] = defaultdict(set)
    for u in units.values():
        for e in u["ev"]:
            index["ev:" + e].add(u["id"])
        for a in u["actors"]:
            index["actor:" + a].add(u["id"])
        for g in u["tri"]:
            if 2 <= df[g] <= 6:
                index["tri:" + g].add(u["id"])
        if u["date"]:
            for k in range(-MAX_DAYS, MAX_DAYS + 1):
                index[f"day:{u['date'] + dt.timedelta(days=k)}"].add(u["id"])
    for ids in index.values():
        if len(ids) > 60:                  # a very common actor or source: too broad to be evidence by itself
            continue
        for a, b in combinations(sorted(ids), 2):
            if (a, b) in seen:
                continue
            seen.add((a, b))
            u, v = units[a], units[b]
            if decided(u, v, pairs):
                continue
            if r := pair_reason(u, v, df):
                out[(a, b)] = r
    return out


def clusters(units: dict[str, dict], pairs: dict[tuple[str, str], tuple[str, float]], join: float = 0.42) -> list[dict]:
    """Groups of candidate pairs: strong pairs join groups, a weak pair stays a group of its own."""
    parent: dict[str, str] = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for (a, b), (_, s) in pairs.items():
        if s >= join:
            parent[find(a)] = find(b)
    for (a, b), (_, s) in pairs.items():
        if s < join and find(a) == a and find(b) == b:
            parent[find(a)] = find(b)
    groups: dict[str, set[str]] = defaultdict(set)
    for a, b in pairs:
        if find(a) == find(b):
            groups[find(a)] |= {a, b}
    out = []
    for members in groups.values():
        ms = sorted(members, key=lambda m: (-("#" not in m), -units[m]["npoints"], -len(units[m]["reports"]), m))
        links = sorted(({"a": a, "b": b, "why": w, "score": round(s, 2)} for (a, b), (w, s) in pairs.items()
                        if a in members and b in members), key=lambda x: -x["score"])
        out.append({"base": ms[0], "members": ms, "links": links, "score": links[0]["score"]})
    return sorted(out, key=lambda c: -c["score"])


def matches_for(new: dict, units: dict[str, dict], decisions: list[dict] | None = None, limit: int = 3) -> list[tuple[str, str]]:
    """Existing facts that a new statement (a dict like a report statement) may repeat: [(id, reason)]."""
    pairs = not_same_pairs(decisions if decisions is not None else load_decisions())
    u = make_unit("(new)", new)
    df = doc_freq(units)
    found = []
    for v in units.values():
        if decided(u, v, pairs) or new.get("key") in v["aliases"]:
            continue
        if r := pair_reason(u, v, df):
            found.append((r[1], v["id"], r[0]))
    return [(i, w) for _, i, w in sorted(found, reverse=True)[:limit]]


NUM = re.compile(r"\d+(?:[.,]\d+)*")
SOURCE_NOTE = re.compile(r"[（(]\s*(?:據|依)[^）)]*[）)]|^(?:據|依)[^，,]{1,30}?(?:報導|說明|新聞稿)，")


def _compatible_dates(d1: str, d2: str) -> bool:
    """Equal dates, or one of them is only a year or month (or missing)."""
    return len(d1) < 10 or len(d2) < 10 or d1 == d2


def near_duplicate_point(new: dict | str, points: list) -> str:
    """The text of an existing timeline point that `new` repeats, or "": dates compatible, every number of the shorter
    one also in the longer one, and nearly the same wording (or the shorter one's wording inside the longer one)."""
    def parts(p):                          # the source note (「（據甲報、乙報）」) is not part of what the point says
        t, d = (p, "") if isinstance(p, str) else (point_text(p), str(p.get("date") or ""))
        return SOURCE_NOTE.sub("", t), d
    t, d = parts(new)
    for o in points:
        ot, od = parts(o)
        short, long_ = (t, ot) if len(t) <= len(ot) else (ot, t)
        if not _compatible_dates(d, od):
            continue
        if not set(NUM.findall(short)) <= set(NUM.findall(long_ + " " + d + " " + od)):
            continue
        a, b = bigrams(short), bigrams(long_)
        if jaccard(a, b) >= 0.6 or (a and len(a & b) / len(a) >= 0.75):
            return ot
    return ""
