"""Independent review (principles §6.4): a checklist of the rules that apply to one report, answered by an agent that
did not write it, and the answers kept in the report's `reviews`.

    uv run python -m twmemokit.tools.review_check list RID           # the 8–12 yes/no questions for this report (JSON)
    uv run python -m twmemokit.tools.review_check save FILE.json     # {"rid", "model", "answers": [{"id", "answer", "why"}]}
    uv run python -m twmemokit.tools.review_check queue [--level 5] [--limit 30]   # reports to review, most sensitive first
    uv run python -m twmemokit.tools.review_check count [--level 4]  # how many reports at that level have no current review

The reviewer reads only the report, its sources and the checklist, never how the report was written. Each answer is
符合, 不符 or 無法判斷 with the reason and, for 不符, where (claim, statement or post). `save` appends
{"by": "獨立複核", "kind": "複核", "date", "model", "result", "items"} to `reviews` with a record-only revision (no edit
cap, no human confirmation withdrawn). A 不符 is fixed with the report tools, not here; a review is current until the
report changes in substance after it (a non-record revision dated later). Nothing is blocked: deploy `prepare` prints
the count (the organizer's choice, 2026-12-10)."""
from __future__ import annotations

import datetime
import json
import re
import sys

from twmemokit import paths
from twmemokit.locks import save_lock
from twmemokit.tools.edit_cap import is_record, record

BY = "獨立複核"
ANSWERS = ("符合", "不符", "無法判斷")
TRUE_V = {"正確", "數據正確", "事件屬實", "確實說過", "政策屬實", "大致屬實", "事實釐清"}
WRONG_V = {"錯誤", "部分錯誤", "缺乏脈絡"}
JUDICIAL = re.compile(r"起訴|判決|判刑|定讞|羈押|偵查|偵辦|檢方|地檢|高檢|法院|不起訴|簽結|他字案|上訴|無罪|緩起訴|搜索|約談")
ACCUSE = re.compile(r"指控|控訴|涉嫌|涉|告發|爆料|質疑|貪|收賄|說謊|造謠|抹黑|失職|違法|弊")
ONE_SIDE = re.compile(r"議員|立委|質詢|記者會|黨團|競選|參選人|陣營")
QUOTE = re.compile(r"^(?:（[^）]{1,6}）)?\s*[^，。；：:「」（）\s]{2,6}(?:[：:]|稱|表示|說)")
CLOSED = re.compile(r"不起訴|簽結|無罪|查無不法")
ROUNDUP = re.compile(r"彙整|抽查")
PRIVATE = re.compile(r"幼兒園|學童|學生|未成年|少女|少年|男童|女童|身亡|死亡|輕生|自殺|病|被害|受害|家屬")


def _texts(r: dict) -> str:
    parts = [r.get("summary") or ""] + [c.get("text", "") + " " + (c.get("explanation") or "") for c in r.get("claims") or []]
    parts += [s.get("text") or "" for s in r.get("statements") or []]
    return " ".join(parts)


