"""Add a corroborating source to a fact: add(fact_key, url, title, publisher, date).
fact_key is a canonical key (timeline/facts.json) or "<report_id>#<statement id>". The source is
appended to the claim evidence of every report statement for that fact (so the page can show its
title/publisher) and to the fact's own evidence list; the tier follows the outlet (twmemokit/evidence_tiers).

Like report_edit's add_evidence, each report changed gets 「補來源：…」 (public 更正紀錄), counts toward its edit cap
(a report at the cap is skipped and named; edit_cap.py) and loses a human confirmation (§8.9); a report the change
would give a new blocking lint problem is skipped too (twmemokit/report_io.py)."""
import copy
import datetime
import glob
import json
import os

from twmemokit import paths
from twmemokit.evidence_tiers import tier_for
from twmemokit.locks import save_lock
from twmemokit.report_io import LintRefused, check_why, write, write_canon
from twmemokit.tools.edit_cap import CapReached, check

FC = str(paths.FACTCHECKS) + "/"
CANON = str(paths.FACTS)


def add(key, url, title, publisher, date="", note="補充交叉比對來源"):
    note = check_why(note)
    now = datetime.datetime.now().isoformat(timespec="seconds")
    ev = {"url": url, "title": title, "publisher": publisher, "tier": tier_for(url, "C"), "role": "支持", "date": date}
    hit = 0
    with save_lock():
        canon = json.load(open(CANON, encoding="utf-8")) if os.path.exists(CANON) else {}
        if key in canon and url not in canon[key].setdefault("evidence", []):
            canon[key]["evidence"].append(url)
            write_canon(CANON, canon)
        rid0, _, sid0 = key.partition("#")
        for f in glob.glob(FC + "*.json"):
            try:
                r = json.load(open(f, encoding="utf-8"))
            except Exception:
                continue
            if not isinstance(r, dict) or not r.get("statements"):
                continue
            rid = r.get("report_id") or f.split("/")[-1][:-5]
            hits = [s for s in r["statements"]
                    if s.get("key") == key or (rid == rid0 and str(s.get("id")) == sid0 and not s.get("key"))]
            if not hits:
                continue
            try:
                check(rid, r, now)
            except CapReached as err:
                print("REFUSED", err)
                continue
            orig = copy.deepcopy(r)
            ch = False
            for s in hits:
                if key not in canon and url not in s.setdefault("evidence", []):
                    s["evidence"].append(url)
                    ch = True
                c = r["claims"][(s.get("claims") or [0])[0]]
                if url not in [e.get("url") for e in c.setdefault("evidence", [])]:
                    c["evidence"].append(ev)
                    ch = True
            if not ch:
                continue
            r["revisions"] = (r.get("revisions") or []) + [{"date": now, "change": f"補來源：{publisher}（{note}）"}]
            if r.get("checked_by") == "human-confirmed":     # §8.9
                r["checked_by"] = "ai-draft"
                r["revisions"].append({"date": now, "change": "撤回人工確認：確認後又修改內容"})
            try:
                write(f, r)
            except LintRefused as err:
                print("REFUSED", err)
                r.clear()
                r.update(orig)
                continue
            hit += 1
    print(key, "->", ev["tier"], "reports", hit)
