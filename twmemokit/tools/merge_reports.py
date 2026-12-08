"""Merge two reports that cover the same posts or event into one (a person decided they are the same matter).

    uv run python -m twmemokit.tools.merge_reports KEEP DROP --why "..." [--same-claim J=I …] [--same-statement S=T …]

Into KEEP go DROP's posts (no duplicates), the post verdicts KEEP lacks, the claims whose text KEEP doesn't have
(appended, so KEEP's claim numbers stay), its statements (claim numbers remapped; a statement with the same `key` as
one in KEEP, the same text, or named with --same-statement is merged: sources and claims together) and its
searches and fetches. --same-claim J=I says DROP's claim J is KEEP's claim I in other words (not added). KEEP's summary and verdicts stay:
reconcile them afterwards with report_edit.py / rejudge.py. KEEP gets one wording revision (nothing is withdrawn) and
the run counts as one edit (edit_cap.py). DROP's file moves to factchecks/superseded/; the before and after go to
timeline/rewrites/merges.jsonl.

Keys that named DROP's facts change: `DROP#<sid>` becomes `KEEP#<new sid>` and `u:DROP#<i>` becomes `u:KEEP#<new i>`;
the run prints them, so hide lists, reviews and confirmations that use the old keys can be updated by hand.
"""
from __future__ import annotations

import argparse
import copy
import datetime
import json
import re
import shutil
import sys

from twmemokit import paths
from twmemokit.locks import save_lock
from twmemokit.tools.edit_cap import CapReached, check
from twmemokit.report_io import LintRefused, gate, remind

FC = paths.FACTCHECKS
LOG = paths.REWRITES / "merges.jsonl"


def _union(a: list, b: list) -> list:
    seen = {json.dumps(x, ensure_ascii=False, sort_keys=True) for x in a}
    out = list(a)
    for x in b:
        if (k := json.dumps(x, ensure_ascii=False, sort_keys=True)) not in seen:
            seen.add(k)
            out.append(x)
    return out


def _brief(r: dict) -> dict:
    return {"posts": len(r.get("post_ids") or []), "claims": len(r.get("claims") or []),
            "statements": len(r.get("statements") or []), "post_verdicts": len(r.get("post_verdicts") or {}),
            "summary": r.get("summary"), "verdict_tag": r.get("verdict_tag")}


def merge(keep: dict, drop: dict, why: str, now: str, same_claims: dict[int, int] | None = None,
          same_statements: dict[str, str] | None = None) -> dict:
    """Merge drop into keep in place; returns what moved: {"posts", "post_verdicts", "claims": {drop i: keep i},
    "same_claims": [drop i already in keep], "statements": {drop sid: keep sid}, "merged_statements": [key]}.
    same_claims / same_statements name a DROP claim or statement that is KEEP's in other words: it is not added
    (a statement's sources and claims join KEEP's); word-for-word equal claims and statements are found by themselves."""
    same_claims, same_statements = same_claims or {}, same_statements or {}
    if bad := [i for i in same_claims.values() if not 0 <= i < len(keep.get("claims") or [])]:
        raise ValueError(f"KEEP has no claim {bad}")
    if bad := [s for s in same_statements.values() if s not in {str(x.get("id")) for x in keep.get("statements") or []}]:
        raise ValueError(f"KEEP has no statement {bad}")
    out: dict = {"posts": [], "post_verdicts": [], "claims": {}, "same_claims": [], "statements": {}, "merged_statements": []}
    for pid in drop.get("post_ids") or []:
        if pid not in (keep.setdefault("post_ids", [])):
            keep["post_ids"].append(pid)
            out["posts"].append(pid)
    have = {p.get("post_id") for p in keep.get("posts") or []}
    keep["posts"] = (keep.get("posts") or []) + [p for p in drop.get("posts") or [] if p.get("post_id") not in have]
    pv = keep.setdefault("post_verdicts", {})
    for pid, v in (drop.get("post_verdicts") or {}).items():
        if pid not in pv:
            pv[pid] = v
            out["post_verdicts"].append(pid)

    claims = keep.setdefault("claims", [])
    for j, c in enumerate(drop.get("claims") or []):
        i = same_claims[j] if j in same_claims else next((i for i, x in enumerate(claims) if x.get("text") == c.get("text")), None)
        if i is None:
            claims.append(c)
            i = len(claims) - 1
        else:
            out["same_claims"].append(j)
        out["claims"][j] = i

    sts = keep.setdefault("statements", [])
    by_key = {s["key"]: s for s in sts if s.get("key")}
    nums = [int(m.group(1)) for s in sts if (m := re.fullmatch(r"s(\d+)", str(s.get("id") or "")))]
    n = max(nums, default=0)
    for s in drop.get("statements") or []:
        s = dict(s)
        s["claims"] = [out["claims"][x] if isinstance(x, int) and x in out["claims"] else x for x in s.get("claims") or []]
        t = (by_key.get(s["key"]) if s.get("key") else None) \
            or (next(x for x in sts if str(x.get("id")) == same_statements[str(s.get("id"))]) if str(s.get("id")) in same_statements else None) \
            or (next((x for x in sts if not x.get("key") and not s.get("key") and x.get("text") == s.get("text")), None))
        if t is not None:
            t["evidence"] = list(dict.fromkeys((t.get("evidence") or []) + (s.get("evidence") or [])))
            t["claims"] = list(dict.fromkeys((t.get("claims") or []) + s["claims"]))
            if s.get("key"):
                out["merged_statements"].append(s["key"])
            else:
                out["statements"][s.get("id")] = t.get("id")
            continue
        n += 1
        old, s["id"] = s.get("id"), f"s{n}"
        out["statements"][old] = s["id"]
        sts.append(s)
        if s.get("key"):
            by_key[s["key"]] = s

    keep["searches"] = _union(keep.get("searches") or [], drop.get("searches") or [])
    keep["fetches"] = _union(keep.get("fetches") or [], drop.get("fetches") or [])
    keep["revisions"] = (keep.get("revisions") or []) + [
        {"date": now, "change": f"寫法：合併同一事件的另一份查核報告（{why}）"}]
    return out


