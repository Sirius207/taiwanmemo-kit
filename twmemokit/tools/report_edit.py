"""Structural edits to reports that are not a verdict change or a wording fix (principles §6.4), each logged with its
before and after in timeline/rewrites/report-edits.jsonl.

    uv run python -m twmemokit.tools.report_edit FILE.json      # [{"op": …, "rid": …, "why": …, …}, …]

ops:
  add_claim      {"verdict", "text", "explanation", "evidence": [{"url", "title", "publisher", "date"}],
                  "search_summary"?, "missing"?, "closest_finding"?}  (無法確認／證據不足 need the search record)
                 a claim split out or one the report left out; appended, so existing claim numbers stay put
  post_verdict   {"pid", "verdict", "note", "said"?}   a post's own verdict and note (§6.3)
  add_evidence   {"i", "url", "title", "publisher", "date"}   (tier from twmemokit/evidence_tiers.py)
  drop_evidence  {"i", "url"}                           a source that is about something else
  fact_drop_evidence {"key" or "sid", "url"}            the same for a canonical fact's or a statement's own source list
  fact_date      {"key" or "sid", "date"}               the date a fact or statement is filed under (YYYY[-MM[-DD]]), written wrong
  not_posts      {"i", "pids"}                          a post the claim was matched to by wording but doesn't say it
  fix_evidence   {"i", "url", "set": {"date"/"title"/"role": …}}  a source's date or title written wrong, or its role
                                                        (支持／反駁／背景) labelled wrong — e.g. the source an 錯誤 rests on
                                                        marked 背景 (facts_lint 「錯誤沒有反駁的來源」)
  fact_point     {"key" or "sid", "old", "new"}         one point of a canonical fact or of a statement in this report;
                                                        a structured point (twmemokit/fact_points.py) keeps its date, role, actors
                                                        (wording: true if wording only)
  drop_unchecked {"i"}                                  a claim that only lists what was not checked (「未查證項目：…」, 無法確認):
                                                        removed, later claim numbers shift (statements follow); put the items
                                                        in the summary's 「本次未查」 with a summary edit in the same file (wording only)
  revision_note  {"old", "new"}                         wording in one revision note (the public 更正紀錄 shows them):
                                                        an internal name or banned phrase; numbers must stay (wording only)
  source_date    {"i", "url", "date"}                   a source with no date gets its publication date (YYYY[-MM[-DD]] or
                                                        日期不明, §6.1); fills an empty date only (a record, not a correction)
  confidence     {"i", "new"}                           a claim's confidence (高／中／低; a record, not a correction)
  trail          {"i", "field", "new"}                  a search-trail line the page shows (facts_data.TRAIL_FIELDS:
                                                        search_summary, closest_finding, missing; a record, not a correction)
  claim_text     {"i", "new"}                           claim wording whose content changes (fix_wording.py refuses dropped numbers)
  search_summary {"i", "new"}                           what was actually searched and found (not public)
  explanation    {"i", "new"}                           an explanation whose facts change (wording-only fixes go
                                                        through fix_wording.py instead)
  drop_subject   {"i", "sid" or "key", "name"}          a person listed in claims[i].subjects, a statement's actors or a
                                                        canonical fact's actors ("key") that its sources don't name, or
                                                        that §9 keeps out (a correction)
  perspective    {"i", "new"}                           what perspectives[i] says, when it goes beyond its source (a correction)
  summary        {"old", "new"}                         the report summary (a changed label is a 改判)
  verdict        {"i", "verdict", "why", "explanation"?, "summary"?: [old, new], "text"?, "drop_evidence"?: [url],
                  "numbers_dropped"?, "search_summary"?} a claim's verdict changed, exactly as rejudge.py does it
                                                        (rejudge.change: §4 verdicts only, numbers kept, a search
                                                        record on the claim or `search_summary` given, the summary's
                                                        label moves the overall verdict and colour; also logged to
                                                        rejudge.jsonl) — so text fixes and verdicts are one run
  sync_verdict   {}                                      the overall verdict set to the summary's label when they differ
  drop_duplicate_claims {}                               claims repeating an earlier one word for word, at the end of
                                                        the list (a run applied twice); wording only
  differ         {"sid", "i", "post", "fact"} or {"sid", "i", "drop": true}
                                                         one 說法有出入 item of a statement: written as its two columns
                                                         (貼文寫／查到的事實; numbers must stay), or removed when the fact
                                                         already lists the same difference (wording only)
  stmt_claims    {"sid", "claims": [i, …]}             which claims a statement backs (§8.1): a statement linked to a claim
                                                        it says nothing about is unlinked (not a correction: the fact is unchanged)
  key_date       {"j", "set": {"date"/"event"/"source_url": …}}  one key date of the report written wrong, e.g. its
                                                        source pointing at another post (a correction)
                 "i"? on key_date, add_key_date and drop_key_date: claims[i].key_dates instead of the report's own
  add_key_date   {"date", "event", "source_url", "i"?}  a key date the report left out (a correction)
  drop_key_date  {"j", "i"?}                            a key date that is wrong or about something else (a correction)
  drop_perspective {"i"}                                a perspective whose words are not in its source (§8.1, a correction);
                                                        `perspective` can only reword it, not take the name off
  link_key       {"sid", "key"}                          a statement about the same matter as a canonical fact (§8.5) links to
                                                        it and shows its wording; its own text stays in the report
  event_title    {"new"}                                the report's event title, reworded neutrally (wording only;
                                                        refused if the new title still breaks facts_lint.title_issue); also
                                                        written to the timeline's 手動修正.md so the event shows the same title
  fact_text      {"key" (canonical, timeline/facts.json) or "sid" (a statement in this report), "new",
                  "add_evidence": [url]? (facts store bare URLs; each needs a known headline or "titles": {url: headline})}

Revisions: a new or changed post verdict, a fact whose content changes, a summary whose label changes, or a source
added or dropped are corrections (改判／更正事實／補來源／移除不相符的來源, listed on the public 更正紀錄 page) and
withdraw a human confirmation (§8.9); `"wording": true` on a summary or fact_text edit marks it wording only.

Edit cap: a report changed by 12 runs (report_edit, rejudge, fix_wording, …) is refused until a person approves more
(twmemokit/tools/edit_cap.py). A run made only of record ops (edit_cap.RECORD_OPS: search_summary, trail, confidence, source_date)
is not counted and not refused; their revisions carry "record": true. A run mixing them with other ops counts once.

Checks on write (twmemokit/report_io.py): an edit that adds a blocking facts_lint problem the report did not have is
refused (that edit only; the others in the file still apply); new reminders are printed. A post verdict changed in
every report that lists the post under one fact goes in one file: the page check then compares against the other
reports' post verdicts as this run leaves them, so changing the first is not refused for disagreeing with the rest. `why` has to say something
(not blank, one character, or 「同上」).
"""
from __future__ import annotations

