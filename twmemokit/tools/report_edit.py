"""Structural edits to reports that are not a verdict change or a wording fix (principles §6.4), each logged with its
before and after in timeline/rewrites/report-edits.jsonl.

    uv run python -m twmemokit.tools.report_edit FILE.json      # [{"op": …, "rid": …, "why": …, …}, …]

ops:
  add_claim      {"verdict", "text", "explanation", "evidence": [{"url", "title", "publisher", "date"}]}
                 a claim split out or one the report left out; appended, so existing claim numbers stay put
  post_verdict   {"pid", "verdict", "note", "said"?}   a post's own verdict and note (§6.3)
  add_evidence   {"i", "url", "title", "publisher", "date"}   (tier from twmemokit/evidence_tiers.py)
  drop_evidence  {"i", "url"}                           a source that is about something else
  fact_drop_evidence {"key", "url"}                     the same for a canonical fact's own source list
  not_posts      {"i", "pids"}                          a post the claim was matched to by wording but doesn't say it
  fix_evidence   {"i", "url", "set": {"date"/"title": …}}  a source's date or title written wrong
  fact_point     {"key" or "sid", "old", "new"}         one point of a canonical fact or of a statement in this report;
                                                        a structured point (twmemokit/fact_points.py) keeps its date, role, actors
                                                        (wording: true if wording only)
  claim_text     {"i", "new"}                           claim wording whose content changes (fix_wording.py refuses dropped numbers)
  search_summary {"i", "new"}                           what was actually searched and found (not public)
  explanation    {"i", "new"}                           an explanation whose facts change (wording-only fixes go
                                                        through fix_wording.py instead)
  summary        {"old", "new"}                         the report summary (a changed label is a 改判)
  link_key       {"sid", "key"}                          a statement about the same matter as a canonical fact (§8.5) links to
                                                        it and shows its wording; its own text stays in the report
  event_title    {"new"}                                the report's event title, reworded neutrally (wording only;
                                                        refused if the new title still breaks facts_lint.title_issue)
  fact_text      {"key" (canonical, timeline/facts.json) or "sid" (a statement in this report), "new",
                  "add_evidence": [url]? (facts store bare URLs)}

Revisions: a new or changed post verdict, a fact whose content changes, a summary whose label changes, or a source
added or dropped are corrections (改判／更正事實／補來源／移除不相符的來源, listed on the public 更正紀錄 page) and
withdraw a human confirmation (§8.9); `"wording": true` on a summary or fact_text edit marks it wording only.

Edit cap: a report changed by 5 runs (report_edit, rejudge, fix_wording) is refused until a person approves more
(twmemokit/tools/edit_cap.py).
"""
from __future__ import annotations

import datetime
import json
import re
import sys

from twmemokit import paths
from twmemokit.locks import save_lock  # noqa: E402
from twmemokit.evidence_tiers import tier_for  # noqa: E402
from twmemokit.fact_points import point_text  # noqa: E402
from twmemokit.tools.edit_cap import CapReached, check  # noqa: E402
ROOT = paths.ROOT

FC = paths.FACTCHECKS
CANON = paths.FACTS
LOG = paths.REWRITES / "report-edits.jsonl"
LABEL = re.compile(r"^([^：:（(]{2,6})[：:（(]")


def _source(e: dict) -> dict:
    return {"url": e["url"], "title": e.get("title", ""), "publisher": e.get("publisher", ""), "date": e.get("date", ""),
            "tier": tier_for(e["url"], e.get("tier")), "role": e.get("role", "支持")}


