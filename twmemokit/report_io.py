"""Checks run every time a report or a canonical fact is written (principles §6.4), so a problem is caught by the tool
that makes it, not at the public export.

    gate(rid, before, after)       raise LintRefused when `after` has a facts_lint.lint_report problem, or a promoted
                                   reminder (lint_baseline.PROMOTED), that `before` did not; the four promoted rules
                                   that read the built page (PAGE_RULES: 正確沒有 A／B, 貼文稱列空白, 同一則貼文判定不一致,
                                   只有一般媒體沒寫據) are checked on a page built from this report and the reports
                                   that share its facts (page_issues)
    remind(rid, before, after)     print the facts_lint.warn_report reminders `after` has and `before` did not
    write(path, r)                 gate against the file on disk, write, then remind
    gate_fact / remind_fact        the same for one canonical fact (lint_fact / warn_fact)
    write_canon(path, canon)       gate every changed fact against the file on disk, then write
    check_why(why)                 refuse an empty reason: blank, one character, or 「同上」「如上」
    refuse_duplicates(r)           refuse statements with no key that repeat a fact already in the ledger (fact_match.py),
                                   unless they say `new_matter`

Only new problems count: a problem already in the report does not block an unrelated edit. A problem is old when the
report had the same rule on the same field, or the same rule on the same text (claim numbers shift when a claim is
added or dropped; wording changes when a field is edited).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from twmemokit import paths
from twmemokit.facts_lint import lint_fact, lint_report, warn_fact, warn_payload, warn_report
from twmemokit.lint_baseline import PROMOTED, base, promoted


class LintRefused(ValueError):
    pass


def new_issues(before: dict | None, after: dict, rules, others=()) -> list[tuple[str, str, str]]:
    """(field, rule, text) that `rules(after)` finds and `rules(before)` did not (nor `rules` of any of `others`: the
    other report of a merge brings its own old problems)."""
    old = [x for d in (before, *others) if d for x in rules(d)]
    fields = {(f, base(rule)) for f, rule, _ in old}        # 「（聯合報、三立）」 → 「（三立）」 is the same problem, fewer
    texts = {(base(rule), t) for _, rule, t in old}
    return [(f, rule, t) for f, rule, t in rules(after) if (f, base(rule)) not in fields and (base(rule), t) not in texts]


def _refuse(what: str, bad: list[tuple[str, str, str]]) -> None:
    if bad:
        raise LintRefused(f"{what} 會多出擋下的問題：" + "；".join(f"[{rule}] {f}：{t[:60]}" for f, rule, t in bad))


def promoted_report(r: dict) -> list[tuple[str, str, str]]:
    """The report's reminders that block like lint rules (lint_baseline.PROMOTED)."""
    return [x for x in warn_report(r) if promoted(x[1])]


# promoted reminders that facts_lint.warn_payload finds on the built page, not warn_report on the report itself
PAGE_RULES = frozenset({"判定：正確沒有 A／B 級來源", "貼文稱列空白", "同一則貼文判定不一致", "寫法：只有一般媒體，沒寫「據〇〇報導」"})
assert PAGE_RULES <= PROMOTED

POST_TEXT = None        # post id -> the post's text (for matching claims to posts, as the page does); loaded on first use


def _post_text():
    global POST_TEXT
    if POST_TEXT is None:
        try:
            from twmemokit.config import load_config
            from twmemokit.posts import open_store
            store = open_store(load_config())

            def POST_TEXT(pid):  # noqa: N802
                rec = store.get(pid)
                return " ".join(t for t in (rec.caption, rec.ocr_text) if t) if rec else ""
        except (OSError, ValueError, SystemExit):      # no data folder (a bare kit checkout): claims match no post
            POST_TEXT = lambda pid: ""  # noqa: E731
    return POST_TEXT


def _keys(rid: str, r: dict | None) -> set[str]:
    return {s.get("key") or f"{rid}#{s.get('id')}" for s in (r or {}).get("statements") or []}


