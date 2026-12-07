"""Which reports the three-role review panel has read (principles §8.10; skill memo-review-panel): one line per report
per step in timeline/reviews/panel.jsonl, so the internal facts page can show 「未經角色審查／角色審查中／角色審查通過」
and filter by it.

    uv run python -m twmemokit.tools.panel_log add --topic 2026-12-panel --round 1 --status reviewing RID …
    uv run python -m twmemokit.tools.panel_log add --topic 2026-12-panel --round 2 --status accepted --file ids.txt
    uv run python -m twmemokit.tools.panel_log status                 # reports per status, by topic

--status: `reviewing` (the panel is reading it or its fixes; round N) or `accepted` (all three roles accepted it).
The latest line for a report wins. A report never logged is 「未經角色審查」.
"""
from __future__ import annotations

import argparse
import datetime
import json
import sys
from collections import Counter
from pathlib import Path

from twmemokit import paths

LEDGER = paths.TIMELINE / "reviews" / "panel.jsonl"
STATUSES = ("reviewing", "accepted")
LABEL = {None: "未經角色審查", "reviewing": "角色審查中", "accepted": "角色審查通過"}


def load(ledger: Path = LEDGER) -> dict[str, dict]:
    """{report id: its latest entry}."""
    out: dict[str, dict] = {}
    if Path(ledger).exists():
        for line in Path(ledger).read_text(encoding="utf-8").splitlines():
            if line.strip():
                e = json.loads(line)
                out[e["rid"]] = e
    return out


def fact_status(report_ids: list[str], latest: dict[str, dict]) -> dict:
    """A fact's panel status from its reports: the least advanced one (one report not read yet → 未經角色審查)."""
    rank = {None: 0, "reviewing": 1, "accepted": 2}
    states = [(latest.get(r) or {}).get("status") for r in report_ids] or [None]
    worst = min(states, key=lambda s: rank.get(s, 0))
    rounds = [latest[r]["round"] for r in report_ids if r in latest]
    return {"status": worst or "", "label": LABEL[worst], "round": max(rounds) if rounds else 0}


def add(rids: list[str], topic: str, rnd: int, status: str, ledger: Path = LEDGER) -> int:
    if status not in STATUSES:
        raise ValueError(f"status must be one of {STATUSES}")
    Path(ledger).parent.mkdir(parents=True, exist_ok=True)
    now = datetime.datetime.now().isoformat(timespec="seconds")
    with Path(ledger).open("a", encoding="utf-8") as f:
        for r in dict.fromkeys(x.strip() for x in rids if x.strip()):
            f.write(json.dumps({"rid": r, "topic": topic, "round": rnd, "status": status, "date": now}, ensure_ascii=False) + "\n")
    return len(dict.fromkeys(x for x in rids if x.strip()))


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add")
    a.add_argument("--topic", required=True)
    a.add_argument("--round", type=int, required=True)
    a.add_argument("--status", required=True, choices=STATUSES)
    a.add_argument("--file", help="a file of report ids, one per line")
    a.add_argument("rids", nargs="*")
    sub.add_parser("status")
    o = ap.parse_args(argv)
    if o.cmd == "add":
        rids = list(o.rids) + (Path(o.file).read_text(encoding="utf-8").split() if o.file else [])
        print(f"{add(rids, o.topic, o.round, o.status)} reports logged as {o.status} (round {o.round}, {o.topic})")
        return 0
    latest = load()
    for topic, n in sorted(Counter((e["topic"], e["status"], e["round"]) for e in latest.values()).items()):
        print(f"{topic[0]}  round {topic[2]}  {LABEL[topic[1]]}: {n}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
