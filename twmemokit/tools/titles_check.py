"""Party / title check for fact text against people.yaml (the single title table) and across facts.

  uv run python -m twmemokit.tools.titles_check            # all facts
  uv run python -m twmemokit.tools.titles_check --missing  # also list labelled people not in people.yaml

Finds 「<黨><職稱><人名>」 phrases (e.g. 乙黨台北市議員王曉雯) in fact text and timeline points, then flags
  A. a party that people.yaml does not list for that person (same-name people: any of their entries counts),
  B. one person labelled with different parties in different facts (catches errors for people not in the table).
「前」「曾任」 labels and parties written after the name are not judged. Exit code 1 when anything is flagged."""
import collections, json, re, sys

from twmemokit import paths
from twmemokit.fact_points import points_text
from twmemokit.people import PEOPLE_PATH, load_people
ROOT = paths.ROOT

PARTIES = {"國民黨": "國民黨", "中國國民黨": "國民黨", "民進黨": "民進黨", "民主進步黨": "民進黨", "民眾黨": "民眾黨",
           "台灣民眾黨": "民眾黨", "社民黨": "社會民主黨", "社會民主黨": "社會民主黨", "時代力量": "時代力量", "時力": "時代力量",
           "台灣基進": "台灣基進", "基進黨": "台灣基進", "親民黨": "親民黨", "新黨": "新黨", "無黨籍": "無黨籍",
           "無黨團結聯盟": "無黨團結聯盟", "綠黨": "綠黨", "台灣綠黨": "綠黨"}
PARTY_RE = "|".join(sorted(PARTIES, key=len, reverse=True))
ROLE = r"(?:前|曾任|時任)?[一-鿿]{0,12}?(?:立委|立法委員|議員|議長|副議長|市長|縣長|副市長|副縣長|主席|副主席|秘書長|總召|黨團總召|召委|部長|局長|處長|鄉長|鎮長|區長|里長|村長|參選人|候選人|發言人|主委|黨主席|代表)?"
SEP = r"[，。；、與和及「」（）()\s]"
ROLE_REQ = r"(?:[\u4e00-\u9fff]{0,6}?(?:立委|議員|議長|市長|縣長|副市長|主席|秘書長|總召|部長|參選人|發言人|主委))"
SAME = {"無黨籍": {"無黨團結聯盟", "無黨籍"}}     # 無黨籍 is the usual label for 無黨團結聯盟 members
NAME_END = r"(?=[，。；、與和及「」（）()\s]|說|表示|指|稱|在|於|今|也|則|批|回應|質詢|提案|等)"


def facts():
    """(key, date, text) for every canonical fact and every report statement."""
    C = json.loads((paths.FACTS).read_text(encoding="utf-8")) if paths.FACTS.exists() else {}
    for k, v in C.items():
        yield k, v.get("date", ""), " ".join([v.get("text", ""), points_text(v.get("points"))])
    for p in sorted((paths.FACTCHECKS).glob("*.json")):
        try:
            r = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        if not isinstance(r, dict):
            continue
        rid = r.get("report_id") or p.stem
        for s in r.get("statements") or []:
            if s.get("key") or not s.get("text"):
                continue
            yield f"{rid}#{s.get('id')}", s.get("date", ""), " ".join([s["text"], points_text(s.get("points"))])


def labelled(text: str, names: list[str]):
    """(name, party, label) for each 「<黨><職稱><人名>」 in the text; skips 前/曾任/時任 labels."""
    for m in re.finditer(rf"({PARTY_RE})(?:籍)?({ROLE})", text):
        tail = text[m.end():m.end() + 6]
        name = next((n for n in names if tail.startswith(n)), None)
        if not name:
            continue
        label = m.group(0) + name
        if re.search(r"前|曾任|時任", m.group(2) or ""):
            continue
        yield name, PARTIES[m.group(1)], label


def main(show_missing: bool):
    people, alias = load_people(PEOPLE_PATH)
    persons = {n: e for n, e in people.items() if e.get("kind") == "人物"}
    known = {n: {a.get("party") for a in e.get("affiliations") or [] if a.get("party")} for n, e in persons.items()}
    for n in list(known):                         # same-name people are split as 「名（職稱）」: any of them counts
        base = n.split("（")[0]
        if base != n:
            known.setdefault(base, set()).update(known[n])
    # names to look for: everyone in the table plus names that appear right after a party+role label
    found = set()                                 # names written right after a party + role label
    for _, _, text in facts():
        found |= {m.group(2) for m in re.finditer(rf"({PARTY_RE})(?:籍)?{ROLE_REQ}([\u4e00-\u9fff]{{2,3}}?){NAME_END}", text)}
    names = sorted(set(persons) | set(alias) | found, key=len, reverse=True)
    seen = collections.defaultdict(list)          # name -> [(party, key, label)]
    flagged = []
    for key, _date, text in facts():
        for name, party, label in labelled(text, [n for n in names if n in text]):
            name = alias.get(name, name)
            seen[name].append((party, key, label))
            if known.get(name) and party not in known[name] and not (known[name] & SAME.get(party, set())):
                flagged.append(("A 與人物表不符", key, label, "人物表：" + "／".join(sorted(known[name]))))
    for name, rows in seen.items():               # B: inconsistent across facts (people.yaml or not)
        parties = {p for p, _, _ in rows}
        parties = {next((k for k, v in SAME.items() if p in v), p) for p in parties}
        if len(parties) > 1 and not (known.get(name) and parties <= known[name] | {"無黨籍"}):
            for _p, key, label in rows:
                flagged.append(("B 各則不一致", key, label, f"{name} 被寫成：" + "／".join(sorted(parties))))
    for n, e in persons.items():                  # C: one entry, several parties, no dates → party chips guess
        affs = [a for a in e.get("affiliations") or [] if a.get("party")]
        if len({a["party"] for a in affs}) > 1 and not all(a.get("from") for a in affs):
            flagged.append(("C 人物表需拆分或補日期", "people.yaml", n, "／".join(f"{a['party']}{a.get('role') or ''}" for a in affs)))
    for kind, key, label, note in sorted(set(flagged)):
        print(f"{kind}\t{key}\t{label}\t{note}")
    if show_missing:                              # people labelled in facts but without a party in the table
        miss = collections.Counter()
        for _key, _date, text in facts():
            for m in re.finditer(rf"({PARTY_RE})(?:籍)?{ROLE_REQ}([一-鿿]{{2,3}}?){NAME_END}", text):
                n = m.group(2)
                if not known.get(alias.get(n, n)):
                    miss[(n, PARTIES[m.group(1)])] += 1
        print("\n# labelled in facts but no party in people.yaml (name, party as written, count)")
        for (n, p), c in miss.most_common(60):
            print(f"{n}\t{p}\t{c}")
    print(f"\n{len(set(flagged))} flagged", file=sys.stderr)
    return 1 if flagged else 0


if __name__ == "__main__":
    sys.exit(main("--missing" in sys.argv))