def _sharing(rid: str, keys: set[str], skip: set[str]) -> list[tuple[str, dict]]:
    """The other reports on disk with a statement under one of `keys` (their verdicts and sources meet this one's on
    the same fact)."""
    out = []
    if not keys or not paths.FACTCHECKS.is_dir():
        return out
    for p in sorted(paths.FACTCHECKS.glob("*.json")):
        if p.stem in skip or p.stem == "policies":
            continue
        t = p.read_text(encoding="utf-8")
        if not any(k in t for k in keys):
            continue
        try:
            r = json.loads(t)
        except ValueError:
            continue
        if isinstance(r, dict) and _keys(r.get("report_id") or p.stem, r) & keys:
            out.append((p.stem, r))
    return out


def page_issues(rid: str, r: dict | None, sharing: list[tuple[str, dict]], keys: set[str],
                unsourced: set[str] | None = None) -> list[tuple[str, str, str]]:
    """(field, rule, text) of the PAGE_RULES reminders that concern report `rid` (None: not written yet) on a page
    built from it and `sharing`, in report_io's terms: claims[i].verdict, post <id>, fact <key>. `unsourced` collects
    the keys of its facts that have no source at all."""
    from twmemokit.facts_data import facts_payload
    from twmemokit.timeline_build import EVENTS_DIR
    reports = ([(rid, {**r, "report_id": rid})] if r else []) + list(sharing)
    if not reports:
        return []
    payload = facts_payload(paths.FACTCHECKS, EVENTS_DIR, post_text=_post_text(), mode="internal", reports=reports)
    claims = {c.get("text"): i for i, c in enumerate((r or {}).get("claims") or [])}
    if unsourced is not None:
        unsourced |= {f["key"] for f in payload.get("facts") or [] if f.get("key") in keys and f.get("needs_sources") == "none"}
    out = []
    for where, rule, text in warn_payload(payload):
        if rule not in PAGE_RULES:
            continue
        if rule == "判定：正確沒有 A／B 級來源" and where == rid:
            out.append((f"claims[{claims.get(text, '?')}].verdict", rule, text))
        elif rule == "貼文稱列空白" and where == rid:
            out.append((f"post {text}", rule, text))
        elif rule == "同一則貼文判定不一致" and f"{rid}:" in text:
            out.append((f"post {where}", rule, text.split("：", 1)[0]))
        elif rule.startswith("寫法：只有一般媒體") and where in keys:
            out.append((f"fact {where}", rule, text))
    return list(dict.fromkeys(out))


def new_page_issues(rid: str, before: dict | None, after: dict, others=(), pending=None) -> list[tuple[str, str, str]]:
    """The PAGE_RULES problems `after` has and `before` (with `others`, the reports merged into it) did not.

    `pending` ({report id: report}) are other reports as they will be once the same run has edited them too (report_edit:
    a post's verdict changed in every report that lists it under the same fact). `after` is checked against them instead
    of their copies on disk, so the check sees the end of the run, not a half-way state; `before` is still checked
    against the disk."""
    other_ids = {o.get("report_id") for o in others if o and o.get("report_id")}
    keys = _keys(rid, before) | _keys(rid, after) | {k for o in others if o for k in _keys(o.get("report_id") or "", o)}
    sharing = _sharing(rid, keys, {rid} | other_ids)
    unsourced: set[str] = set()
    old = page_issues(rid, before, sharing + [(o["report_id"], o) for o in others if o and o.get("report_id")], keys, unsourced)
    # a fact that had no source and now has one general-media source is better sourced, not a new problem
    old += [(f"fact {k}", "寫法：只有一般媒體，沒寫「據〇〇報導」", "") for k in unsourced]
    fields = {(f, rule) for f, rule, _ in old}
    texts = {(rule, t) for _, rule, t in old}
    ahead = sharing
    if pending:
        on_disk = {k for k, _ in sharing}
        ahead = [(k, pending.get(k, x)) for k, x in sharing] + [
            (k, x) for k, x in pending.items()
            if k not in on_disk and k != rid and k not in other_ids and _keys(k, x) & keys]
        # half-way through the run this report may not have reached its own post-verdict edit yet: a disagreement
        # with the planned reports that `before` already has is not this edit's doing
        for f, rule, t in page_issues(rid, before, ahead, keys):
            if rule == "同一則貼文判定不一致":
                fields.add((f, rule))
                texts.add((rule, t))
    return [(f, rule, t) for f, rule, t in page_issues(rid, after, ahead, keys)
            if (f, rule) not in fields and (rule, t) not in texts]