import copy
import datetime
import json
import re
import sys

from twmemokit import paths
from twmemokit.locks import save_lock  # noqa: E402
from twmemokit.evidence_tiers import tier_for  # noqa: E402
from twmemokit.fact_points import point_text  # noqa: E402
from twmemokit.tools.edit_cap import RECORD_OPS, CapReached, check, record, record_only  # noqa: E402
from twmemokit.report_io import check_why, gate, gate_fact, remind, remind_fact  # noqa: E402
ROOT = paths.ROOT

FC = paths.FACTCHECKS
CANON = paths.FACTS
LOG = paths.REWRITES / "report-edits.jsonl"
TIMELINE = paths.TIMELINE
HIDE = paths.HIDE
CONFIDENCE = ("高", "中", "低")                       # the claim schema (twmemokit/factcheck.py)
LABEL = re.compile(r"^([^：:（(]{2,6})[：:（(]")


def _source(e: dict) -> dict:
    return {"url": e["url"], "title": e.get("title", ""), "publisher": e.get("publisher", ""), "date": e.get("date", ""),
            "tier": tier_for(e["url"], e.get("tier")), "role": e.get("role", "支持")}


def _shifted_hidden(rid: str | None, i: int, n: int) -> list[str]:
    """Hidden unverified claims (public-hide.txt, `u:<rid>#<i>` or its public id) whose number would shift when
    claim i goes: the hide line would then cover the next claim instead."""
    if not rid:
        return []
    from twmemokit.facts_data import load_hide, public_key
    hide = load_hide(HIDE)
    return [k for j in range(i + 1, n) if (k := f"u:{rid}#{j}") in hide or public_key("f", k) in hide]