def one(r: dict, canon: dict, e: dict, now: str) -> tuple[object, object, str, bool]:
    """Apply one edit to report r (and canon); returns (before, after, revision note, is_correction)."""
    op, why = e["op"], e["why"]
    if op == "add_claim":
        c = {"text": e["text"], "verdict": e["verdict"], "explanation": e["explanation"],
             "evidence": [_source(x) for x in e.get("evidence") or []]}
        r["claims"].append(c)
        return None, c, f"更正：新增主張「{e['text'][:30]}」（{why}）", True
    if op == "post_verdict":
        pv = r.setdefault("post_verdicts", {})
        before = dict(pv.get(e["pid"]) or {})
        new = {**before, "verdict_tag": e["verdict"], "note": e["note"]}
        if "said" in e:
            new["said"] = e["said"]
        if new == before:
            raise ValueError("no change (already applied?)")
        pv[e["pid"]] = new
        old = before.get("verdict_tag") or "（無）"
        if old == e["verdict"]:                     # same verdict, clearer note: wording, not a correction
            return before, new, f"寫法：貼文判定說明（{why}，只改用字）", False
        return before, new, f"改判：貼文 {old} → {e['verdict']}（{why}）", True
    if op == "add_evidence":
        c = r["claims"][e["i"]]
        if e["url"] in [x.get("url") for x in c.get("evidence") or []]:
            raise ValueError(f"already attached: {e['url']}")
        c.setdefault("evidence", []).append(_source(e))
        return None, e["url"], f"補來源：{e.get('publisher', '')}（{why}）", True
    if op == "drop_evidence":
        c = r["claims"][e["i"]]
        keep = [x for x in c.get("evidence") or [] if x.get("url") != e["url"]]
        if len(keep) == len(c.get("evidence") or []):
            raise ValueError(f"not attached: {e['url']}")
        c["evidence"] = keep
        for st in r.get("statements") or []:          # facts written from the claim list the bare URL too
            if e["url"] in (st.get("evidence") or []):
                st["evidence"] = [u for u in st["evidence"] if u != e["url"]]
        return e["url"], None, f"移除不相符的來源（{why}）", True
    if op == "fact_drop_evidence":                  # a source on a canonical fact's own list (D-tier, unrelated)
        f = canon[e["key"]]
        if e["url"] not in (f.get("evidence") or []):
            raise ValueError(f"not on the fact: {e['url']}")
        f["evidence"] = [u for u in f["evidence"] if u != e["url"]]
        f["revisions"] = (f.get("revisions") or []) + [{"date": now[:10], "note": f"移除不相符的來源：{why}"}]
        return e["url"], None, f"移除不相符的來源（{why}）", True
    if op == "not_posts":                           # a claim matched by wording to a post that doesn't say it (§6.3)
        c = r["claims"][e["i"]]
        before = list(c.get("not_posts") or [])
        c["not_posts"] = sorted(set(before) | set(e["pids"]))
        if c["not_posts"] == sorted(before):
            raise ValueError("no change (already applied?)")
        return before, c["not_posts"], f"寫法：主張不列在沒說這句話的貼文（{why}，只改配對）", False
    if op == "fix_evidence":                        # a source's date or title written wrong
        c = r["claims"][e["i"]]
        x = next(x for x in c.get("evidence") or [] if x.get("url") == e["url"])
        before = {k: x.get(k) for k in e["set"]}
        if before == e["set"]:
            raise ValueError("no change (already applied?)")
        x.update(e["set"])
        return before, e["set"], f"寫法：來源資料（{why}，只改來源標示）", False
    if op == "fact_point":                          # one point of a canonical fact, or of a statement in this report
        f = canon[e["key"]] if e.get("key") else next(x for x in r["statements"] if str(x.get("id")) == str(e["sid"]))
        pts = f.get("points") or []                 # a structured point keeps its date, role and actors
        j = next(j for j, t in enumerate(pts) if e["old"] in point_text(t))
        before = pts[j]
        new_text = point_text(before).replace(e["old"], e["new"], 1)
        pts[j] = {**before, "text": new_text} if isinstance(before, dict) else new_text
        note = f"寫法：{why}（只改用字）" if e.get("wording") else f"更正事實：{why}"
        f["revisions"] = (f.get("revisions") or []) + [{"date": now[:10], "note": note}]
        return before, pts[j], note, not e.get("wording")
    if op == "explanation":                         # content of an explanation corrected (figures, stage, facts)
        c = r["claims"][e["i"]]
        before = c.get("explanation") or ""
        if before == e["new"]:
            raise ValueError("no change (already applied?)")
        c["explanation"] = e["new"]
        return before, e["new"], f"更正說明（{why}）", True
    if op == "claim_text":                         # the claim's wording changes content (privacy: counts, names) — a correction
        c = r["claims"][e["i"]]
        before = c.get("text") or ""
        if before == e["new"]:
            raise ValueError("no change (already applied?)")
        c["text"] = e["new"]
        return before, e["new"], f"更正主張文字（{why}）", True
    if op == "search_summary":                      # what was actually searched and found (§3.5 point 12, CLAUDE.md)
        c = r["claims"][e["i"]]
        before = c.get("search_summary") or ""
        if before == e["new"]:
            raise ValueError("no change (already applied?)")
        c["search_summary"] = e["new"]
        return before, e["new"], f"寫法：查詢紀錄（{why}，只改紀錄）", False
    if op == "summary":
        if e["old"] not in (r.get("summary") or ""):
            raise ValueError("summary text not found")
        before = r["summary"]
        r["summary"] = before.replace(e["old"], e["new"], 1)
        a, b = LABEL.match(before), LABEL.match(r["summary"])
        relabel = bool(a and b and a.group(1) != b.group(1))
        if relabel:
            if "verdict_tag" in r:                   # the report's overall verdict follows its summary label
                r["verdict_tag"] = b.group(1)
                if "color" in r:
                    from twmemokit.factcheck import VERDICT_COLORS
                    r["color"] = VERDICT_COLORS.get(b.group(1), r["color"])
            return before, r["summary"], f"改判：{a.group(1)} → {b.group(1)}（{why}）", True
        return before, r["summary"], f"寫法：{why}（只改用字）" if e.get("wording") else f"更正摘要（{why}）", not e.get("wording")
    if op == "fact_text":
        if e.get("key"):
            f = canon[e["key"]]
            before = f["text"]
            f["text"] = e["new"]
            note = f"寫法：{why}（只改用字）" if e.get("wording") else f"更正事實：{why}"
            f["revisions"] = (f.get("revisions") or []) + [{"date": now[:10], "note": note}]
            for u in e.get("add_evidence") or []:              # the source the corrected wording rests on
                if u not in f.setdefault("evidence", []):
                    f["evidence"].append(u)
            return before, e["new"], note, not e.get("wording")
        s = next(x for x in r["statements"] if str(x.get("id")) == str(e["sid"]))
        before = s["text"]
        s["text"] = e["new"]
        for u in e.get("add_evidence") or []:
            if u not in s.setdefault("evidence", []):
                s["evidence"].append(u)
        return before, e["new"], (f"寫法：{why}（只改用字）" if e.get("wording") else f"更正事實：{why}"), not e.get("wording")
    if op == "link_key":                          # the same matter as a canonical fact (§8.5): the statement shows that fact
        if e["key"] not in canon:
            raise ValueError(f"no canonical fact {e['key']!r}; write it first (stmt.canon)")
        s = next(x for x in r["statements"] if str(x.get("id")) == str(e["sid"]))
        if s.get("key") == e["key"]:
            raise ValueError("already linked")
        before = s.get("key") or ""
        s["key"] = e["key"]
        return before, e["key"], f"寫法：事實陳述併入同一則事實（{why}）", False
    if op == "event_title":                          # loaded or crime words in the title (§6.0): wording only
        from twmemokit.facts_lint import title_issue
        before = r.get("event_title") or ""
        if e["new"] == before:
            raise ValueError("title unchanged")
        if title_issue(e["new"]):
            raise ValueError(f"new title still breaks the title rule: {e['new']}")
        r["event_title"] = e["new"]
        return before, e["new"], f"寫法：{why}（只改用字）", False
    raise ValueError(f"unknown op {op}")


