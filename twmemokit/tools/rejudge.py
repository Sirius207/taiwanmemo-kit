"""Change a claim's verdict (principles §4, §8.9), with the explanation, claim text or summary that go with it.

    uv run python -m twmemokit.tools.rejudge FILE.json
    # [{"rid", "i", "verdict", "why", "explanation"?, "text"?, "summary": [old, new]?, "drop_evidence": [url]?,
    #   "search_summary"?}, …]

Unlike a wording fix this is a correction: the report gets 「改判：舊 → 新（why）」, which the public 更正紀錄 lists, and a
human confirmation is withdrawn (§8.9). Numbers in the old explanation must still be in the new one, unless the edit
says why they go. A verdict changes only on a claim with a search record (principles §6.4: 改判有查詢紀錄): its
`search_summary`, `search_log` or `official_search` (judicial_a searched), or a `search_summary` given with the change,
which is added to the claim (where was searched this time and what was found). Every change is logged with its before and after in timeline/rewrites/rejudge.jsonl.

report_edit.py's `verdict` op makes the same change (change() below), so a fix round of wording and verdicts can be one
report_edit run, which counts once against the edit cap.
"""
from __future__ import annotations

import copy
import datetime
import json
from twmemokit.factcheck import VERDICT_COLORS
from twmemokit.tools.report_edit import LABEL
import re
import sys

from twmemokit import paths
from twmemokit.locks import save_lock  # noqa: E402
from twmemokit.tools.edit_cap import CapReached, check  # noqa: E402
from twmemokit.report_io import check_why, gate, remind  # noqa: E402
ROOT = paths.ROOT

FC = paths.FACTCHECKS
LOG = paths.REWRITES / "rejudge.jsonl"
NUM = re.compile(r"\d+(?:[.,]\d+)*")
VERDICTS = {"正確", "大致屬實", "事件屬實", "政策屬實", "數據正確", "確實說過", "部分錯誤", "缺乏脈絡", "錯誤", "證據不足",
            "無法確認", "事實釐清", "屬於意見"}


def _state(r: dict, c: dict) -> dict:
    return {k: c.get(k) for k in ("verdict", "explanation", "text")} | {"summary": r.get("summary"),
                                                                       "evidence": [x.get("url") for x in c.get("evidence") or []]}


SEARCH_FIELDS = ("search_summary", "search_log", "official_search")


def has_search_record(c: dict) -> bool:
    """Where the claim was searched is on record: its search summary, its search log, or a judicial_a search."""
    return any(c.get(k) for k in SEARCH_FIELDS)


def change(r: dict, e: dict, now: str) -> tuple[dict, dict, str]:
    """Rejudge claim e["i"] of report r in place: {"i", "verdict", "why", "explanation"?, "text"?, "summary": [old, new]?,
    "drop_evidence": [url]?, "numbers_dropped"?, "search_summary"?}. A claim with no search record needs `search_summary`. Everything is checked before anything changes (ValueError: nothing
    written). A summary whose label changes moves the overall verdict and colour with it (its own 「改判：總判定」
    revision). Returns (before, after, note) — the caller adds the note as a revision, withdraws a human confirmation
    (§8.9) and logs the change (log_line). Shared by apply() and report_edit's `verdict` op."""
    c = r["claims"][e["i"]]
    if e["verdict"] not in VERDICTS:
        raise ValueError(f"不是 §4 的判定 {e['verdict']}")
    if e["verdict"] == c.get("verdict"):        # already this verdict (a run applied twice); wording goes through `explanation`
        raise ValueError(f"判定已經是 {e['verdict']}（already applied?）")
    if (new := e.get("explanation")) and (lost := sorted(set(NUM.findall(c.get("explanation") or "")) - set(NUM.findall(new)))) \
            and not e.get("numbers_dropped"):
        raise ValueError(f"少了數字 {lost}（確定要拿掉時加 numbers_dropped 說明原因）")
    if e.get("summary") and e["summary"][0] not in (r.get("summary") or ""):
        raise ValueError(f"摘要裡找不到 {e['summary'][0]}")
    searched = (e.get("search_summary") or "").strip()
    if not searched and not has_search_record(c):
        raise ValueError("這則主張沒有查詢紀錄（search_summary、search_log、official_search）：改判要附 search_summary，"
                         "寫這次查了哪裡、找到什麼（原則 §6.4）")
    before = _state(r, c)
    old = c["verdict"]
    c["verdict"] = e["verdict"]
    for k in ("explanation", "text"):
        if e.get(k):
            c[k] = e[k]
    if e.get("summary"):
        a, b = e["summary"]
        before_label = LABEL.match(r.get("summary") or "")
        r["summary"] = r["summary"].replace(a, b, 1)
        after_label = LABEL.match(r["summary"])
        if after_label and after_label.group(1) in VERDICT_COLORS and (not before_label or before_label.group(1) != after_label.group(1)):
            r["verdict_tag"] = after_label.group(1)          # the overall verdict follows the summary's label
            r["color"] = VERDICT_COLORS[after_label.group(1)]
            r["revisions"] = (r.get("revisions") or []) + [{"date": now, "change": f"改判：總判定 {before_label.group(1) if before_label else '（無）'} → {after_label.group(1)}（{e['why']}）"}]
    if searched:
        c["search_summary"] = f"{c['search_summary']}；{searched}" if (c.get("search_summary") or "").strip() else searched
    if e.get("drop_evidence"):
        c["evidence"] = [x for x in c.get("evidence") or [] if x.get("url") not in e["drop_evidence"]]
    return before, _state(r, c), f"改判：{old} → {e['verdict']}（{e['why']}）"


def log_line(now: str, rid: str, i: int, why: str, before: dict, after: dict) -> str:
    return json.dumps({"date": now, "rid": rid, "i": i, "why": why, "before": before, "after": after}, ensure_ascii=False) + "\n"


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
            orig = copy.deepcopy(r)
            try:
                check_why(e.get("why"))
                before, after, note = change(r, e, now)
                gate(e["rid"], orig, r)                  # report_io: no new blocking lint problem
            except ValueError as err:
                print("REFUSED", e["rid"], e["i"], err)
                continue
            r["revisions"] = (r.get("revisions") or []) + [{"date": now, "change": note}]
            if r.get("checked_by") == "human-confirmed":      # §8.9: a changed verdict withdraws the confirmation
                r["checked_by"] = "ai-draft"
                r["revisions"].append({"date": now, "change": "撤回人工確認：確認後又修改內容"})
            json.dump(r, open(f, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
            log.write(log_line(now, e["rid"], e["i"], e["why"], before, after))
            print("rejudged", e["rid"], e["i"], before["verdict"], "→", e["verdict"])
            remind(e["rid"], orig, r)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        apply(sys.argv[1])
    else:
        print(__doc__)
