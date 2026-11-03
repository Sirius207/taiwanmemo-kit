"""Wording rules for every AI-written text (summaries, titles, tags, answers).

Original post text is never rewritten; these rules only steer what the models write, and
SYNONYMS lets searches for one form also find posts that use the other.
"""
from __future__ import annotations

from twmemokit import profile

_T = profile.data("terms")
# Appended to prompts that generate Chinese text (profile terms.yaml `prompt`).
TERMS = _T.get("prompt") or ""
# Search-term variants: a query for either form also matches the other.
SYNONYMS: dict[str, list[str]] = dict(_T.get("synonyms") or {})
# reader-facing words to avoid: [{word, pattern, instead}] (facts_lint blocks them under the rule name `word`)
BANNED: list[dict] = list(_T.get("banned") or [])


def variants(term: str) -> list[str]:
    """The term plus its synonym forms (also inside longer terms, e.g. 中配參政 -> 陸配參政)."""
    out = [term]
    for word, alts in SYNONYMS.items():
        if word in term:
            out += [term.replace(word, alt) for alt in alts]
    return list(dict.fromkeys(out))