def gate(rid: str, before: dict | None, after: dict, others=(), pending=None) -> None:
    bad = new_issues(before, after, lint_report, others) + new_issues(before, after, promoted_report, others)
    if "claims" in after:                       # a whole report (rewrite_facts gates a single statement)
        bad += new_page_issues(rid, before, after, others, pending)
    _refuse(rid, bad)


def remind(rid: str, before: dict | None, after: dict, out=print, others=()) -> list[tuple[str, str, str]]:
    warns = new_issues(before, after, warn_report, others)
    for f, w, t in warns:
        out(f"  提醒 {rid} {f} [{w}] {t[:80]}")
    return warns


def gate_fact(key: str, before: dict | None, after: dict) -> None:
    _refuse(f"facts:{key}", new_issues(before, after, lint_fact))


def remind_fact(key: str, before: dict | None, after: dict, out=print) -> list[tuple[str, str, str]]:
    warns = new_issues(before, after, warn_fact)
    for f, w, t in warns:
        out(f"  提醒 facts:{key} {f} [{w}] {t[:80]}")
    return warns


def _load(path: Path) -> dict | None:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def write(path: str | Path, r: dict, rid: str | None = None) -> None:
    """Write report `r` to `path` unless it adds a blocking problem to what is on disk (LintRefused)."""
    path = Path(path)
    before = _load(path)
    rid = rid or r.get("report_id") or path.stem
    gate(rid, before, r)
    path.write_text(json.dumps(r, ensure_ascii=False, indent=2), encoding="utf-8")
    remind(rid, before, r)


def write_canon(path: str | Path, canon: dict) -> None:
    """Write the canonical facts unless a changed fact adds a blocking problem (LintRefused names every one)."""
    path = Path(path)
    before = _load(path) or {}
    changed = [k for k, f in canon.items() if isinstance(f, dict) and f != before.get(k)]
    bad = []
    for k in changed:
        try:
            gate_fact(k, before.get(k), canon[k])
        except LintRefused as err:
            bad.append(str(err))
    if bad:
        raise LintRefused("；".join(bad))
    path.write_text(json.dumps(canon, ensure_ascii=False, indent=2), encoding="utf-8")
    for k in changed:
        remind_fact(k, before.get(k), canon[k])


def duplicate_statements(r: dict, units: dict | None = None) -> list[tuple[str, list[tuple[str, str]]]]:
    """[(statement id, [(existing fact, reason)])] for this report's statements with no key that look like a fact
    already in the ledger (twmemokit/fact_match.py; principles §8.5: one matter, one key). A statement that is a
    different matter on purpose says why in `new_matter`; decisions in paths.MERGE_DECISIONS are respected."""
    from twmemokit import fact_match
    units = fact_match.load_units() if units is None else units
    rid = r.get("report_id") or ""
    own = {k for k, u in units.items() if any(a.startswith(rid + "#") for a in u["aliases"]) and rid}
    others = {k: u for k, u in units.items() if k not in own}
    out = []
    for s in r.get("statements") or []:
        if s.get("key") or (s.get("new_matter") or "").strip():
            continue
        if found := fact_match.matches_for(s, others):
            out.append((str(s.get("id")), found))
    return out


def refuse_duplicates(r: dict, units: dict | None = None) -> None:
    if dup := duplicate_statements(r, units):
        rows = "；".join(f"{sid} 可能就是 {'、'.join(f'{k}（{w}）' for k, w in found)}" for sid, found in dup)
        raise LintRefused(f"{r.get('report_id')} 有事實陳述可能和既有事實重複（原則 §8.5）：{rows}。"
                          "是同一件事就加 key 連過去；確定是不同的事就在陳述寫 new_matter 說明原因")


EMPTY_WHY = re.compile(r"^(?:同上|同前|如上|同|見上|略)[。.]?$")


def check_why(why) -> str:
    """The reason for an edit is kept in the log and often on the public 更正紀錄: it has to say something."""
    w = str(why or "").strip()
    if len(w) < 2 or EMPTY_WHY.match(w):
        raise ValueError(f"why 要寫出修改原因（不能是「{w}」）")
    return w