def run(keep_id: str, drop_id: str, why: str, same_claims: dict[int, int] | None = None,
        same_statements: dict[str, str] | None = None) -> dict:
    if keep_id == drop_id:
        sys.exit("REFUSED: KEEP and DROP are the same report")
    if keep_id in why or drop_id in why:            # the revision note is public (更正紀錄): no report or post ids
        sys.exit("REFUSED: --why is shown to readers; leave the report ids out")
    kf, df = FC / f"{keep_id}.json", FC / f"{drop_id}.json"
    now = datetime.datetime.now().isoformat(timespec="seconds")
    with save_lock(FC / ".save.lock"):
        for f in (kf, df):
            if not f.exists():
                sys.exit(f"REFUSED: no report {f.stem}")
        target = FC / "superseded" / f"{drop_id}.json"
        if target.exists():
            sys.exit(f"REFUSED: {target} already exists")
        keep, drop = (json.loads(f.read_text(encoding="utf-8")) for f in (kf, df))
        try:
            check(keep_id, keep, now)
        except CapReached as err:
            sys.exit(f"REFUSED {err}")
        before = {"keep": _brief(keep), "drop": _brief(drop)}
        before_keep, drop_orig = copy.deepcopy(keep), copy.deepcopy(drop)
        try:
            out = merge(keep, drop, why, now, same_claims, same_statements)
        except ValueError as err:
            sys.exit(f"REFUSED: {err}")
        try:
            gate(keep_id, before_keep, keep, others=[drop_orig])     # report_io: no new blocking lint problem
        except LintRefused as err:
            sys.exit(f"REFUSED {err}")
        kf.write_text(json.dumps(keep, ensure_ascii=False, indent=2), encoding="utf-8")
        remind(keep_id, before_keep, keep, others=[drop_orig])
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(df), str(target))
        LOG.parent.mkdir(parents=True, exist_ok=True)
        with LOG.open("a", encoding="utf-8") as log:
            log.write(json.dumps({"date": now, "keep": keep_id, "drop": drop_id, "why": why, "moved": out,
                                  "before": before, "after": _brief(keep)}, ensure_ascii=False) + "\n")
    print(f"merged {drop_id} → {keep_id}; {drop_id} moved to {target}")
    print(f"  posts added: {out['posts'] or '—'}; post verdicts added: {out['post_verdicts'] or '—'}")
    print("  claims: " + ", ".join(f"{j}→{i}" + (" (already in KEEP)" if j in out["same_claims"] else "") for j, i in out["claims"].items()))
    print("  statements: " + (", ".join(f"{a}→{b}" for a, b in out["statements"].items()) or "—")
          + (f"; merged by key: {out['merged_statements']}" if out["merged_statements"] else ""))
    print("  keys renamed (update hide lists, reviews, confirmations by hand):")
    keyed = {s.get("id") for s in drop.get("statements") or [] if s.get("key")}     # a canonical key doesn't change
    for a, b in out["statements"].items():
        if a not in keyed:
            print(f"    {drop_id}#{a} → {keep_id}#{b}")
    for j, i in out["claims"].items():
        print(f"    u:{drop_id}#{j} → u:{keep_id}#{i}")
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("keep")
    ap.add_argument("drop")
    ap.add_argument("--why", required=True)
    ap.add_argument("--same-claim", action="append", default=[], metavar="J=I",
                    help="DROP's claim J is KEEP's claim I in other words (repeatable)")
    ap.add_argument("--same-statement", action="append", default=[], metavar="SID=SID",
                    help="DROP's statement is KEEP's statement about the same matter (repeatable)")
    a = ap.parse_args()
    run(a.keep, a.drop, a.why, {int(x.split("=")[0]): int(x.split("=")[1]) for x in a.same_claim},
        dict(x.split("=", 1) for x in a.same_statement))