def checklist(r: dict) -> list[dict]:
    """8–12 questions {"id", "rule", "q", "where"} for this report: four that always apply, then the ones its content
    calls for (judicial words → §3.5, an accusation → §8.1, a quote → §6.3, …), then general ones to reach eight."""
    claims = list(enumerate(r.get("claims") or []))
    t = _texts(r)
    where = lambda pred: [f"claims[{i}]" for i, c in claims if pred(c)]   # noqa: E731
    qs = [
        ("§4", "每項主張的判定與說明一致，說明寫出依據哪些來源；判定沒有比說明寫的查證範圍更寬。", []),
        ("§0、§8.7", "打開至少兩個附上的來源全文：說明與事實陳述裡的關鍵數字、日期、人名與事件，來源確實這樣寫（不是同主題的另一件事）。", []),
        ("§6.3", "摘要的標籤對應核心主張的判定；每則貼文的判定與註記跟著那則貼文自己說的話。", []),
        ("§8.1", "事實陳述只寫查證後的事實，每句對得到來源；一方的說法寫出是誰說的，沒有寫成本站確認的事。", []),
    ]
    if JUDICIAL.search(t):
        qs.append(("§3.5", "司法程序寫出案件階段（起訴、一審判決尚未確定…），用字照原始文件；確定的屬實類判定除了新聞，附了判決書或檢察署新聞稿。",
                   where(lambda c: JUDICIAL.search(c.get("text", "") + (c.get("explanation") or "")))))
    if CLOSED.search(t):
        qs.append(("§4", "不起訴、簽結、無罪沒有寫成「證實清白」或「對方造謠」。", where(lambda c: CLOSED.search(c.get("explanation") or ""))))
    if ACCUSE.search(t):
        qs.append(("§8.1、§10.4", "對可辨識的人或機關的指控，寫了被指控方的回應（或寫明截至何時查無回應）；沒有推測動機。",
                   where(lambda c: ACCUSE.search(c.get("text", "")))))
    if any(QUOTE.match(c.get("text") or "") or c.get("verdict") == "確實說過" for _, c in claims):
        qs.append(("§3.1、§6.3", "轉述某人的話的主張判「確實說過」，引號內是原話；說明寫出話的內容是否正確另查，沒有讀成本站認可那句話。",
                   where(lambda c: QUOTE.match(c.get("text") or "") or c.get("verdict") == "確實說過")))
    if any(c.get("verdict") in TRUE_V and ONE_SIDE.search(c.get("explanation") or "") for _, c in claims):
        qs.append(("§4", "只有議員、黨團、陣營一方提出的數字或指控，沒有獨立紀錄或被指涉方承認時，沒有判正確、事件屬實或數據正確。",
                   where(lambda c: c.get("verdict") in TRUE_V and ONE_SIDE.search(c.get("explanation") or ""))))
    if any(c.get("verdict") in WRONG_V for _, c in claims):
        qs.append(("§4", "判錯誤、部分錯誤、缺乏脈絡的主張，附了能反駁貼文的紀錄或報導，不是只因為沒找到。", where(lambda c: c.get("verdict") in WRONG_V)))
    if any(c.get("verdict") in ("無法確認", "證據不足") for _, c in claims):
        qs.append(("§0.4、§4", "無法確認、證據不足的主張寫了查過哪裡、還缺什麼；沒有把「沒查到」寫成反駁。",
                   where(lambda c: c.get("verdict") in ("無法確認", "證據不足"))))
    if ROUNDUP.search(r.get("summary") or ""):
        qs.append(("§6.3", "彙整報告寫明抽查了哪幾項、其餘未查；未查的罪名指控沒有讓總判定變成屬實類。", []))
    if PRIVATE.search(t):
        qs.append(("§9", "沒有寫出一般人、未成年人、被害人的姓名或能認出身分的細節（學校班級、單位職級）；死亡寫「身亡」，沒有方式、地點細節與健康狀況。", []))
    for rule, q in (("§6.1", "日期寫的是那一步發生的日子；會變的狀態寫了「截至 YYYY-MM-DD」，是本站查核的日子。"),
                    ("§7", "本站自己的文字用語中立，評價字眼只出現在標明是誰說的引號裡。"),
                    ("§8.3", "只有一般媒體來源的事實寫成「據〇〇報導」；說明點名的媒體都附在來源裡。"),
                    ("§6.0", "報告單獨讀得懂：沒有「見其他報告」「同上」、內部編號或帳號。")):
        if len(qs) >= 8:
            break
        qs.append((rule, q, []))
    return [{"id": i + 1, "rule": rule, "q": q, "where": w} for i, (rule, q, w) in enumerate(qs[:12])]


def current(r: dict) -> dict | None:
    """The latest independent review, if no substantive change came after it."""
    revs = [v for v in r.get("reviews") or [] if v.get("by") == BY]
    if not revs:
        return None
    last = max(revs, key=lambda v: v.get("date") or "")
    later = [v for v in r.get("revisions") or [] if (v.get("date") or "") > (last.get("date") or "") and not is_record(v)]
    return None if later else last


