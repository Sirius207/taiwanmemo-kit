"""The must-keep rules (profile core_rules.yaml): one short page the fact-check model reads before the full principles,
and the questions of the independent review checklist (tools/review_check.py). One list for both, so a rule the model
is told to keep is the rule the reviewer checks.

    uv run python -m twmemokit.core_rules        # print the page
"""
from __future__ import annotations

from twmemokit import profile

WHEN = ("always", "judicial", "closed", "accuse", "quote", "one_side", "wrong", "unverified", "roundup", "private", "filler")


def load() -> list[dict]:
    """[{"id", "ref", "must", "q"?, "when"?}] in id order (a site's override adds or rewrites entries by id)."""
    rules = profile.data("core_rules").get("rules") or {}
    out = []
    for rid in sorted(rules):
        r = rules[rid] or {}
        if not r.get("must"):
            continue
        if r.get("q") and r.get("when") not in WHEN:
            raise ValueError(f"core rule {rid}: when must be one of {WHEN}")
        out.append({"id": rid, **{k: r[k] for k in ("ref", "must", "q", "when") if r.get(k)}})
    return out


def questions(when: str) -> list[tuple[str, str, str]]:
    """(id, ref, question) of the rules asked in this case, in id order."""
    return [(r["id"], r.get("ref", ""), r["q"]) for r in load() if r.get("q") and r.get("when") == when]


def page() -> str:
    rules = load()
    if not rules:
        return ""
    lines = [f"## 必守 {len(rules)} 條（先讀這頁；完整規則與例子在後面的原則）", ""]
    lines += [f"{i}. {r['must']}（{r.get('ref', '')}）" for i, r in enumerate(rules, 1)]
    return "\n".join(lines)


if __name__ == "__main__":
    print(page())
