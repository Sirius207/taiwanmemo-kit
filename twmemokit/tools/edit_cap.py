"""Edit cap per report: an agent may change a report at most CAP times (one tool run that changes it = one edit);
more needs a person's approval. Stops two agents (or sessions) from editing the same report back and forth for ever.

    uv run python -m twmemokit.tools.edit_cap status            # reports at or near the cap
    uv run python -m twmemokit.tools.edit_cap approve RID [N]   # a person allows N more edits (default CAP)

Edits are counted from the report's own revision entries (one timestamp = one run) since CAP_START; approvals are
kept in timeline/rewrites/edit-approvals.jsonl. report_edit.py, rejudge.py, fix_wording.py and judicial_a.py call check() before
writing and refuse when the cap is reached.
"""
from __future__ import annotations

import datetime
import json
import sys
from twmemokit import paths

ROOT = paths.ROOT
FC = paths.FACTCHECKS
APPROVALS = paths.REWRITES / "edit-approvals.jsonl"
CAP = 5
CAP_START = "2026-10-28T10:50"          # edits before the cap was introduced are not counted


class CapReached(Exception):
    pass


def runs(r: dict, now: str = "") -> int:
    """Distinct revision timestamps since CAP_START (a run that changes several things writes one timestamp),
    not counting `now` (the run in progress)."""
    return len({d for v in r.get("revisions") or [] if (d := v.get("date") or "") >= CAP_START and "T" in d and d != now})


def allowed(rid: str) -> int:
    extra = 0
    if APPROVALS.exists():
        for line in APPROVALS.read_text(encoding="utf-8").splitlines():
            if line.strip():
                a = json.loads(line)
                if a.get("rid") == rid:
                    extra += int(a.get("extra", CAP))
    return CAP + extra


def check(rid: str, r: dict, now: str = "") -> None:
    """Raise CapReached when this run would be one edit more than the report may get without approval."""
    n, cap = runs(r, now), allowed(rid)
    if n >= cap:
        raise CapReached(f"{rid} 已修改 {n} 次（上限 {cap}），要人工核可：uv run python -m twmemokit.tools.edit_cap approve {rid}")


def approve(rid: str, extra: int = CAP) -> None:
    APPROVALS.parent.mkdir(parents=True, exist_ok=True)
    with APPROVALS.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"rid": rid, "extra": extra, "approved_at": datetime.datetime.now().isoformat(timespec="seconds")},
                           ensure_ascii=False) + "\n")
    print(f"{rid}: {extra} more edits allowed (cap now {allowed(rid)})")


def status() -> None:
    rows = []
    for p in FC.glob("*.json"):
        r = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(r, dict) and (n := runs(r)) >= CAP - 2:
            rows.append((n, allowed(p.stem), p.stem))
    for n, cap, rid in sorted(rows, reverse=True):
        print(f"{rid}  {n}/{cap}" + ("  ← 要人工核可" if n >= cap else ""))
    print(f"{len(rows)} reports at {CAP - 2}+ edits")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["approve"] and len(a) >= 2:
        approve(a[1], int(a[2]) if len(a) > 2 else CAP)
    elif a[:1] == ["status"]:
        status()
    else:
        print(__doc__)
