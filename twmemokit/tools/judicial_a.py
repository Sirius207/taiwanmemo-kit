"""Judicial claims that need an A-tier record (principles §3.5): a firm 屬實-type verdict on a court or prosecutor
step backed only by media.

    uv run python -m twmemokit.tools.judicial_a            # list the queue: report#claim, verdict, text, tiers
    uv run python -m twmemokit.tools.judicial_a --json F   # the queue as JSON (with explanation and evidence)

Each claim is 未查 until searched(rid, i, where, result) records an actual search (the release lists of
official_releases.py, then site-limited searches, FJUD/psue by hand); downgrade() refuses a claim with no record.

In Python: add(rid, i, url, title, publisher, date) attaches a judgment, ruling or prosecutors' release to claim i of
report rid (and to the facts written from that claim); downgrade(rid, i, note) sets 證據不足 when none was found.
"""
from __future__ import annotations

import datetime
import glob
import json
import sys
from pathlib import Path

from twmemokit import paths
from twmemokit.locks import save_lock  # noqa: E402
from twmemokit.evidence_tiers import tier_for  # noqa: E402
from twmemokit.facts_lint import judicial_without_a  # noqa: E402
from twmemokit.tools.edit_cap import check, record  # noqa: E402
from twmemokit.report_io import write  # noqa: E402
ROOT = paths.ROOT

FC = paths.FACTCHECKS
CANON = paths.FACTS
NO_A = "目前只見媒體報導，尚未找到判決書或檢察署新聞稿"


