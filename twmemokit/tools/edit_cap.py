"""Edit cap per report: an agent may change a report at most CAP (12) times (one tool run that changes it = one edit);
more needs a person's approval. Stops two agents (or sessions) from editing the same report back and forth for ever.

    uv run python -m twmemokit.tools.edit_cap status                                # reports at or near the cap
    uv run python -m twmemokit.tools.edit_cap approve RID [N]                       # N more edits for one report (default CAP)
    uv run python -m twmemokit.tools.edit_cap approve --round NAME --file IDS [N]    # N more edits (default 3) for every
                                                                                    # report id in IDS (one per line)

Only a person runs approve: an agent that reaches the cap stops and tells the person, and never approves itself.

Edits are counted from the report's own revision entries (one timestamp = one run) since CAP_START; approvals are
kept in timeline/rewrites/edit-approvals.jsonl and add up. report_edit.py, rejudge.py, fix_wording.py, points.py,
merge_reports.py and judicial_a.py call check() before writing and refuse when the cap is reached.

Record-only edits (RECORD_OPS: report_edit's search_summary, trail and confidence; judicial_a.searched) note what was
searched or how sure a claim is, and change nothing a reader is told is true: a run made only of them does not count and
is not refused at the cap. Their revisions carry "record": true (record()); older ones are recognised by their note
(LEGACY_RECORD). They are still logged with their before and after. A run mixing them with other edits counts once.
"""
from __future__ import annotations

import datetime
import json
import re
import sys
from pathlib import Path
from twmemokit import paths

ROOT = paths.ROOT
FC = paths.FACTCHECKS
APPROVALS = paths.REWRITES / "edit-approvals.jsonl"
CAP = 12                                # 8 until 2026-12-16: high-sensitivity reports go through several review rounds
ROUND_EXTRA = 3                         # approve --round: extra runs for each report in the round
CAP_START = "2026-10-28T10:50"          # edits before the cap was introduced are not counted
RECORD_OPS = frozenset({"search_summary", "trail", "confidence", "searched", "source_date"})     # record-only: not counted
# record-only notes written before revisions carried "record": report_edit's 「寫法：查詢紀錄／查核紀錄（…，只改紀錄）」 and
# judicial_a.searched's 「§3.5 官方來源查詢紀錄：…」
LEGACY_RECORD = re.compile(r"^(?:寫法：查[詢核]紀錄（.*，只改紀錄）$|§3\.5 官方來源查詢紀錄：|來源補上 Internet Archive 存檔連結)")


class CapReached(Exception):
    pass


def record(now: str, note: str) -> dict:
    """A revision entry for a record-only edit (RECORD_OPS), which runs() does not count."""
    return {"date": now, "change": note, "record": True}


def is_record(v: dict) -> bool:
    return v.get("record") is True or bool(LEGACY_RECORD.match(v.get("change") or ""))


def record_only(ops) -> bool:
    """True when every op of a run is record-only: the run is neither counted nor refused at the cap."""
    ops = list(ops)
    return bool(ops) and all(op in RECORD_OPS for op in ops)


def runs(r: dict, now: str = "") -> int:
    """Distinct revision timestamps since CAP_START (a run that changes several things writes one timestamp),
    not counting `now` (the run in progress) nor a timestamp whose revisions are all record-only."""
    return len({d for v in r.get("revisions") or []
                if (d := v.get("date") or "") >= CAP_START and "T" in d and d != now and not is_record(v)})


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
        raise CapReached(f"{rid} 已修改 {n} 次（上限 {cap}），要人工核可（由整理者執行）：uv run python -m twmemokit.tools.edit_cap approve {rid}")


def _write_approvals(rows: list[dict]) -> None:
    APPROVALS.parent.mkdir(parents=True, exist_ok=True)
    at = datetime.datetime.now().isoformat(timespec="seconds")
    with APPROVALS.open("a", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps({**row, "approved_at": at}, ensure_ascii=False) + "\n")


def approve(rid: str, extra: int = CAP) -> None:
    _write_approvals([{"rid": rid, "extra": extra}])
    print(f"{rid}: {extra} more edits allowed (cap now {allowed(rid)})")


def read_ids(path: str | Path) -> list[str]:
    """Report ids, one per line (a trailing .json is dropped; blank lines and # comments skipped), each once."""
    ids = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if (t := line.split("#", 1)[0].strip()) and (rid := t.split()[0].removesuffix(".json")) not in ids:
            ids.append(rid)
    return ids


def approve_round(name: str, path: str | Path, extra: int = ROUND_EXTRA) -> None:
    """A person allows `extra` more edits for every report in a review round, logged with the round's name."""
    ids = read_ids(path)
    _write_approvals([{"rid": rid, "extra": extra, "round": name} for rid in ids])
    print(f"{name}: {len(ids)} reports, {extra} more edits each")


def status() -> None:
    rows = []
    for p in FC.glob("*.json"):
        r = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(r, dict) and (n := runs(r)) >= CAP - 2:
            rows.append((n, allowed(p.stem), p.stem))
    for n, cap, rid in sorted(rows, reverse=True):
        print(f"{rid}  {n}/{cap}" + ("  ← 要人工核可" if n >= cap else ""))
    print(f"{len(rows)} reports at {CAP - 2}+ edits")


def main(a: list[str]) -> None:
    if a[:2] == ["approve", "--round"] and len(a) >= 5 and a[3] == "--file":
        approve_round(a[2], a[4], int(a[5]) if len(a) > 5 else ROUND_EXTRA)
    elif a[:1] == ["approve"] and len(a) >= 2 and not a[1].startswith("-"):
        approve(a[1], int(a[2]) if len(a) > 2 else CAP)
    elif a[:1] == ["status"]:
        status()
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
