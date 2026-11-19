"""Add a corroborating source to a fact: add(fact_key, url, title, publisher, date).
fact_key is a canonical key (timeline/facts.json) or "<report_id>#<statement id>". The source is
appended to the claim evidence of every report statement for that fact (so the page can show its
title/publisher) and to the fact's own evidence list; the tier follows the outlet (twmemokit/evidence_tiers)."""
import json, glob, datetime, os
from twmemokit import paths
from twmemokit.locks import save_lock
from twmemokit.evidence_tiers import tier_for
FC = str(paths.FACTCHECKS) + "/"; CANON = str(paths.FACTS)

def add(key, url, title, publisher, date="", note="補充交叉比對來源"):
    now = datetime.datetime.now().isoformat(timespec="seconds")
    ev = {"url": url, "title": title, "publisher": publisher, "tier": tier_for(url, "C"), "role": "支持", "date": date}
    hit = 0
    with save_lock():
        canon = json.load(open(CANON)) if os.path.exists(CANON) else {}
        if key in canon:
            if url not in canon[key].setdefault("evidence", []): canon[key]["evidence"].append(url)
            json.dump(canon, open(CANON, "w"), ensure_ascii=False, indent=2)
        rid0, _, sid0 = key.partition("#")
        for f in glob.glob(FC + "*.json"):
            try: r = json.load(open(f))
            except Exception: continue
            if not isinstance(r, dict) or not r.get("statements"): continue
            rid = r.get("report_id") or f.split("/")[-1][:-5]
            ch = False
            for s in r["statements"]:
                if s.get("key") == key or (rid == rid0 and s.get("id") == sid0 and not s.get("key")):
                    if key not in canon and url not in s.setdefault("evidence", []): s["evidence"].append(url)
                    c = r["claims"][(s.get("claims") or [0])[0]]
                    if url not in [e.get("url") for e in c.setdefault("evidence", [])]: c["evidence"].append(ev)
                    ch = True
            if ch:
                r["revisions"] = (r.get("revisions") or []) + [{"date": now, "change": f"{note}：{publisher}"}]
                json.dump(r, open(f, "w"), ensure_ascii=False, indent=2); hit += 1
    print(key, "->", ev["tier"], "reports", hit)
