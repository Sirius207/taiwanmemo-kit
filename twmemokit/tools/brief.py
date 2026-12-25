"""Write a report's 重點 (twmemokit/brief.py): short bullets beside the full text, which stays as it is.

    uv run python -m twmemokit.tools.brief apply FILE.json [--check]   # [{"rid", "brief": {"end", "ok", "fix", "missing", "view"}}, …]
    uv run python -m twmemokit.tools.brief stale                       # reports whose claims changed after the bullets were written

Refuses a number or a 「quote」 that is neither in the report nor in its posts, a source the report does not have, and
bullets with no 小結. --check only reports. Verdicts, sources and a human confirmation are not touched; every write goes to
timeline/rewrites/briefs.jsonl with the before and after.
"""
from __future__ import annotations

import datetime
import glob
import json
import sys

from twmemokit import paths
from twmemokit.brief import basis, current, problems
from twmemokit.locks import save_lock
from twmemokit.report_io import LintRefused, write
from twmemokit.tools.edit_cap import CapReached, check
from twmemokit.tools.fix_wording import _posts_text as posts_text

FC = paths.FACTCHECKS
LOG = paths.REWRITES / "briefs.jsonl"


def run_apply(path: str, dry: bool = False) -> tuple[int, int]:
    now = datetime.datetime.now().isoformat(timespec="seconds")
    done = refused = 0
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with save_lock(), LOG.open("a", encoding="utf-8") as log:
        for e in json.load(open(path, encoding="utf-8")):
            rid, f = e["rid"], FC / f"{e['rid']}.json"
            if not f.exists():
                bad = ["沒有這份報告"]
            else:
                r = json.loads(f.read_text(encoding="utf-8"))
                bad = problems(r, e["brief"], posts_text(r))
            if not bad:
                before, new = r.get("brief"), {**e["brief"], "basis": basis(r)}
                if new == before:
                    continue
                r["brief"] = new
                r["revisions"] = (r.get("revisions") or []) + [{"date": now, "change": "寫法：重點列點（只改用字）"}]
                try:
                    check(rid, r, now)
                    if not dry:
                        write(str(f), r)
                except (CapReached, LintRefused) as err:
                    bad = [str(err)]
            if bad:
                refused += 1
                print("REFUSED", rid, "；".join(bad))
                continue
            done += 1
            if not dry:
                log.write(json.dumps({"date": now, "rid": rid, "before": before, "after": new}, ensure_ascii=False) + "\n")
    print(f"{done} {'would be written' if dry else 'written'}, {refused} refused")
    return done, refused


def stale() -> list[str]:
    out = []
    for f in sorted(glob.glob(str(FC / "*.json"))):
        r = json.load(open(f, encoding="utf-8"))
        if isinstance(r, dict) and r.get("brief") and not current(r):
            out.append(r.get("report_id") or "")
    print("\n".join([*out, f"{len(out)} reports whose 重點 must be written again"]))
    return out


if __name__ == "__main__":
    if sys.argv[1:2] == ["apply"] and len(sys.argv) > 2:
        sys.exit(1 if run_apply(sys.argv[2], "--check" in sys.argv)[1] else 0)
    elif sys.argv[1:2] == ["stale"]:
        stale()
    else:
        print(__doc__)
