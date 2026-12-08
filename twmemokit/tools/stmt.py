"""Write verified statements + perspectives into fact-check reports (prototype for /facts/).
S(text, type, actors, claims, ev=[url substrings], date="", place="", differs=[(post, fact)], unverified="", policy="", key="", points=(), rt=[[地區, 子分類]])
P(who, stance, says, ev=url substring or "")
Rules: unverified/部分證實 only for parts of THIS statement's own content; anything else the post said that
could not be verified stays in the post's fact-check, never attached to a statement. Proposals satisfy
action wording (「加速…」「刪除…」) — no 差異 note just because it did not pass; state the stage in the text.
One matter = one statement: a proposal and its outcome, a plan and its progress, a law and the court ruling on it, an incident and its court case go in one statement (separate statements only for different matters or a different actor's words).
Each statement must stand alone: name the budget item / bill / person it is about (no 「此舉」「兩案」「她」 pointing outside the sentence); 預算刪凍 always names agency + item + amount.
A statement never asserts that something was NOT confirmed (「官方未證實…」): that is the post check's status.
Type: everything in a bill's life (提案、一讀、逕付二讀、三讀) is 提案; 表決 is only for non-bill votes (人事同意權 etc.).
Points: plain strings, or timeline points {"date", "role", "actors", "text"} (twmemokit/fact_points.py; convert old ones with twmemokit.tools.points).
Region: every statement carries region_topics [[地區, 子分類]] from the fact itself, never the post's lane; 子分類 only from the fixed list in twmemokit/topics.py (principles §8.6)."""
import json, datetime
from twmemokit import paths
from twmemokit.locks import save_lock
from twmemokit.topics import is_fixed
FC = str(paths.FACTCHECKS) + "/"
TYPES = {"言論", "提案", "表決", "預算刪凍", "行政作為", "司法", "事件", "法規", "紀錄", "與中國官方往來", "軍事行動", "其他"}
STANCES = {"當事人", "支持", "反對", "官方", "專家", "其他"}

def S(text, type, actors, claims, ev=(), date="", place="", differs=(), unverified="", policy="", status=None, key="", points=(), rt=(), new_matter=""):
    """rt: region_topics [[地區, 子分類], ...] (required unless the fact is keyed and its canon entry has them).
    new_matter: why this is a different matter from an existing fact write() found similar (otherwise link it with key)."""
    assert rt or key, ("region_topics missing", text[:30])
    bad = [x for x in rt if not is_fixed(*x)]
    assert not bad, ("子分類 must be on the fixed list in twmemokit/topics.py (principles §8.6)", bad)
    assert type in TYPES, type
    return dict(text=text, type=type, actors=list(actors), claims=list(claims), ev=list(ev), date=date, place=place,
                differs=[{"post": p, "fact": f} for p, f in differs], unverified=unverified, policy=policy, key=key, points=list(points), region_topics=[list(x) for x in rt],
                status=status or ("部分證實" if unverified else "已證實"), new_matter=new_matter)

def P(who, stance, says, ev=""):
    assert stance in STANCES, stance
    return dict(who=who, stance=stance, says=says, ev=ev)

def canon(key, **fields):
    """Add or replace the canonical wording of a shared fact in timeline/facts.json."""
    p = str(paths.FACTS)
    d = json.load(open(p)) if paths.FACTS.exists() else {}
    paths.FACTS.parent.mkdir(parents=True, exist_ok=True)
    d[key] = fields
    json.dump(d, open(p, "w"), ensure_ascii=False, indent=2)


def write(spec):
    now = datetime.datetime.now().isoformat(timespec="seconds")
    _canon = json.load(open(paths.FACTS)) if paths.FACTS.exists() else {}     # no shared facts yet
    for rid, (stmts, _) in spec.items():
        for s in stmts:
            assert s["text"] or s["key"] in _canon, (rid, "keyed statement without text needs a canon entry", s["key"])
    staged = {}
    for rid, (stmts, persp) in spec.items():
        r = json.load(open(FC + rid + ".json"))
        urls = [e["url"] for c in r["claims"] for e in c.get("evidence") or [] if e.get("url")]
        def find(sub):                  # called only within this loop iteration
            hit = [u for u in urls if sub in u]  # noqa: B023
            assert hit, (rid, sub)  # noqa: B023
            return hit[0]
        out = []
        for i, s in enumerate(stmts, 1):
            assert all(0 <= c < len(r["claims"]) for c in s["claims"]), (rid, s["claims"])
            d = {k: v for k, v in s.items() if k != "ev" and v not in ("", [], None)}
            d = {"id": f"s{i}", **d, "evidence": [find(x) for x in s["ev"]]}
            out.append(d)
        ps = []
        for p in persp:
            d = {k: v for k, v in p.items() if k != "ev"}
            if p["ev"]: d["source"] = find(p["ev"])
            ps.append(d)
        r["statements"], r["perspectives"] = out, ps
        r["revisions"] = (r.get("revisions") or []) + [{"date": now, "change": "新增事實陳述與各方說法（AI 草稿）"}]
        staged[rid] = r
    from twmemokit import fact_match
    from twmemokit.report_io import refuse_duplicates
    units = fact_match.load_units()
    for r in staged.values():                # one matter, one key (§8.5): link to a fact the ledger already has
        refuse_duplicates(r, units)
    with save_lock():
        for rid, r in staged.items():
            json.dump(r, open(FC + rid + ".json", "w"), ensure_ascii=False, indent=2)
    print("wrote", len(staged))
