"""Source credibility tiers (timeline_sources.yaml): rank media posts above personal ones."""
from __future__ import annotations
from pathlib import Path

import yaml

PERSONAL = "個人"
Tiers = list[tuple[str, set[str]]]          # [(label, accounts)] in rank order


def load_tiers(path: str | Path) -> Tiers:
    p = Path(path)
    if not p.exists():
        return []
    data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    return [(t["label"], {str(a) for a in t.get("accounts") or []})
            for t in data.get("tiers") or []]


def tier_of(username: str, tiers: Tiers) -> tuple[int, str]:
    """(rank, label); rank 1 = most credible, personal accounts rank last."""
    for i, (label, accounts) in enumerate(tiers, 1):
        if username in accounts:
            return i, label
    return len(tiers) + 1, PERSONAL