def _title_correction(eid: str, title: str, now: str) -> None:
    """`- title <event id>: <title>` in the timeline's 手動修正.md, unless the event's last title line says it already."""
    from twmemokit.timeline_corrections import CORRECTIONS_FILE, HEADER, load_corrections
    titles = [a[1] for cmd, a in load_corrections(TIMELINE) if cmd == "title" and len(a) == 2 and a[0] == eid]
    if titles and titles[-1] == title:
        return
    path = TIMELINE / CORRECTIONS_FILE
    text = path.read_text(encoding="utf-8") if path.exists() else HEADER
    header = f"## {now[:10]} 報告標題修正"
    text = text.rstrip("\n") + "\n" + ("" if header in text else f"\n{header}\n\n") + f"- title {eid}: {title}\n"
    TIMELINE.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def one(r: dict, canon: dict, e: dict, now: str) -> tuple[object, object, str, bool]:
    """Apply one edit to report r (and canon); returns (before, after, revision note, is_correction)."""
    op, why = e["op"], e["why"]
    if op == "add_claim":
        c = {"text": e["text"], "verdict": e["verdict"], "explanation": e["explanation"],
             "evidence": [_source(x) for x in e.get("evidence") or []]}
        c.update({k: e[k] for k in ("search_summary", "missing", "closest_finding") if e.get(k)})   # an unverified claim's search trail
        if any(x.get("text") == c["text"] for x in r["claims"]):   # a run applied twice must not add it again
            raise ValueError(f"a claim with this text already exists: {c['text'][:30]}")
        r["claims"].append(c)
        return None, c, f"更正：新增主張「{e['text'][:30]}」（{why}）", True
    if op == "verdict":                              # the same change as rejudge.py, in the same run as other edits
        from twmemokit.tools import rejudge
        before, after, note = rejudge.change(r, e, now)
        return before, after, note, True
    if op == "sync_verdict":                         # overall verdict out of step with the summary's label (an older rejudge)
        from twmemokit.factcheck import VERDICT_COLORS
        m = LABEL.match(r.get("summary") or "")
        if not m or m.group(1) not in VERDICT_COLORS:
            raise ValueError("the summary has no verdict label")
        before = r.get("verdict_tag")
        if before == m.group(1):
            raise ValueError("verdict already matches the summary")
        r["verdict_tag"] = m.group(1)
        r["color"] = VERDICT_COLORS[m.group(1)]
        return before, m.group(1), f"改判：{before} → {m.group(1)}（{why}）", True
    if op == "drop_duplicate_claims":                # claims that repeat an earlier claim word for word (a run applied twice)
        keep, dropped, seen = [], [], set()
        used = {i for st in r.get("statements") or [] for i in st.get("claims") or [] if isinstance(i, int)}
        for i, c in enumerate(r["claims"]):
            k = json.dumps({x: c.get(x) for x in ("text", "verdict", "explanation", "evidence")}, ensure_ascii=False, sort_keys=True)
            if k in seen and i not in used:
                dropped.append(i)
            else:
                seen.add(k)
                keep.append(c)
        if not dropped:
            raise ValueError("no duplicate claims")
        if any(i < max(dropped) for i in range(len(r["claims"])) if i not in dropped and i > min(dropped)):
            raise ValueError("duplicates are not all at the end: claim numbers would shift; fix by hand")
        r["claims"] = keep
        return dropped, None, f"寫法：移除重複的主張（{why}）", False
    if op == "drop_unchecked":                       # a list of what was not checked, written as a claim: it belongs in 本次未查
        i = e["i"]
        c = r["claims"][i]
        if c.get("verdict") != "無法確認" or not (c.get("text") or "").lstrip().startswith("未查證項目"):
            raise ValueError("not an 「未查證項目」 claim judged 無法確認")
        sts = r.get("statements") or []
        if any(not isinstance(x, int) or isinstance(x, bool) for s in sts for x in s.get("claims") or []):
            raise ValueError("a statement refers to claims by something other than a number: fix by hand")
        if any(s.get("claims") == [i] for s in sts):
            raise ValueError(f"a statement rests on claim {i} alone")
        if hidden := _shifted_hidden(r.get("report_id"), i, len(r["claims"])):
            raise ValueError(f"hidden claims would change number: {hidden}; fix public-hide.txt by hand")
        for s in sts:                                # claim numbers after i move up by one
            if s.get("claims"):
                s["claims"] = [x - (x > i) for x in s["claims"] if x != i]
        r["claims"].pop(i)
        return c, None, f"寫法：未查證項目移出主張列表（{why}）", False
    if op == "confidence":
        c = r["claims"][e["i"]]
        if e["new"] not in CONFIDENCE:
            raise ValueError(f"confidence is one of {'／'.join(CONFIDENCE)}: {e['new']!r}")
        before = c.get("confidence")
        if before == e["new"]:
            raise ValueError("no change (already applied?)")
        c["confidence"] = e["new"]
        return before, e["new"], f"寫法：查核紀錄（{why}，只改紀錄）", False
    if op == "trail":                                # the search trail the page shows under an unverified claim
        from twmemokit.facts_data import TRAIL_FIELDS
        if e["field"] not in TRAIL_FIELDS:
            raise ValueError(f"not a search-trail field: {e['field']} (one of {', '.join(TRAIL_FIELDS)})")
        c = r["claims"][e["i"]]
        before = c.get(e["field"]) or ""
        if before == e["new"]:
            raise ValueError("no change (already applied?)")
        c[e["field"]] = e["new"]
        return before, e["new"], f"寫法：查詢紀錄（{why}，只改紀錄）", False
    if op == "revision_note":                       # wording in a revision note the page shows (更正紀錄)
        hits = [v for v in r.get("revisions") or [] if e["old"] in (v.get("change") or v.get("note") or "")]
        if len(hits) != 1:
            raise ValueError(f"{len(hits)} revision notes contain {e['old']!r} (need exactly one)")
        k = "change" if "change" in hits[0] else "note"
        before = hits[0][k]
        if sorted(re.findall(r"\d+", e["old"])) != sorted(re.findall(r"\d+", e["new"])):
            raise ValueError("a revision note's numbers must stay")
        hits[0][k] = before.replace(e["old"], e["new"], 1)
        return before, hits[0][k], f"寫法：修改紀錄用字（{why}，只改用字）", False
    if op == "source_date":                         # a source written without its publication date (§6.1)
        c = r["claims"][e["i"]]
        x = next(x for x in c.get("evidence") or [] if isinstance(x, dict) and x.get("url") == e["url"])
        if (x.get("date") or "").strip():
            raise ValueError(f"source already dated: {x.get('date')} (use fix_evidence to correct a date)")
        if not re.fullmatch(r"\d{4}(?:-\d{2}(?:-\d{2})?)?|日期不明", e["date"]):
            raise ValueError(f"date must be YYYY, YYYY-MM, YYYY-MM-DD or 日期不明: {e['date']!r}")
        x["date"] = e["date"]
        return "", e["date"], f"寫法：來源補上日期（{why}，只改紀錄）", False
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
    if op == "fact_drop_evidence":                  # a source on a fact's own list (D-tier, unrelated, swapped)
        f = canon[e["key"]] if e.get("key") else next(x for x in r["statements"] if str(x.get("id")) == str(e["sid"]))
        if e["url"] not in (f.get("evidence") or []):
            raise ValueError(f"not on the fact: {e['url']}")
        f["evidence"] = [u for u in f["evidence"] if u != e["url"]]
        if e.get("key"):
            f["revisions"] = (f.get("revisions") or []) + [{"date": now[:10], "note": f"移除不相符的來源：{why}"}]
        return e["url"], None, f"移除不相符的來源（{why}）", True
    if op == "fact_date":                           # the date a fact or statement is filed under, written wrong
        f = canon[e["key"]] if e.get("key") else next(x for x in r["statements"] if str(x.get("id")) == str(e["sid"]))
        if not re.fullmatch(r"\d{4}(?:-\d{2}(?:-\d{2})?)?", e["date"]):
            raise ValueError(f"date must be YYYY, YYYY-MM or YYYY-MM-DD: {e['date']!r}")
        before = f.get("date") or ""
        if before == e["date"]:
            raise ValueError("no change (already applied?)")
        f["date"] = e["date"]
        if e.get("key"):
            f["revisions"] = (f.get("revisions") or []) + [{"date": now[:10], "note": f"更正日期：{before} → {e['date']}（{why}）"}]
        return before, e["date"], f"更正事實：日期 {before or '（空白）'} → {e['date']}（{why}）", True
    if op == "not_posts":                           # a claim matched by wording to a post that doesn't say it (§6.3)
        c = r["claims"][e["i"]]
        before = list(c.get("not_posts") or [])
        c["not_posts"] = sorted(set(before) | set(e["pids"]))
        if c["not_posts"] == sorted(before):
            raise ValueError("no change (already applied?)")
        return before, c["not_posts"], f"寫法：主張不列在沒說這句話的貼文（{why}，只改配對）", False
    if op == "fix_evidence":                        # a source's date, title or role written wrong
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
    if op == "drop_subject":                        # a person tied to a claim or statement its sources don't name (§8.1)
        if "sid" in e or "key" in e:
            f = canon[e["key"]] if "key" in e else next(x for x in r["statements"] if str(x.get("id")) == str(e["sid"]))
            before = list(f.get("actors") or [])
            f["actors"] = [a for a in before if a != e["name"]]
            after = f["actors"]
        else:
            c = r["claims"][e["i"]]
            before = list(c.get("subjects") or [])
            c["subjects"] = [x for x in before if (x.get("name") if isinstance(x, dict) else x) != e["name"]]
            after = c["subjects"]
        if after == before:
            raise ValueError(f"{e['name']!r} not listed")
        return before, after, f"更正事實：移除{e['name']}（{why}）", True
    if op == "perspective":                         # what one side is reported to say, written beyond its source (§8.1)
        p = r["perspectives"][e["i"]]
        before = p.get("says") or ""
        if before == e["new"]:
            raise ValueError("no change (already applied?)")
        p["says"] = e["new"]
        return before, e["new"], f"更正說明（{why}）", True
    if op == "drop_perspective":                    # a side's words not in its source: the name comes off with them (§8.1)
        ps = r.get("perspectives") or []
        i = e["i"]
        if not isinstance(i, int) or isinstance(i, bool) or not 0 <= i < len(ps):
            raise ValueError(f"no perspective {i} (the report has {len(ps)})")
        before = ps.pop(i)
        return before, None, f"更正說明：移除{before.get('who') or '一方'}的說法（{why}）", True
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
    if op == "fact_text" and e.get("add_evidence"):     # a fact's sources are bare URLs: the headline must be known
        from twmemokit import source_titles
        if miss := source_titles.missing(e["add_evidence"], e.get("titles"), fc_dir=FC):
            raise ValueError(f"no headline known for {miss}: give them in \"titles\": {{url: headline}}")
        source_titles.remember(e.get("titles") or {}, fc_dir=FC)
    if op == "fact_text":
        if e.get("key"):
            f = canon[e["key"]]
            before = f["text"]
            if e["new"] == before and set(e.get("add_evidence") or []) <= set(f.get("evidence") or []):
                raise ValueError("no change (already applied?)")   # a file run twice must not log a second 更正事實
            f["text"] = e["new"]
            note = f"寫法：{why}（只改用字）" if e.get("wording") else f"更正事實：{why}"
            f["revisions"] = (f.get("revisions") or []) + [{"date": now[:10], "note": note}]
            for u in e.get("add_evidence") or []:              # the source the corrected wording rests on
                if u not in f.setdefault("evidence", []):
                    f["evidence"].append(u)
            return before, e["new"], note, not e.get("wording")
        s = next(x for x in r["statements"] if str(x.get("id")) == str(e["sid"]))
        before = s["text"]
        if e["new"] == before and set(e.get("add_evidence") or []) <= set(s.get("evidence") or []):
            raise ValueError("no change (already applied?)")
        s["text"] = e["new"]
        for u in e.get("add_evidence") or []:
            if u not in s.setdefault("evidence", []):
                s["evidence"].append(u)
        return before, e["new"], (f"寫法：{why}（只改用字）" if e.get("wording") else f"更正事實：{why}"), not e.get("wording")
    if op == "differ":                            # one 說法有出入 item of a statement: its two columns, or drop a repeat
        s = next(x for x in r["statements"] if str(x.get("id")) == str(e["sid"]))
        ds = s.get("differs") or []
        i = e["i"]
        if not isinstance(i, int) or not 0 <= i < len(ds):
            raise ValueError(f"no differs item {i} (the statement has {len(ds)})")
        before = ds[i]
        if e.get("drop"):                          # the same difference is already another item of this fact
            s["differs"] = ds[:i] + ds[i + 1:]
            return before, None, f"寫法：刪除重複的說法有出入（{why}，只改格式）", False
        new = {"post": str(e["post"]).strip(), "fact": str(e["fact"]).strip()}
        if not new["post"] or not new["fact"]:
            raise ValueError("post and fact are both needed")
        if new == before:
            raise ValueError("no change (already applied?)")
        old = before if isinstance(before, dict) else {"post": "", "fact": str(before)}
        # a post id written where the post's wording belongs (「Dx1aBcDeFgH」) carries no number of the matter
        old_post = "" if re.fullmatch(r"[A-Za-z0-9_-]{9,14}|g-[0-9a-f]{12}", str(old.get("post") or "").strip()) else str(old.get("post") or "")
        old_text = old_post + " " + str(old.get("fact") or "")
        if lost := sorted(set(re.findall(r"\d+(?:[.,]\d+)*", old_text)) - set(re.findall(r"\d+(?:[.,]\d+)*", new["post"] + new["fact"]))):
            raise ValueError(f"numbers missing from the new item: {lost}")
        ds[i] = new
        s["differs"] = ds
        return before, new, f"寫法：說法有出入分成貼文寫與查到的事實（{why}，只改格式）", False
    if op == "stmt_claims":                       # which claims a statement backs (§8.1)
        s = next(x for x in r["statements"] if str(x.get("id")) == str(e["sid"]))
        new = e["claims"]
        n = len(r.get("claims") or [])
        if not isinstance(new, list) or not new or any(not isinstance(i, int) or isinstance(i, bool) or not 0 <= i < n for i in new):
            raise ValueError(f"claims must be a non-empty list of claim numbers 0..{n - 1}: {new!r}")
        before = list(s.get("claims") or [])
        if sorted(set(new)) == sorted(before):
            raise ValueError("no change (already applied?)")
        s["claims"] = sorted(set(new))
        return before, s["claims"], f"寫法：事實陳述對應的主張（{why}，只改配對）", False
    if op in ("add_key_date", "drop_key_date"):    # a key date left out, or one that is wrong or about something else
        owner = r["claims"][e["i"]] if "i" in e else r
        kd = owner.setdefault("key_dates", [])
        if op == "drop_key_date":
            j = e["j"]
            if not isinstance(j, int) or isinstance(j, bool) or not 0 <= j < len(kd):
                raise ValueError(f"no key date {j} (there are {len(kd)})")
            before = kd.pop(j)
            return before, None, f"更正關鍵日期：移除（{why}）", True
        new = {k: e.get(k) or "" for k in ("date", "event", "source_url")}
        if not re.fullmatch(r"\d{4}(?:-\d{2}(?:-\d{2})?)?|日期不明", new["date"]) or not new["event"]:
            raise ValueError(f"date must be YYYY[-MM[-DD]] or 日期不明 and event non-empty: {new!r}")
        if new in kd:
            raise ValueError("no change (already applied?)")
        at = len(kd)                                 # keep the list in date order; 日期不明 goes last
        if new["date"] != "日期不明":
            at = next((n for n, d in enumerate(kd) if isinstance(d, dict)
                       and (d.get("date") == "日期不明" or str(d.get("date") or "") > new["date"])), len(kd))
        kd.insert(at, new)
        return None, new, f"補關鍵日期（{why}）", True
    if op == "key_date":                          # one key date written wrong (its date, wording or source)
        kd = (r["claims"][e["i"]] if "i" in e else r).get("key_dates") or []
        j = e["j"]
        if not isinstance(j, int) or not 0 <= j < len(kd) or not isinstance(kd[j], dict):
            raise ValueError(f"no key date {j} (the report has {len(kd)})")
        if not e.get("set") or set(e["set"]) - {"date", "event", "source_url"}:
            raise ValueError("set: date, event or source_url")
        if "date" in e["set"] and not re.fullmatch(r"\d{4}(?:-\d{2}(?:-\d{2})?)?|日期不明", e["set"]["date"]):
            raise ValueError(f"date must be YYYY[-MM[-DD]] or 日期不明: {e['set']['date']!r}")
        before = {k: kd[j].get(k) for k in e["set"]}
        if before == e["set"]:
            raise ValueError("no change (already applied?)")
        kd[j].update(e["set"])
        return before, e["set"], f"更正關鍵日期（{why}）", True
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
        if "\n" in e["new"]:
            raise ValueError("a title is one line")
        r["event_title"] = e["new"]
        if r.get("event_id"):                        # the timeline shows the event's own title: same wording there
            _title_correction(r["event_id"], e["new"], now)
        return before, e["new"], f"寫法：{why}（只改用字）", False
    raise ValueError(f"unknown op {op}")


