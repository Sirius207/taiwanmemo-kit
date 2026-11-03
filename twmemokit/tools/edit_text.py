"""Rewrite one unkeyed statement's text (after new sources refine it): edit(rid, sid, new_text)."""
import json, datetime
from twmemokit import paths
from twmemokit.locks import save_lock
FC = str(paths.FACTCHECKS) + "/"
def edit(rid, sid, text, why="依新增來源修正事實陳述"):
    with save_lock():
        r = json.load(open(FC + rid + ".json"))
        s = next(x for x in r["statements"] if x["id"] == sid)
        s["text"] = text
        r["revisions"] = (r.get("revisions") or []) + [{"date": datetime.datetime.now().isoformat(timespec="seconds"), "change": why}]
        json.dump(r, open(FC + rid + ".json", "w"), ensure_ascii=False, indent=2)
    print("edited", rid, sid)
