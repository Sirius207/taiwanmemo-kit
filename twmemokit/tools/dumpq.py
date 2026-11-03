"""Dump queued reports (no statements yet) for writing facts: python dumpq.py <start> <n> [verdicts]"""
import json, glob, sys
from twmemokit import paths
FC = str(paths.FACTCHECKS) + "/"
V = sys.argv[3].split(",") if len(sys.argv) > 3 else ["錯誤", "部分錯誤", "缺乏脈絡"]
SKIP = {l.split()[0] for l in open(paths.SKIP) if l.strip()} if paths.SKIP.exists() else set()   # reports not to write up
q = []
for f in sorted(glob.glob(FC + "*.json")):
    try: r = json.load(open(f))
    except Exception: continue
    if isinstance(r, dict) and "claims" in r and not r.get("statements") and r.get("verdict_tag") in V and r.get("report_id") not in SKIP:
        q.append(r)
q.sort(key=lambda r: (V.index(r["verdict_tag"]), r.get("report_id")))
s, n = int(sys.argv[1]), int(sys.argv[2])
print(f"queue {len(q)}; showing {s}-{s+n-1}")
for r in q[s:s+n]:
    print(f"\n=== {r['report_id']} [{r['verdict_tag']}] {r.get('event_title','')}")
    print("SUM:", r.get("summary", "")[:300])
    for i, c in enumerate(r["claims"]):
        print(f" c{i} [{c.get('verdict')}] {c.get('text','')[:160]}")
        print(f"    EXP: {c.get('explanation','')[:260]}")
        for e in (c.get("evidence") or [])[:4]:
            print(f"    - {e.get('publisher','')}|{e.get('tier','')}|{e.get('url','')[:90]}")