def save(entry: dict, now: str | None = None) -> dict:
    """Append one review to its report. Refuses answers that don't match the checklist."""
    now = now or datetime.datetime.now().isoformat(timespec="seconds")
    p = paths.FACTCHECKS / f"{entry['rid']}.json"
    with save_lock():
        r = json.loads(p.read_text(encoding="utf-8"))
        qs = {q["id"]: q for q in checklist(r)}
        answers = entry.get("answers") or []
        if sorted(a.get("id") for a in answers) != sorted(qs):
            raise ValueError(f"{entry['rid']}: answer every question once (ids {sorted(qs)})")
        bad = [a for a in answers if a.get("answer") not in ANSWERS or not (a.get("why") or "").strip()]
        if bad:
            raise ValueError(f"{entry['rid']}: each answer is one of {ANSWERS} with a reason: {bad[:2]}")
        items = [{**qs[a["id"]], "answer": a["answer"], "why": a["why"].strip(), **({"at": a["where"]} if a.get("where") else {})}
                 for a in sorted(answers, key=lambda a: a["id"])]
        n_bad = sum(a["answer"] == "不符" for a in items)
        review = {"by": BY, "kind": "複核", "date": now, "model": entry.get("model") or "",
                  "result": f"{n_bad} 項不符" if n_bad else "全部符合或無法判斷",
                  "summary": f"獨立複核 {len(items)} 題：{n_bad} 項不符", "items": items}
        r["reviews"] = (r.get("reviews") or []) + [review]
        r["revisions"] = (r.get("revisions") or []) + [record(now, f"寫法：獨立複核紀錄（{len(items)} 題，{n_bad} 項不符，只改紀錄）")]
        p.write_text(json.dumps(r, ensure_ascii=False, indent=2), encoding="utf-8")
    return review


def _facts_by_report(level: int) -> dict[str, int]:
    """report id -> the highest sensitivity among the public facts it backs (facts_data's internal payload)."""
    from twmemokit.facts_data import facts_payload
    from twmemokit.facts_export import EVENTS_DIR
    out: dict[str, int] = {}
    for f in facts_payload(paths.FACTCHECKS, EVENTS_DIR, mode="internal").get("facts") or []:
        s = (f.get("sens") or {}).get("score", 0)
        if s >= level:
            for m in f.get("mentions") or []:
                rid = m.get("report_id")
                if rid:
                    out[rid] = max(out.get(rid, 0), s)
    return out


def queue(level: int = 5) -> list[tuple[int, str]]:
    """(sensitivity, report id) at `level` or above with no current independent review, most sensitive first."""
    rows = []
    for rid, s in _facts_by_report(level).items():
        p = paths.FACTCHECKS / f"{rid}.json"
        if p.exists() and current(json.loads(p.read_text(encoding="utf-8"))) is None:
            rows.append((s, rid))
    return sorted(rows, key=lambda x: (-x[0], x[1]))


def _opt(argv: list[str], name: str, default: int) -> int:
    return int(argv[argv.index(name) + 1]) if name in argv else default


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 1
    cmd = argv[0]
    if cmd == "list":
        r = json.loads((paths.FACTCHECKS / f"{argv[1]}.json").read_text(encoding="utf-8"))
        print(json.dumps({"rid": argv[1], "questions": checklist(r)}, ensure_ascii=False, indent=1))
    elif cmd == "save":
        data = json.loads(open(argv[1], encoding="utf-8").read())
        for e in data if isinstance(data, list) else [data]:
            try:
                v = save(e)
                print("ok", e["rid"], v["result"])
            except (ValueError, FileNotFoundError) as err:
                print("REFUSED", e.get("rid"), err)
    elif cmd == "queue":
        rows = queue(_opt(argv, "--level", 5))
        for s, rid in rows[:_opt(argv, "--limit", len(rows))]:
            print(s, rid)
        print(f"{len(rows)} reports without a current independent review", file=sys.stderr)
    elif cmd == "count":
        print(len(queue(_opt(argv, "--level", 4))))
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