def _planned_posts(by_rid: dict[str, list[dict]], now: str) -> dict[str, dict]:
    """Each report in the run that changes a post verdict, as on disk with only those post verdicts changed. A post
    shared by several reports under one fact has to change in all of them; checked one report at a time, the first
    would be refused for disagreeing with the others still on disk (同一則貼文判定不一致). The page check reads these
    planned states for the reports not yet written, so only a disagreement left at the end of the run is refused."""
    out = {}
    for rid, es in by_rid.items():
        pv = [e for e in es if e["op"] == "post_verdict" and not e.get("_conflict")]
        f = FC / f"{rid}.json"
        if not pv or not f.exists():
            continue
        r = json.load(open(f, encoding="utf-8"))
        for e in pv:
            try:
                one(r, {}, e, now)
            except (ValueError, KeyError):
                pass
        out[rid] = r
    return out


def apply(path: str) -> None:
    edits = json.load(open(path, encoding="utf-8"))
    now = datetime.datetime.now().isoformat(timespec="seconds")
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with save_lock(), LOG.open("a", encoding="utf-8") as log:
        canon = json.load(open(CANON, encoding="utf-8")) if CANON.exists() else {}
        canon_orig = copy.deepcopy(canon)
        canon_changed = False
        by_rid: dict[str, list[dict]] = {}
        for e in edits:
            by_rid.setdefault(e["rid"], []).append(e)
        to: dict[str, set[str]] = {}                 # a post set to two different verdicts in one run: refuse them all
        for e in edits:
            if e["op"] == "post_verdict":
                to.setdefault(e["pid"], set()).add(e["verdict"])
        for e in edits:
            if e["op"] == "post_verdict" and len(to[e["pid"]]) > 1:
                e["_conflict"] = True
        planned = _planned_posts(by_rid, now)        # reports later in this run, with their post verdicts already changed
        landed: set[tuple[str, str]] = set()
        for rid, es in by_rid.items():
            planned.pop(rid, None)                   # from here on this report's own state is the one that counts
            f = FC / f"{rid}.json"
            r = json.load(open(f, encoding="utf-8"))
            try:
                if not record_only(e["op"] for e in es):        # a run of record ops only is not counted (edit_cap.py)
                    check(rid, r, now)
            except CapReached as err:
                print("REFUSED", err)
                continue
            changed = False
            orig = copy.deepcopy(r)                          # the report as on disk: only problems new since then block
            for e in es:
                snap, key = copy.deepcopy(r), e.get("key")
                fact = copy.deepcopy(canon.get(key)) if key in canon else None
                try:
                    if e.get("_conflict"):
                        raise ValueError(f"post {e['pid']} is set to different verdicts in this run: {'、'.join(sorted(to[e['pid']]))}")
                    check_why(e.get("why"))
                    before, after, note, correction = one(r, canon, e, now)
                    gate(rid, orig, r, pending=planned)      # report_io: a new blocking lint problem refuses the edit
                    if fact is not None:
                        gate_fact(key, canon_orig.get(key), canon[key])
                except (ValueError, KeyError, StopIteration, IndexError) as err:
                    r.clear()
                    r.update(snap)
                    if fact is not None:
                        canon[key] = fact
                    print("REFUSED", rid, e["op"], err)
                    continue
                changed = True
                if e["op"] == "post_verdict":
                    landed.add((rid, e["pid"]))
                canon_changed |= e["op"] in ("fact_text", "fact_point", "fact_drop_evidence", "drop_subject") and bool(e.get("key"))
                r["revisions"] = (r.get("revisions") or []) + [record(now, note) if e["op"] in RECORD_OPS
                                                               else {"date": now, "change": note}]
                if correction and r.get("checked_by") == "human-confirmed":     # §8.9
                    r["checked_by"] = "ai-draft"
                    r["revisions"].append({"date": now, "change": "撤回人工確認：確認後又修改內容"})
                log.write(json.dumps({"date": now, "rid": rid, "op": e["op"], "why": e["why"], "where": {k: e[k] for k in ("i", "pid", "key", "sid") if k in e},
                                      "before": before, "after": after, "note": note}, ensure_ascii=False) + "\n")
                if e["op"] == "verdict":                 # the rejudge log too, like rejudge.py
                    from twmemokit.tools import rejudge
                    rejudge.LOG.parent.mkdir(parents=True, exist_ok=True)
                    with rejudge.LOG.open("a", encoding="utf-8") as rlog:
                        rlog.write(rejudge.log_line(now, rid, e["i"], why=e["why"], before=before, after=after))
                print("ok", rid, e["op"], note[:60])
            if changed:
                json.dump(r, open(f, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
                remind(rid, orig, r)
        if missed := sorted({(x["rid"], x["pid"]) for x in edits if x["op"] == "post_verdict"} - landed):
            print("注意：這些貼文判定沒有改成，和同一次一起改的其他報告可能不一致，跑 lint_text 檢查：",
                  "、".join(f"{a} {b}" for a, b in missed))
        if canon_changed:
            json.dump(canon, open(CANON, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
            for k, fact in canon.items():
                if fact != canon_orig.get(k):
                    remind_fact(k, canon_orig.get(k), fact)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        apply(sys.argv[1])
    else:
        print(__doc__)