def apply(path: str) -> None:
    edits = json.load(open(path, encoding="utf-8"))
    now = datetime.datetime.now().isoformat(timespec="seconds")
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with save_lock(), LOG.open("a", encoding="utf-8") as log:
        canon = json.load(open(CANON, encoding="utf-8")) if CANON.exists() else {}
        canon_changed = False
        by_rid: dict[str, list[dict]] = {}
        for e in edits:
            by_rid.setdefault(e["rid"], []).append(e)
        for rid, es in by_rid.items():
            f = FC / f"{rid}.json"
            r = json.load(open(f, encoding="utf-8"))
            try:
                check(rid, r, now)
            except CapReached as err:
                print("REFUSED", err)
                continue
            changed = False
            for e in es:
                try:
                    before, after, note, correction = one(r, canon, e, now)
                except (ValueError, KeyError, StopIteration, IndexError) as err:
                    print("REFUSED", rid, e["op"], err)
                    continue
                changed = True
                canon_changed |= e["op"] in ("fact_text", "fact_point", "fact_drop_evidence") and bool(e.get("key"))
                r["revisions"] = (r.get("revisions") or []) + [{"date": now, "change": note}]
                if correction and r.get("checked_by") == "human-confirmed":     # §8.9
                    r["checked_by"] = "ai-draft"
                    r["revisions"].append({"date": now, "change": "撤回人工確認：確認後又修改內容"})
                log.write(json.dumps({"date": now, "rid": rid, "op": e["op"], "why": e["why"], "where": {k: e[k] for k in ("i", "pid", "key", "sid") if k in e},
                                      "before": before, "after": after, "note": note}, ensure_ascii=False) + "\n")
                print("ok", rid, e["op"], note[:60])
            if changed:
                json.dump(r, open(f, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        if canon_changed:
            json.dump(canon, open(CANON, "w", encoding="utf-8"), ensure_ascii=False, indent=2)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        apply(sys.argv[1])
    else:
        print(__doc__)
