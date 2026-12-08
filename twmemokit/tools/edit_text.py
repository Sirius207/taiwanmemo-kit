"""Rewrite one unkeyed statement's text (after new sources refine it): edit(rid, sid, new_text, why).

A correction (「更正事實：…」 on the public 更正紀錄), like report_edit's fact_text: it counts toward the edit cap
(edit_cap.py), keeps every number of the old text unless numbers_dropped=True (a wrong number corrected), withdraws a
human confirmation (§8.9), and is refused when it adds a blocking lint problem (twmemokit/report_io.py)."""
import datetime
import json
import re

from twmemokit import paths
from twmemokit.locks import save_lock
from twmemokit.report_io import check_why, write
from twmemokit.tools.edit_cap import check

FC = str(paths.FACTCHECKS) + "/"
NUM = re.compile(r"\d+(?:[.,]\d+)*")


def edit(rid, sid, text, why="依新增來源修正事實陳述", numbers_dropped=False):
    why = check_why(why)
    now = datetime.datetime.now().isoformat(timespec="seconds")
    with save_lock():
        f = FC + rid + ".json"
        r = json.load(open(f, encoding="utf-8"))
        s = next(x for x in r["statements"] if str(x.get("id")) == str(sid))
        before = s.get("text") or ""
        if text == before:
            raise ValueError(f"{rid}#{sid}: text unchanged")
        if (lost := sorted(set(NUM.findall(before)) - set(NUM.findall(text)))) and not numbers_dropped:
            raise ValueError(f"{rid}#{sid}: 少了數字 {lost}（數字寫錯而更正時加 numbers_dropped=True）")
        check(rid, r, now)                                   # edit cap: raises CapReached
        s["text"] = text
        r["revisions"] = (r.get("revisions") or []) + [{"date": now, "change": f"更正事實：{why}"}]
        if r.get("checked_by") == "human-confirmed":         # §8.9
            r["checked_by"] = "ai-draft"
            r["revisions"].append({"date": now, "change": "撤回人工確認：確認後又修改內容"})
        write(f, r)                                          # report_io: LintRefused on a new blocking problem
    print("edited", rid, sid)
