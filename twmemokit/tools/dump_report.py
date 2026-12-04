"""One report as plain text for a review agent (skill memo-review-panel): summary, claims with
explanations and sources (tier), post verdicts, facts, and with --posts the full caption and image text of every post.
Agents don't read timeline/ themselves; they get these files.

    uv run python -m twmemokit.tools.dump_report RID [--posts]               # to stdout
    uv run python -m twmemokit.tools.dump_report --out DIR RID [RID …] --posts # one DIR/RID.txt per report
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from twmemokit import paths
from twmemokit.config import load_config  # noqa: E402
from twmemokit.evidence_tiers import tier_for  # noqa: E402
from twmemokit.fact_points import point_line
from twmemokit.posts import open_store
ROOT = paths.ROOT


def dump(rid: str, posts: bool, store, canon: dict) -> str:
    r = json.load(open(paths.FACTCHECKS / f"{rid}.json", encoding="utf-8"))
    out = [f"checked_by: {r.get('checked_by')}", f"SUMMARY: {r.get('summary')}"]
    pids = r.get("post_ids") or []
    for i, c in enumerate(r.get("claims") or []):
        out.append(f"\n[c{i}] {c['verdict']} | {c['text']}\n  E: {c.get('explanation')}")
        out += [f"  - {e.get('publisher')} ({tier_for(e.get('url') or '', e.get('tier'))}) {e.get('date', '')} 〈{e.get('title')}〉 {e.get('url')}"
                for e in c.get("evidence") or []]
    out.append("")
    for p, v in (r.get("post_verdicts") or {}).items():
        n = f"P{pids.index(p) + 1}" if p in pids else "P?"
        out.append(f"PV {n} {p}: {v.get('verdict_tag')} | said={v.get('said')} | note={v.get('note')}")
    out.append(f"posts without verdict: {[f'P{i + 1}' for i, p in enumerate(pids) if p not in (r.get('post_verdicts') or {})]}")
    for s in r.get("statements") or []:
        b = canon.get(s.get("key")) if s.get("key") else None
        out.append(f"FACT {s.get('id')} {'(shared ' + s['key'] + ')' if b else ''}: {(b or s).get('text')}")
        out += [f"   • {point_line(x)}" for x in (b or {}).get("points") or []]
    if posts:
        for i, p in enumerate(pids):
            rec = store.get(p)
            if rec:
                out.append(f"\n--- P{i + 1} {p} @{rec.username}\nCAPTION: {rec.caption}\nIMAGE: {(rec.ocr_text or '')[:2500]}")
    return "\n".join(out) + "\n"


def main(argv: list[str]) -> None:
    posts = "--posts" in argv
    args = [a for a in argv if a != "--posts"]
    out_dir = None
    if args[:1] == ["--out"]:
        out_dir, args = Path(args[1]), args[2:]
        out_dir.mkdir(parents=True, exist_ok=True)
    store = open_store(load_config())
    canon = json.load(open(paths.FACTS, encoding="utf-8")) if paths.FACTS.exists() else {}
    for rid in args:
        text = dump(rid, posts, store, canon)
        if out_dir:
            (out_dir / f"{rid}.txt").write_text(text, encoding="utf-8")
        else:
            print(text)


if __name__ == "__main__":
    main(sys.argv[1:]) if len(sys.argv) > 1 else print(__doc__)
