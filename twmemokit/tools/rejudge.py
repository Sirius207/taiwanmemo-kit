"""Change a claim's verdict (principles §4, §8.9), with the explanation, claim text or summary that go with it.

    uv run python -m twmemokit.tools.rejudge FILE.json
    # [{"rid", "i", "verdict", "why", "explanation"?, "text"?, "summary": [old, new]?, "drop_evidence": [url]?}, …]

Unlike a wording fix this is a correction: the report gets 「改判：舊 → 新（why）」, which the public 更正紀錄 lists, and a
human confirmation is withdrawn (§8.9). Numbers in the old explanation must still be in the new one, unless the edit
says why they go. Every change is logged with its before and after in timeline/rewrites/rejudge.jsonl.
"""
from __future__ import annotations

import datetime
import json
import re
import sys

from twmemokit import paths
from twmemokit.locks import save_lock  # noqa: E402
from twmemokit.tools.edit_cap import CapReached, check  # noqa: E402
ROOT = paths.ROOT

FC = paths.FACTCHECKS
LOG = paths.REWRITES / "rejudge.jsonl"
NUM = re.compile(r"\d+(?:[.,]\d+)*")
VERDICTS = {"正確", "大致屬實", "事件屬實", "政策屬實", "數據正確", "確實說過", "部分錯誤", "缺乏脈絡", "錯誤", "證據不足",
            "無法確認", "事實釐清", "屬於意見"}


def apply(path: str) -> None:
    now = datetime.datetime.now().isoformat(timespec="seconds")
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with save_lock(), LOG.open("a", encoding="utf-8") as log:
        for e in json.load(open(path, encoding="utf-8")):
            f = FC / f"{e['rid']}.json"
            r = json.load(open(f, encoding="utf-8"))
            try:
                check(e["rid"], r, now)
            except CapReached as err:
                print("REFUSED", err)
                continue
            c = r["claims"][e["i"]]
            if e["verdict"] not in VERDICTS:
                print("REFUSED", e["rid"], e["i"], "不是 §4 的判定", e["verdict"])
                continue
            before = {k: c.get(k) for k in ("verdict", "explanation", "text")} | {"summary": r.get("summary"),
                                                                                 "evidence": [x.get("url") for x in c.get("evidence") or []]}
            if (new := e.get("explanation")) and (lost := sorted(set(NUM.findall(c.get("explanation") or "")) - set(NUM.findall(new)))) \
                    and not e.get("numbers_dropped"):
                print("REFUSED", e["rid"], e["i"], "少了數字", lost, "（確定要拿掉時加 numbers_dropped 說明原因）")
                continue
            old = c["verdict"]
            c["verdict"] = e["verdict"]
            for k in ("explanation", "text"):
                if e.get(k):
                    c[k] = e[k]
            if e.get("summary"):
                a, b = e["summary"]
                if a not in (r.get("summary") or ""):
                    print("REFUSED", e["rid"], "摘要裡找不到", a)
                    continue
                r["summary"] = r["summary"].replace(a, b, 1)
            if e.get("drop_evidence"):
                c["evidence"] = [x for x in c.get("evidence") or [] if x.get("url") not in e["drop_evidence"]]
            r["revisions"] = (r.get("revisions") or []) + [{"date": now, "change": f"改判：{old} → {e['verdict']}（{e['why']}）"}]
            if r.get("checked_by") == "human-confirmed":      # §8.9: a changed verdict withdraws the confirmation
                r["checked_by"] = "ai-draft"
                r["revisions"].append({"date": now, "change": "撤回人工確認：確認後又修改內容"})
            json.dump(r, open(f, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
            after = {k: c.get(k) for k in ("verdict", "explanation", "text")} | {"summary": r.get("summary"),
                                                                                "evidence": [x.get("url") for x in c.get("evidence") or []]}
            log.write(json.dumps({"date": now, "rid": e["rid"], "i": e["i"], "why": e["why"], "before": before, "after": after},
                                 ensure_ascii=False) + "\n")
            print("rejudged", e["rid"], e["i"], old, "→", e["verdict"])


if __name__ == "__main__":
    if len(sys.argv) > 1:
        apply(sys.argv[1])
    else:
        print(__doc__)
