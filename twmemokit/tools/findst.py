"""Find existing statements mentioning any of the words: python findst.py 詞1 詞2 ..."""
import json, glob, sys
from twmemokit import paths
from twmemokit.fact_points import points_text
FC = str(paths.FACTCHECKS) + "/"
for f in sorted(glob.glob(FC + "*.json")):
    try: r = json.load(open(f))
    except Exception: continue
    for s in (r.get("statements") or []) if isinstance(r, dict) else []:
        if any(w in s.get("text", "") for w in sys.argv[1:]):
            print(f"{r.get('report_id')}#{s['id']} key={s.get('key','')} {s.get('region_topics')} | {s['text'][:120]}")
# also list matching canonical keys
_c = json.load(open(paths.FACTS)) if paths.FACTS.exists() else {}
for k, v in _c.items():
    if any(w in v.get("text", "") or w in points_text(v.get("points")) or w in k for w in sys.argv[1:]):
        print(f"CANON {k} | {v.get('text','')[:110]}")
