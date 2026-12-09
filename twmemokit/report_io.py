"""Checks run every time a report or a canonical fact is written (principles §6.4), so a problem is caught by the tool
that makes it, not at the public export.

    gate(rid, before, after)       raise LintRefused when `after` has a facts_lint.lint_report problem, or a promoted
                                   reminder (lint_baseline.PROMOTED), that `before` did not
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

from twmemokit.facts_lint import lint_fact, lint_report, warn_fact, warn_report
from twmemokit.lint_baseline import base, promoted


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


def gate(rid: str, before: dict | None, after: dict, others=()) -> None:
    _refuse(rid, new_issues(before, after, lint_report, others) + new_issues(before, after, promoted_report, others))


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
