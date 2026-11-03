"""The roster (people.yaml): who is who, party and role on a date, and drafting new names from reports.

    uv run python -m twmemokit.people roster        # merge new subject names into people.yaml as drafts
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path

import yaml

from twmemokit import paths

PEOPLE_PATH = paths.PEOPLE
PARTIES = ("國民黨", "民進黨", "民眾黨", "時代力量", "新黨")
CHINA_OFFICIAL = ("中國", "中共", "國台辦", "國務院台灣事務辦公室", "中國人民解放軍", "解放軍",
                  "中國海警", "中共中央", "統戰部", "中國外交部", "中華人民共和國")
INST_HINTS = ("府", "辦", "軍", "庭", "政府", "局", "處", "法院", "議會", "黨團", "署", "院", "部",
              "會", "公所", "黨", "隊", "所", "公司", "中心", "館", "聯盟", "建設", "食品", "集團")


def load_people(path: Path) -> tuple[dict[str, dict], dict[str, str]]:
    """({name: entry}, {alias or name: name}) from people.yaml; missing file → empty."""
    if not Path(path).exists():
        return {}, {}
    entries = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or []
    people, alias = {}, {}
    for e in entries:
        name = str(e["name"])
        people[name] = e
        alias[name] = name
        for a in e.get("aliases") or []:
            alias.setdefault(str(a), name)
    return people, alias


def party_at(entry: dict | None, date: str) -> tuple[str | None, str | None]:
    """(party, role) on that date: the affiliation whose from–to covers it, else the last one.
    Institutions carry a plain `party`."""
    if not entry:
        return None, None
    affs = entry.get("affiliations") or []
    if not affs:
        return entry.get("party"), None
    s = lambda v: "" if v is None else str(v)
    if date:
        for a in affs:
            if s(a.get("from")) <= date and (a.get("to") is None or date <= s(a.get("to")) + "~"):
                return a.get("party"), a.get("role")
    last = affs[-1]
    return last.get("party"), last.get("role")


# ---------- roster: draft entries for new names ----------

def inst_party(name: str) -> str | None:
    for p in PARTIES:
        if name.startswith(p) or (p == "國民黨" and name.startswith("中國國民黨")):
            return p
    if name in CHINA_OFFICIAL or name.startswith(("中國人民解放軍", "中共", "國台辦")):
        return "中國官方"
    return None


def _q(v) -> str:
    return "null" if v in (None, "") else json.dumps(str(v), ensure_ascii=False)


def merge_roster(reps, path: Path = PEOPLE_PATH) -> tuple[int, int]:
    """Refresh `claims:` counts and append names not in people.yaml (as needs_review drafts).
    Existing entries keep their kind/aliases/affiliations/party/source and all comments.
    Returns (new entries, updated counts)."""
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    entries = yaml.safe_load(text) or []
    canon = {}
    for e in entries:
        canon[str(e["name"])] = str(e["name"])
        for a in e.get("aliases") or []:
            canon.setdefault(str(a), str(e["name"]))
    count: dict[str, int] = {}
    for d in reps.values():
        for c in d.get("claims") or []:
            for s in c.get("subjects") or []:
                n = canon.get(s["name"], s["name"])
                count[n] = count.get(n, 0) + 1
    # update counts in place, block by block (keeps formatting and comments)
    lines, out, cur, updated = text.split("\n"), [], None, 0
    for ln in lines:
        if ln.startswith("- name:"):
            cur = str(yaml.safe_load(ln[2:])["name"])
        elif cur is not None and ln.startswith("  claims:"):
            new = f"  claims: {count.get(cur, 0)}"
            updated += new != ln
            ln = new
        out.append(ln)
    new_names = sorted((n for n in count if n not in canon), key=lambda n: (-count[n], n))
    add = []
    for n in new_names:
        party = inst_party(n)
        kind = "機構" if party or n.endswith(INST_HINTS) else "人物"
        add += [f"- name: {_q(n)}", f"  kind: {kind}"]
        add += [f"  party: {_q(party)}"] if kind == "機構" and party else (
            ["  affiliations: []"] if kind == "人物" else [])
        add += [f"  claims: {count[n]}", "  needs_review: true"]
    body = "\n".join(out).rstrip("\n")
    path.write_text(body + ("\n" + "\n".join(add) if add else "") + "\n", encoding="utf-8")
    return len(new_names), updated


def reports(fc_dir: Path = paths.FACTCHECKS) -> dict[str, dict]:
    """{report id: report} for every fact-check report (files with post_ids)."""
    out = {}
    for f in sorted(fc_dir.glob("*.json")):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        if isinstance(d, dict) and d.get("post_ids"):
            out[f.stem] = d
    return out


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="The roster (people.yaml).")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("roster")
    ap.parse_args(argv)
    added, updated = merge_roster(reports())
    print(f"people.yaml: {added} new name(s) (needs_review), {updated} count(s) refreshed")


if __name__ == "__main__":
    main()
