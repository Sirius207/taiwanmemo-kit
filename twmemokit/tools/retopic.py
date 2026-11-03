"""Set a fact's [地區, 子分類] pairs to the fixed list in twmemokit/topics.py (principles §8.6).

  uv run python -m twmemokit.tools.retopic apply FILE.json      # [{"key": "...", "region_topics": [["台北", "交通與建設"]], "why": "..."}]
  uv run python -m twmemokit.tools.retopic normalize [--apply]  # rewrite old names already stored in the data onto the fixed list

A keyed fact with a canon entry in timeline/facts.json is written there (the canon wins over the statements);
otherwise every statement with that key (or "<report id>#<statement id>") is written. Only the classification
changes: no revision entry, human confirmation stays. Every change is logged to timeline/rewrites/topics.jsonl.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

from twmemokit import paths
from twmemokit.locks import save_lock  # noqa: E402
from twmemokit.topics import is_fixed, normalize  # noqa: E402
ROOT = paths.ROOT

FC = paths.FACTCHECKS
CANON = paths.FACTS
LOG = paths.REWRITES / "topics.jsonl"


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _write(path: Path, data) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _log(rows: list[dict]) -> None:
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")


def _reports():
    for p in sorted(FC.glob("*.json")):
        try:
            yield p, json.loads(p.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue


def apply(edits: list[dict]) -> int:
    for e in edits:
        bad = [x for x in e["region_topics"] if not is_fixed(*x)]
        if bad:
            raise SystemExit(f"{e['key']}: not on the fixed list (twmemokit/topics.py): {bad}")
    log = []
    with save_lock():
        canon = json.loads(CANON.read_text(encoding="utf-8")) if CANON.exists() else {}
        todo = {e["key"]: e for e in edits}
        for key, e in todo.items():
            if key in canon:
                log.append({"date": _now(), "key": key, "where": "facts.json", "before": canon[key].get("region_topics"),
                            "after": e["region_topics"], "why": e.get("why", "")})
                canon[key]["region_topics"] = e["region_topics"]
                e["done"] = True
        if any(e.get("done") for e in todo.values()):
            _write(CANON, canon)
        for path, r in _reports():
            rid, changed = r.get("report_id") or path.stem, False
            for s in r.get("statements") or []:
                e = todo.get(s.get("key")) or todo.get(f"{rid}#{s.get('id')}")
                if not e or (s.get("key") in canon):
                    continue
                log.append({"date": _now(), "key": e["key"], "where": f"{rid}#{s.get('id')}", "before": s.get("region_topics"),
                            "after": e["region_topics"], "why": e.get("why", "")})
                s["region_topics"] = e["region_topics"]
                e["done"] = changed = True
            if changed:
                _write(path, r)
    missing = [k for k, e in todo.items() if not e.get("done")]
    _log(log)
    print(f"set {len(log)} places for {len(todo) - len(missing)} facts")
    if missing:
        print("not found:", missing, file=sys.stderr)
        return 1
    return 0


def _norm_list(rt):
    out = []
    for r, t in rt or []:
        x = list(normalize(r, t))
        if x[1] and x not in out:
            out.append(x)
    return out


def normalize_stored(write: bool) -> int:
    """Old names in explicit region_topics -> fixed names; pairs that map to nothing are listed, not dropped."""
    log, unmapped = [], []
    with save_lock():
        canon = json.loads(CANON.read_text(encoding="utf-8")) if CANON.exists() else {}
        dirty = False
        for key, c in canon.items():
            if c.get("region_topics"):
                new = _norm_list(c["region_topics"])
                unmapped += [(key, x) for x in c["region_topics"] if not normalize(*x)[1]]
                if new != c["region_topics"] and len(new) >= 1:
                    log.append({"date": _now(), "key": key, "where": "facts.json", "before": c["region_topics"], "after": new,
                                "why": "子分類改用固定名稱"})
                    c["region_topics"], dirty = new, True
        if write and dirty:
            _write(CANON, canon)
        for path, r in _reports():
            rid, changed = r.get("report_id") or path.stem, False
            for s in r.get("statements") or []:
                if not s.get("region_topics"):
                    continue
                shared = (canon.get(s.get("key")) or {}).get("region_topics")
                new = _norm_list(shared or s["region_topics"])     # a canon entry wins on the page: keep the copy in step
                where = f"{rid}#{s.get('id')}"
                unmapped += [(where, x) for x in (shared or s["region_topics"]) if not normalize(*x)[1]]
                if new != s["region_topics"] and len(new) >= 1:
                    log.append({"date": _now(), "key": s.get("key") or where, "where": where, "before": s["region_topics"],
                                "after": new, "why": "子分類改用固定名稱"})
                    s["region_topics"], changed = new, True
            if write and changed:
                _write(path, r)
    print(f"{len(log)} places {'rewritten' if write else 'would change'}; {len(unmapped)} pairs map to nothing")
    for w, x in unmapped:
        print("  unmapped:", w, x)
    if write:
        _log(log)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("apply")
    a.add_argument("file")
    n = sub.add_parser("normalize")
    n.add_argument("--apply", action="store_true")
    args = ap.parse_args()
    if args.cmd == "apply":
        return apply(json.loads(Path(args.file).read_text(encoding="utf-8")))
    return normalize_stored(args.apply)


if __name__ == "__main__":
    sys.exit(main())
