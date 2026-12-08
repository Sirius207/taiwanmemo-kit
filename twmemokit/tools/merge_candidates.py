"""Facts that look like the same matter (principles §8.5), for the organizer to merge or mark as different.

    uv run python -m twmemokit.tools.merge_candidates                 # write exports/review/merge-candidates.json, print a count
    uv run python -m twmemokit.tools.merge_candidates --count         # only the number of groups (deploy prepare prints it)
    uv run python -m twmemokit.tools.merge_candidates not-same A B --why "…"   # record that A and B are different matters

A and B are canonical keys or "<report id>#<statement id>". Recorded decisions (paths.MERGE_DECISIONS) are never
proposed again; merged facts share a key and drop out by themselves. Matching rules: twmemokit/fact_match.py."""
from __future__ import annotations

import datetime as dt
import json
import sys

from twmemokit import fact_match, paths

OUT = paths.EXPORTS / "review" / "merge-candidates.json"


def run(count_only: bool = False) -> int:
    units = fact_match.load_units()
    groups = fact_match.clusters(units, fact_match.candidate_pairs(units))
    if count_only:
        print(len(groups))
        return len(groups)
    for g in groups:
        g["members"] = [{"id": m, "text": units[m]["text"][:220], "date": str(units[m]["date"] or ""),
                         "points": units[m]["npoints"], "reports": sorted(units[m]["reports"]), "canon": "#" not in m}
                        for m in g["members"]]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(groups, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(units)} facts; {len(groups)} candidate groups → {OUT}")
    return len(groups)


def not_same(a: str, b: str, why: str) -> None:
    p = paths.MERGE_DECISIONS
    d = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"not_same": []}
    if any({x["a"], x["b"]} == {a, b} for x in d["not_same"]):
        print("already recorded")
        return
    d["not_same"].append({"a": a, "b": b, "why": why, "date": dt.date.today().isoformat()})
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"recorded: {a} ≠ {b}")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["not-same"] and len(a) >= 3:
        not_same(a[1], a[2], a[a.index("--why") + 1] if "--why" in a else "")
    else:
        run("--count" in a)
