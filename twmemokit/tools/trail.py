"""Backfill the search trail of 無法確認／證據不足 claims.

    python3 trail.py dump <start> <n>     # claims still missing search_summary / missing
    from trail import fill; fill({("rid", 2, "claim text prefix"): ("查過：…", "最接近的資料或空字串", "缺什麼")})

Only fills the three reader-facing fields from the existing search_log, explanation and the
report's searches; it never changes a verdict (no re-check)."""
import json
import sys

from twmemokit import paths
from twmemokit.locks import save_lock  # noqa: E402
ROOT = paths.ROOT

FC = paths.FACTCHECKS
TRAIL_VERDICTS = {"無法確認", "證據不足"}


def pending():
    for f in sorted(FC.glob("*.json")):
        if f.name == "policies.json":
            continue
        r = json.loads(f.read_text(encoding="utf-8"))
        for i, c in enumerate(r.get("claims") or []):
            if c.get("verdict") in TRAIL_VERDICTS and not (c.get("search_summary") and c.get("missing")):
                yield r, i, c


def dump(start=0, n=40):
    todo = list(pending())
    print(f"pending {len(todo)}; showing {start}-{start + n - 1}")
    for r, i, c in todo[start:start + n]:
        print(f"\n=== {r['report_id']} #{i} [{c['verdict']}] {c.get('text', '')[:150]}")
        print("  EXP:", (c.get("explanation") or "")[:400])
        pubs = [f"{e.get('publisher')}|{e.get('role', '')}" for e in c.get("evidence") or []]
        if pubs:
            print("  EV:", "、".join(pubs))
        if c.get("search_log"):
            print("  LOG:", " ／ ".join(map(str, c["search_log"]))[:400])
        if r.get("searches"):
            print("  RS:", " ／ ".join(map(str, r["searches"]))[:300])


def fill(rows):
    """rows: {(rid, claim index, claim text prefix): (search_summary, closest_finding, missing)}."""
    done = 0
    with save_lock():
        by_rid = {}
        for (rid, i, prefix), vals in rows.items():
            by_rid.setdefault(rid, []).append((i, prefix, vals))
        for rid, items in by_rid.items():
            p = FC / f"{rid}.json"
            r = json.loads(p.read_text(encoding="utf-8"))
            for i, prefix, (summary, closest, missing) in items:
                c = r["claims"][i]
                assert c.get("text", "").startswith(prefix), (rid, i, "claim text changed", c.get("text", "")[:30])
                assert c["verdict"] in TRAIL_VERDICTS, (rid, i, c["verdict"])
                assert summary and missing, (rid, i, "search_summary and missing are required")
                c.update(search_summary=summary, closest_finding=closest or "", missing=missing)
                done += 1
            p.write_text(json.dumps(r, ensure_ascii=False, indent=2), encoding="utf-8")
    print("filled", done)


if __name__ == "__main__" and sys.argv[1:2] == ["dump"]:
    dump(int(sys.argv[2]) if len(sys.argv) > 2 else 0, int(sys.argv[3]) if len(sys.argv) > 3 else 40)