def _reports():
    for f in sorted(glob.glob(str(FC / "*.json"))):
        try:
            r = json.load(open(f, encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(r, dict) and r.get("claims"):
            yield f, r


def queue() -> list[dict]:
    out = []
    for _, r in _reports():
        rid = r.get("report_id")
        for i, c in enumerate(r["claims"]):
            if judicial_without_a(c):
                out.append({"rid": rid, "i": i, "verdict": c["verdict"], "text": c.get("text", ""),
                            "explanation": c.get("explanation", ""), "date": (r.get("key_dates") or [""])[0] if isinstance(r.get("key_dates"), list) else "",
                            "evidence": [{"url": e.get("url"), "title": e.get("title"), "tier": tier_for(e.get("url") or "", e.get("tier"))}
                                         for e in c.get("evidence") or []],
                            # 未查 until searched() records a search; a claim is never "not found" without one
                            "search": c.get("official_search") or None})
    return out


def _edit(rid: str, fn, withdraw: bool = True, record_only: bool = False) -> None:
    now = datetime.datetime.now().isoformat(timespec="seconds")
    with save_lock():
        for f, r in _reports():
            if r.get("report_id") == rid:
                if not record_only:                 # a search record is not counted (edit_cap.RECORD_OPS)
                    check(rid, r, now)              # edit cap (twmemokit/tools/edit_cap.py): raises CapReached
                note = fn(r, now)
                r["revisions"] = (r.get("revisions") or []) + [record(now, note) if record_only else {"date": now, "change": note}]
                if withdraw and r.get("checked_by") == "human-confirmed":   # §8.9: a changed verdict withdraws the confirmation
                    r["checked_by"] = "ai-draft"
                    r["revisions"].append({"date": now, "change": "撤回人工確認：確認後又修改內容"})
                write(f, r)                         # report_io: refused (LintRefused) if it adds a blocking lint problem
                return
    raise KeyError(rid)


def add(rid: str, i: int, url: str, title: str, publisher: str, date: str = "") -> None:
    """Attach an A-tier record to claim i and to the facts written from it."""
    ev = {"url": url, "title": title, "publisher": publisher, "tier": tier_for(url, "A"), "role": "支持", "date": date}
    assert ev["tier"] == "A", f"{url} is tier {ev['tier']}, not A"

    def fn(r, now):
        c = r["claims"][i]
        if url not in [e.get("url") for e in c.setdefault("evidence", [])]:
            c["evidence"].insert(0, ev)
        canon = json.load(open(CANON, encoding="utf-8")) if CANON.exists() else {}
        for s in r.get("statements") or []:
            if i in (s.get("claims") or []):
                if s.get("key") in canon:
                    if url not in canon[s["key"]].setdefault("evidence", []):
                        canon[s["key"]]["evidence"].append(url)
                elif url not in s.setdefault("evidence", []):
                    s["evidence"].append(url)
        json.dump(canon, open(CANON, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        return f"補 A 級官方來源（§3.5）：{publisher}"
    _edit(rid, fn, withdraw=False)            # a stronger source changes no wording or verdict


def exempt(rid: str, i: int, reason: str) -> None:
    """Not a court or prosecutor step (a bill, history, a foreign police action): §3.5 does not apply."""
    def fn(r, now):
        r["claims"][i]["judicial_exempt"] = reason
        return f"§3.5 不適用：{reason}"
    _edit(rid, fn, withdraw=False)            # a note on scope changes no wording or verdict


def no_record(rid: str, i: int, reason: str) -> None:
    """A courtroom event or similar step with no public official document: needs one B-tier source or two independent
    general-media outlets instead (§3.5), checked by facts_lint.judicial_detail_thin."""
    def fn(r, now):
        r["claims"][i]["no_official_record"] = reason
        return f"§3.5 不會有官方文件：{reason}"
    _edit(rid, fn, withdraw=False)


def searched(rid: str, i: int, where: str, result: str) -> None:
    """Record that this claim was actually searched (which lists, sites or queries) and what turned up. Required
    before downgrade(): a claim nobody searched is 未查, not 查無 (claims bulk-marked 「找不到」 have often had
    releases in the courts' list)."""
    def fn(r, now):
        r["claims"][i]["official_search"] = {"date": now[:10], "where": where, "result": result}
        return f"§3.5 官方來源查詢紀錄：{result}"
    _edit(rid, fn, withdraw=False, record_only=True)   # a record of a search: not counted against the edit cap


def downgrade(rid: str, i: int, why: str = "") -> None:
    """No A-tier record found: the claim becomes 證據不足 with the §3.5 sentence. Refused without a search record."""
    def fn(r, now):
        if not (r["claims"][i].get("official_search") or {}).get("where"):
            raise ValueError(f"{rid}#{i}: 未查 — record the search with searched() before downgrading")
        c = r["claims"][i]
        old = c["verdict"]
        c["verdict"] = "證據不足"
        c["explanation"] = f"{NO_A}{('；' + why) if why else ''}。{c.get('explanation') or ''}".replace("。。", "。")
        return f"改判：{old} → 證據不足（§3.5 司法案件沒有 A 級來源）"
    _edit(rid, fn)


def index(out: str = str(paths.EXPORTS / "review" / "official-sources.md")) -> None:
    """Every official judicial record attached so far (court, prosecutor, Control Yuan sites), with the claims citing
    it — to find a known release again. Local only: some court titles carry defendants' full names."""
    from twmemokit.sensitivity import official_record
    by_url: dict[str, dict] = {}
    for _, r in _reports():
        for i, c in enumerate(r["claims"]):
            for e in c.get("evidence") or []:
                u = e.get("url") or ""
                if official_record(u):
                    x = by_url.setdefault(u, {"title": e.get("title") or u, "publisher": e.get("publisher") or "",
                                              "date": e.get("date") or "", "claims": []})
                    x["claims"].append(f"{r.get('report_id')}#{i} {c.get('text', '')[:40]}")
    rows = sorted(by_url.items(), key=lambda kv: (kv[1]["publisher"], kv[1]["date"]), reverse=False)
    lines = ["# 已附上的官方司法來源", "", f"共 {len(rows)} 則，依機關、日期排列。只在本機，不放 repo（部分法院標題有被告全名）。", ""]
    pub = None
    for u, x in rows:
        if x["publisher"] != pub:
            pub = x["publisher"]
            lines += ["", f"## {pub or '（未標機關）'}", ""]
        lines.append(f"- {x['date']} [{x['title']}]({u})")
        lines += [f"  - {c}" for c in x["claims"]]
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(out, len(rows), "official records")


if __name__ == "__main__":
    if "index" in sys.argv:
        index()
        sys.exit()
    q = queue()
    if "--json" in sys.argv:
        json.dump(q, open(sys.argv[sys.argv.index("--json") + 1], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for x in q:
        st = "查無" if x["search"] else "未查"
        print(f"{st} {x['rid']}#{x['i']}  {x['verdict']}  {x['text'][:70]}  {''.join(e['tier'] for e in x['evidence'])}")
    print(len(q), "claims,", len({x['rid'] for x in q}), "reports;", sum(1 for x in q if not x["search"]), "未查")
