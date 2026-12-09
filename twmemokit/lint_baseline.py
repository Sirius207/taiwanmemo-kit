"""Reminders promoted to blocking, against a baseline (principles §6.4).

A promoted reminder (PROMOTED) blocks like a lint rule, except where it is already in the baseline file
(paths.LINT_BASELINE, timeline/lint-baseline.json): the ones there when it was written are a to-do list, not a stop.
A new one stops lint_text (exit 1), the public export, and the report tools (twmemokit/report_io.py, which compare
the report with its own earlier version instead).

    uv run python -m twmemokit.tools.lint_text                      # promoted reminders beyond the baseline count as issues
    uv run python -m twmemokit.tools.lint_text --baseline           # write the baseline from what is there now
    uv run python -m twmemokit.tools.lint_text --baseline --prune   # drop what has been fixed; add nothing

Only the organizer resets the baseline (--baseline without --prune): it turns new problems into old ones.
Entries are counted per (where, field, rule), without the text, so rewording a flagged line without fixing it stays
old, and a second claim of a report with the same problem is new.
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from twmemokit import paths

PROMOTED = frozenset({
    "判定：正確沒有 A／B 級來源",              # §4: 正確 means it matches A/B evidence
    "判定：司法沒有 A 級來源",                 # §3.5: not searched yet (searched and not found is 「司法查無 A 級來源」)
    "寫法：點名了沒附上的來源",               # §6.2
    "貼文稱列空白",                          # §6.3
    "同一則貼文判定不一致",                   # §6.3
    "寫法：只有一般媒體，沒寫「據〇〇報導」",    # §8.3 point 6
    "判定：判定比查證寬",                    # §10.4 point 1
    "判定：無法確認沒有查詢紀錄",              # §0.4, §4
    "用語：寫了內部資料名稱",                 # §6.0
    "判定：摘要標確實說過，主張沒有判確實說過",  # §6.3
    "判定：錯誤沒有反駁的來源",               # §4 (2026-12-09: 19 of 19 real in the clean-up)
    "用語：標題把未證實的主張寫成事件",          # §6.0
    "寫法：無法確認沒寫還缺什麼",               # §4
    "寫法：轉載平台沒標原始媒體",               # §6.2
    "寫法：來源沒有日期",                     # §6.1
})


def base(rule: str) -> str:
    """The rule without its detail in （…）: 「寫法：點名了沒附上的來源（甲報）」 → 「寫法：點名了沒附上的來源」."""
    return rule.split("（", 1)[0]


def promoted(rule: str) -> bool:
    return base(rule) in PROMOTED


def key(where: str, field: str, rule: str) -> str:
    return f"{where}|{field}|{base(rule)}"


def counts(rows) -> Counter:
    """rows: (where, field, rule, text) — the promoted ones counted by key."""
    return Counter(key(w, f, r) for w, f, r, _ in rows if promoted(r))


def load(path: Path | None = None) -> Counter:
    p = Path(path or paths.LINT_BASELINE)
    return Counter(json.loads(p.read_text(encoding="utf-8"))) if p.exists() else Counter()


def save(c: Counter, path: Path | None = None) -> None:
    p = Path(path or paths.LINT_BASELINE)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(dict(sorted(c.items())), ensure_ascii=False, indent=0), encoding="utf-8")


def prune(current: Counter, old: Counter) -> Counter:
    """The baseline with what has been fixed taken out (never more than before)."""
    return Counter({k: min(n, current[k]) for k, n in old.items() if current[k]})


def over(rows, baseline: Counter) -> list:
    """The promoted rows beyond the baseline: per key, the ones after the first baseline[key]."""
    seen: Counter = Counter()
    out = []
    for row in rows:
        w, f, r, _ = row
        if not promoted(r):
            continue
        k = key(w, f, r)
        seen[k] += 1
        if seen[k] > baseline.get(k, 0):
            out.append(row)
    return out
