"""Sampling audit before a deploy: a sample of the reports behind public facts, drawn evenly across sensitivity levels
(1–5), each checked against the must-keep rules (profile core_rules.yaml) by someone who did not write it. The
score is the error rate per rule: how often a rule the model is told to keep was found broken.

    uv run python -m twmemokit.tools.sample_audit draw [--n 20] [--seed S] [--out DIR]   # DIR/sheet.json + one questions file per report
    uv run python -m twmemokit.tools.sample_audit score DIR [DIR …]                        # error rate per rule, from DIR/<rid>.answers.json

`draw` splits n across the sensitivity levels that have reports (the remainder goes to the highest levels) and picks
at random within each; the seed is kept in the sheet so the sample can be drawn again. The questions are the report's
independent-review checklist (tools/review_check.py), so an auditor answers them the same way: 符合, 不符 or 無法判斷
with a reason. Answers stay in the audit folder: they are not saved into the reports, and a 不符 is fixed with the
report tools like any other finding. Nothing here blocks a deploy.
"""
from __future__ import annotations

import datetime
import json
import random
import sys
from collections import Counter
from pathlib import Path

from twmemokit import paths
from twmemokit.core_rules import load as load_rules
from twmemokit.tools import review_check

ANSWERS = review_check.ANSWERS


def allocate(levels: dict[int, int], n: int) -> dict[int, int]:
    """How many reports to draw at each sensitivity level: n split evenly over the levels that have any, the
    remainder to the highest levels, never more than a level has."""
    present = sorted((s for s, k in levels.items() if k), reverse=True)
    out = dict.fromkeys(present, 0)
    left = n
    while left and any(out[s] < levels[s] for s in present):
        for s in present:
            if left and out[s] < levels[s]:
                out[s] += 1
                left -= 1
    return out


def draw(n: int = 20, seed: int | None = None, by_report: dict[str, int] | None = None) -> dict:
    """{"date", "seed", "n", "items": [{"rid", "sens"}]}: the stratified sample."""
    seed = random.randrange(1 << 30) if seed is None else seed
    by_report = review_check._facts_by_report(1) if by_report is None else by_report
    strata: dict[int, list[str]] = {}
    for rid, s in by_report.items():
        if (paths.FACTCHECKS / f"{rid}.json").exists():
            strata.setdefault(s, []).append(rid)
    rng = random.Random(seed)
    items = []
    for s, k in allocate({s: len(v) for s, v in strata.items()}, n).items():
        items += [{"rid": rid, "sens": s} for rid in rng.sample(sorted(strata[s]), k)]
    return {"date": datetime.date.today().isoformat(), "seed": seed, "n": len(items), "items": items}


def write_sheet(sheet: dict, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "sheet.json").write_text(json.dumps(sheet, ensure_ascii=False, indent=1), encoding="utf-8")
    for it in sheet["items"]:
        r = json.loads((paths.FACTCHECKS / f"{it['rid']}.json").read_text(encoding="utf-8"))
        qs = {"rid": it["rid"], "questions": review_check.checklist(r)}
        (out / f"{it['rid']}.questions.json").write_text(json.dumps(qs, ensure_ascii=False, indent=1), encoding="utf-8")


def score(dirs: list[Path]) -> dict:
    """{"rules": {core id: {"checked", "broken", "rate"}}, "levels": {sens: {"reports", "broken"}}, "missing": [rid]}."""
    checked, broken, missing = Counter(), Counter(), []
    lv_reports, lv_broken = Counter(), Counter()
    for d in dirs:
        sheet = json.loads((d / "sheet.json").read_text(encoding="utf-8"))
        for it in sheet["items"]:
            qf, af = d / f"{it['rid']}.questions.json", d / f"{it['rid']}.answers.json"
            if not af.exists():
                missing.append(it["rid"])
                continue
            core = {q["id"]: q.get("core") or q.get("rule") for q in json.loads(qf.read_text(encoding="utf-8"))["questions"]}
            answers = json.loads(af.read_text(encoding="utf-8")).get("answers") or []
            bad_here = 0
            for a in answers:
                if a.get("answer") not in ANSWERS or a.get("id") not in core:
                    raise ValueError(f"{af}: answer {a!r} is not one of {ANSWERS} for a listed question")
                if a["answer"] == "無法判斷":
                    continue
                checked[core[a["id"]]] += 1
                if a["answer"] == "不符":
                    broken[core[a["id"]]] += 1
                    bad_here += 1
            lv_reports[it["sens"]] += 1
            lv_broken[it["sens"]] += bool(bad_here)
    rules = {k: {"checked": checked[k], "broken": broken[k], "rate": round(broken[k] / checked[k], 3)} for k in checked}
    levels = {s: {"reports": lv_reports[s], "broken": lv_broken[s]} for s in sorted(lv_reports, reverse=True)}
    return {"rules": rules, "levels": levels, "missing": missing}


def table(result: dict) -> str:
    must = {r["id"]: r for r in load_rules()}
    lines = ["| 規則 | 章節 | 查了 | 不符 | 錯誤率 |", "|---|---|---|---|---|"]
    for k, v in sorted(result["rules"].items(), key=lambda kv: (-kv[1]["rate"], kv[0])):
        r = must.get(k, {})
        lines.append(f"| {k} {r.get('must', '')[:30]} | {r.get('ref', '')} | {v['checked']} | {v['broken']} | {v['rate']:.0%} |")
    lines += ["", "| 敏感度 | 抽查份數 | 有不符的份數 |", "|---|---|---|"]
    lines += [f"| {s} | {v['reports']} | {v['broken']} |" for s, v in result["levels"].items()]
    if result["missing"]:
        lines += ["", "還沒有答案：" + "、".join(result["missing"])]
    return "\n".join(lines)


def _opt(argv: list[str], name: str, default):
    return type(default)(argv[argv.index(name) + 1]) if name in argv else default


def main(argv: list[str]) -> int:
    if argv[:1] == ["draw"]:
        seed = int(argv[argv.index("--seed") + 1]) if "--seed" in argv else None
        out = Path(_opt(argv, "--out", str(paths.EXPORTS / "review" / "sample-audit" / datetime.date.today().isoformat())))
        sheet = draw(_opt(argv, "--n", 20), seed)
        write_sheet(sheet, out)
        print(f"{sheet['n']} reports (seed {sheet['seed']}) → {out}")
        for s, k in Counter(it["sens"] for it in sheet["items"]).most_common():
            print(f"  敏感度 {s}: {k}")
        return 0
    if argv[:1] == ["score"] and len(argv) > 1:
        print(table(score([Path(a) for a in argv[1:]])))
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
