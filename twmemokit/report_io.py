"""Checks run every time a report or a canonical fact is written (principles §6.4), so a problem is caught by the tool
that makes it, not at the public export.

    gate(rid, before, after)       raise LintRefused when `after` has a facts_lint.lint_report problem, or a promoted
                                   reminder (lint_baseline.PROMOTED), that `before` did not
    remind(rid, before, after)     print the facts_lint.warn_report reminders `after` has and `before` did not
    write(path, r)                 gate against the file on disk, write, then remind
    gate_fact / remind_fact        the same for one canonical fact (lint_fact / warn_fact)
    write_canon(path, canon)       gate every changed fact against the file on disk, then write
    check_why(why)                 refuse an empty reason: blank, one character, or 「同上」「如上」

Only new problems count: a problem already in the report does not block an unrelated edit. A problem is old when the
report had the same rule on the same field, or the same rule on the same text (claim numbers shift when a claim is
added or dropped; wording changes when a field is edited).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from twmemokit.facts_lint import lint_fact, lint_report, warn_fact, warn_report
from twmemokit.lint_baseline import promoted


class LintRefused(ValueError):
    pass


def new_issues(before: dict | None, after: dict, rules, others=()) -> list[tuple[str, str, str]]:
    """(field, rule, text) that `rules(after)` finds and `rules(before)` did not (nor `rules` of any of `others`: the
    other report of a merge brings its own old problems)."""
    old = [x for d in (before, *others) if d for x in rules(d)]
    fields = {(f, rule) for f, rule, _ in old}
    texts = {(rule, t) for _, rule, t in old}
    return [(f, rule, t) for f, rule, t in rules(after) if (f, rule) not in fields and (rule, t) not in texts]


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


EMPTY_WHY = re.compile(r"^(?:同上|同前|如上|同|見上|略)[。.]?$")


def check_why(why) -> str:
    """The reason for an edit is kept in the log and often on the public 更正紀錄: it has to say something."""
    w = str(why or "").strip()
    if len(w) < 2 or EMPTY_WHY.match(w):
        raise ValueError(f"why 要寫出修改原因（不能是「{w}」）")
    return w
