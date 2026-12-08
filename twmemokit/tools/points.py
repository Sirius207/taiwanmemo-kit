"""Turn a canonical fact's plain points into structured timeline points (date, speaking side, actors, text), logged
with the before and after in timeline/rewrites/points.jsonl.

    uv run python -m twmemokit.tools.points show <fact key>     # the points with their numbers, and a suggested date split
    uv run python -m twmemokit.tools.points apply FILE.json     # [{"key", "i", "date", "actors", "role", "text", "why"}, …]

<fact key> is a canonical fact (timeline/facts.json) or a statement in a report, "<report id>#<statement id>" as the
facts page writes it; a statement's edit goes into the report's revisions and counts toward its edit cap
(twmemokit/tools/edit_cap.py).

A structured point is {"date": "2026-09-09" | "09-09" | "", "role": "校方", "actors": ["<people.yaml name>", …],
"text": "…", "side": "支持方" | "質疑方" (optional: left or right card; none for a point of neither side), "marks": ["…"] (optional: phrases of the text to
highlight, such as the figures the sides give differently), "src": ["<url>", …] (optional: the fact's sources that
state the point, shown under it with their 存檔 link)}. An entry's "add_evidence": [url, …] adds those URLs to the
fact's own sources first (a source the rewritten point rests on that the fact did not list yet) (twmemokit/fact_points.py); the facts page shows a fact with any of them as a timeline. One plain point
can become several: {"key", "i", "split": [{"date", "actors", "role", "text"}, …], "why"}. Points are numbered from 0
as `show` prints them; in one file, give a fact's edits from the highest `i` down, since a split shifts the points after it.

New points (a fact written with none, or a later development): {"key", "add": [{piece}, …], "add_evidence": [url]?,
"why"} appends them (refused when one nearly repeats an existing point — fact_match.near_duplicate_point — unless
"allow_similar": true); the revision is 「補充：新增要點（…）」 — not on the public 更正紀錄, but it withdraws a report's
human confirmation.

Which side each point is on, without touching its text: {"key", "set_sides": {"<i>": "支持方" | "質疑方" | ""}, "why"}
("" = neither side, such as a court or a news report); wording only, 「寫法：時間軸標明支持方與質疑方（…，只改格式）」.

The fact's 說法不一 line (required before any point has `marks`): {"key", "disputed": "what differs, who says what",
"why"}; wording only, 「寫法：標示說法不一（…，只改格式）」.

A wrong date is corrected with "date_fix": true on the entry (the old date's numbers may then go; the text's must stay),
which is a correction (「更正事實」) like any changed point.

A source a point or "add_evidence" names needs a known headline (a report claim citing it, or timeline/source_meta.json);
otherwise the entry is refused unless it gives one: "titles": {"<url>": "<headline>"} (saved to source_meta.json).

Refused: an empty `role` on a point with actors (a background point with no actors may have none); an actor that is not a name or alias in people.yaml (leave `actors` empty for a point that
names only the side, 「家長」「校方」); a number in the old point missing from the new text and date (for a split, from
all the pieces together); an `i` that is not a point of the fact.

Converting is wording, not a correction: when the text is unchanged apart from the date moved out of it (and the
punctuation between split pieces), the revision is 「寫法：要點加上日期與發言方（…，只改格式，文字未改）」 and no human
check is withdrawn. If the text itself changes, the revision is 「更正事實：…」 (listed on the public 更正紀錄) unless
the entry has "wording": true (「寫法：…（只改用字）」), as with report_edit's fact_point.
"""
from __future__ import annotations

import copy
import datetime
import json
import re
import sys
from pathlib import Path

from twmemokit import paths
from twmemokit.fact_points import DATES, SIDES, is_public_actor, point_line, point_parts, point_text, split_date
from twmemokit.locks import save_lock
from twmemokit.people import load_people
from twmemokit.tools.edit_cap import CapReached, check
from twmemokit.report_io import gate, gate_fact

CANON = paths.FACTS
PEOPLE = paths.PEOPLE
LOG = paths.REWRITES / "points.jsonl"
NUM = re.compile(r"\d+(?:[.,]\d+)*")
PUNCT = re.compile(r"[\s，,；;。、：:！!？?「」『』（）()—–-]+")


def _nums(t: str) -> set[str]:
    """Numbers in a text, leading zeros dropped (「09-03」 and 「9 月 3 日」 give the same numbers)."""
    return {n.lstrip("0") or "0" for n in NUM.findall((t or "").replace("，", ","))}


def _bare(t: str) -> str:
    """Text without dates, spaces and punctuation: what must stay the same for a format-only conversion."""
    return PUNCT.sub("", DATES.sub("", t or ""))


def _piece(x: dict, alias: dict) -> dict:
    role = (x.get("role") or "").strip()
    if not role and x.get("actors"):
        raise ValueError("role is empty (the speaking side: 校方, 家長, 主管機關…); only a background point with no actors may leave it empty")
    unknown = [a for a in x.get("actors") or [] if a not in alias]
    if unknown:
        raise ValueError(f"not in people.yaml (names or aliases): {unknown}; add them to the roster first, or leave actors empty")
    text = (x.get("text") or "").strip()
    if not text:
        raise ValueError("text is empty")
    side = x.get("side") or ""
    if side and side not in SIDES:
        raise ValueError(f"side must be one of {SIDES} or empty, not {side!r}")
    marks = [m for m in x.get("marks") or [] if m]
    if missing := [m for m in marks if m not in text]:
        raise ValueError(f"marks not in the text: {missing}")
    src = [u for u in x.get("src") or [] if u]
    if bad := [u for u in src if not str(u).startswith(("http://", "https://"))]:
        raise ValueError(f"src must be URLs of the fact's sources: {bad}")
    out = {"date": str(x.get("date") or ""), "role": role, "actors": list(x.get("actors") or []), "text": text}
    return out | ({"side": side} if side else {}) | ({"marks": marks} if marks else {}) | ({"src": src} if src else {})


def convert(canon: dict, e: dict, alias: dict, now: str) -> tuple[object, list[dict], str]:
    """Apply one entry to canon; returns (old point, new points, revision note). Raises ValueError when refused."""
    f = canon.get(e["key"])
    if f is None:
        raise ValueError(f"no canonical fact {e['key']!r}")
    old, pieces, note = edit_points(f, e, alias)
    f["revisions"] = (f.get("revisions") or []) + [{"date": now[:10], "note": note}]
    return old, pieces, note


def edit_points(f: dict, e: dict, alias: dict) -> tuple[object, list[dict], str]:
    """Apply one entry to a fact or report statement (anything with "points" and "evidence"); returns (old point,
    new points, revision note) and leaves the revision to the caller. Raises ValueError when refused."""
    pts = f.get("points") or []
    i = e["i"]
    if not isinstance(i, int) or not 0 <= i < len(pts):
        raise ValueError(f"point {i} not found (the fact has {len(pts)})")
    old = pts[i]
    pieces = [_piece(x, alias) for x in (e["split"] if "split" in e else [e])]
    if not pieces:
        raise ValueError("split is empty")
    old_text = point_text(old)
    new_all = " ".join(f"{p['date']} {p['text']}" for p in pieces)
    # "date_fix": true — a wrong date is being corrected, so the old date's numbers may go (the text's must stay)
    kept = old_text if e.get("date_fix") else old_text + " " + point_parts(old)["date"]
    if lost := sorted(_nums(kept) - _nums(new_all)):
        raise ValueError(f"numbers missing from the new text: {lost}")
    why = e.get("why") or ""
    if _bare(old_text) == _bare("".join(p["text"] for p in pieces)) and not e.get("date_fix"):
        note = f"寫法：要點加上日期與發言方（{why}，只改格式，文字未改）"
    elif e.get("wording"):
        note = f"寫法：要點加上日期與發言方並改寫（{why}，只改用字）"
    else:
        note = f"更正事實：要點改寫（{why}）"
    f["points"] = pts[:i] + pieces + pts[i + 1:]
    added = [u for u in e.get("add_evidence") or [] if u not in (f.get("evidence") or [])]
    for u in added:                                      # the source the rewritten point rests on, not yet on the fact
        f.setdefault("evidence", []).append(u)
    if added and note.startswith("寫法"):                # text unchanged, a source added: that is a 補來源 (public)
        note = f"補來源：要點（{why}）"
    return old, pieces, note


def set_sides(f: dict, e: dict) -> tuple[object, list, str]:
    """{"key", "set_sides": {"<i>": side or ""}, "why"}: say which side (SIDES) points are on. Wording only: the text
    does not change. Returns (old sides, new sides, revision note)."""
    pts = [dict(p) if isinstance(p, dict) else p for p in f.get("points") or []]
    for k, side in (e.get("set_sides") or {}).items():
        i = int(k)
        if not 0 <= i < len(pts) or not isinstance(pts[i], dict):
            raise ValueError(f"point {i} is not a structured point of the fact")
        if side and side not in SIDES:
            raise ValueError(f"side must be one of {SIDES} or empty, not {side!r}")
        if side:
            pts[i]["side"] = side
        else:
            pts[i].pop("side", None)
    before = [p.get("side", "") if isinstance(p, dict) else "" for p in f.get("points") or []]
    after = [p.get("side", "") if isinstance(p, dict) else "" for p in pts]
    if before == after:
        raise ValueError("no point changes side")
    f["points"] = pts
    why = e.get("why") or ""
    return before, after, f"寫法：時間軸標明支持方與質疑方（{why + '，' if why else ''}只改格式）"


def set_disputed(f: dict, e: dict) -> tuple[object, str, str]:
    """{"key", "disputed": "…", "why"}: the fact's 說法不一 line (principles §8.7: what differs and who says what), which
    the page shows as a grey tag and which highlighted phrases (`marks`) require. Wording only: no point changes."""
    new = " ".join(str(e.get("disputed") or "").split())
    if not new:
        raise ValueError("disputed is empty (say what differs and who says what)")
    before = f.get("disputed") or ""
    if new == before:
        raise ValueError("disputed unchanged")
    f["disputed"] = new
    why = e.get("why") or ""
    return before, new, f"寫法：標示說法不一（{why + '，' if why else ''}只改格式）"


def add_points(f: dict, e: dict, alias: dict) -> tuple[object, list[dict], str]:
    """{"key", "add": [{piece}, …], "add_evidence": [url]?, "why"}: new points at the end of the fact's points (the page
    orders them by date) — a fact written with no points yet, or a later development. A 「補充」, not a correction:
    the public 更正紀錄 does not list it, but a report's human confirmation is withdrawn (new content).
    Returns ([], new points, revision note)."""
    pieces = [_piece(x, alias) for x in e.get("add") or []]
    if not pieces:
        raise ValueError("add is empty")
    have = {point_text(p) for p in f.get("points") or []}
    if dup := [p["text"] for p in pieces if p["text"] in have]:
        raise ValueError(f"already a point of the fact: {dup}")
    if not e.get("allow_similar"):           # the same development written again in other words
        from twmemokit.fact_match import near_duplicate_point
        if near := [(p["text"][:40], o[:40]) for p in pieces if (o := near_duplicate_point(p, f.get("points") or []))]:
            raise ValueError(f"nearly the same as a point the fact has (merge the details into that point, or add "
                             f'"allow_similar": true if it is a different development): {near}')
    f["points"] = list(f.get("points") or []) + pieces
    for u in e.get("add_evidence") or []:
        if u not in (f.get("evidence") or []):
            f.setdefault("evidence", []).append(u)
    return [], pieces, f"補充：新增要點（{e.get('why') or ''}）"


def _statement(r: dict, sid: str) -> dict:
    s = next((x for x in r.get("statements") or [] if str(x.get("id")) == sid), None)
    if s is None:
        raise ValueError(f"no statement {sid!r} in report {r.get('report_id')!r}")
    return s


def apply(path: str | Path, canon_path: Path = CANON, people_path: Path = PEOPLE, log_path: Path = LOG,
          lock_path: Path | None = None, fc_dir: Path | None = None) -> tuple[int, int]:
    """Apply the entries in FILE.json; returns (done, refused)."""
    edits = json.loads(Path(path).read_text(encoding="utf-8"))
    fc_dir = Path(fc_dir or paths.FACTCHECKS)
    people, alias = load_people(people_path)[:2]
    now = datetime.datetime.now().isoformat(timespec="seconds")
    done = refused = 0
    Path(log_path).parent.mkdir(parents=True, exist_ok=True)
    with save_lock(*([lock_path] if lock_path else [])), Path(log_path).open("a", encoding="utf-8") as log:
        canon = json.loads(Path(canon_path).read_text(encoding="utf-8")) if Path(canon_path).exists() else {}
        canon_orig = copy.deepcopy(canon)
        from twmemokit import source_titles
        titles = source_titles.known(fc_dir)             # a new source needs a headline (or "titles": {url: headline})
        reports: dict[str, dict] = {}                     # statements (key "<report id>#<statement id>") by report
        origs: dict[str, dict] = {}                       # those reports as on disk
        canon_done = False
        for e in edits:
            rid0 = str(e.get("key")).partition("#")[0]
            snap = (copy.deepcopy(canon.get(e.get("key"))) if e.get("key") in canon
                    else copy.deepcopy(reports.get(rid0)))
            try:
                urls = list(e.get("add_evidence") or []) + [u for x in (e.get("add") or e.get("split") or [e])
                                                            if isinstance(x, dict) for u in x.get("src") or []]
                if miss := source_titles.missing(urls, e.get("titles"), titles=titles):
                    raise ValueError(f"no headline known for {miss}: give them in \"titles\": {{url: headline}}")
                if e.get("key") in canon or "#" not in str(e.get("key")):
                    if "set_sides" in e or "add" in e or "disputed" in e:
                        if e["key"] not in canon:
                            raise ValueError(f"no canonical fact {e['key']!r}")
                        f = canon[e["key"]]
                        old, new, note = (set_sides(f, e) if "set_sides" in e else set_disputed(f, e) if "disputed" in e
                                          else add_points(f, e, alias))
                        f["revisions"] = (f.get("revisions") or []) + [{"date": now[:10], "note": note}]
                    else:
                        old, new, note = convert(canon, e, alias, now)
                    canon_done = True
                else:
                    rid, _, sid = e["key"].partition("#")
                    if rid not in reports:
                        rp = fc_dir / f"{rid}.json"
                        if not rp.exists():
                            raise ValueError(f"no report {rid!r}")
                        r = json.loads(rp.read_text(encoding="utf-8"))
                        check(rid, r, now)                # the report edit cap (one run = one edit)
                        reports[rid], origs[rid] = r, copy.deepcopy(r)
                    r = reports[rid]
                    s = _statement(r, sid)
                    old, new, note = (set_sides(s, e) if "set_sides" in e else set_disputed(s, e) if "disputed" in e
                                      else add_points(s, e, alias) if "add" in e else edit_points(s, e, alias))
                    r["revisions"] = (r.get("revisions") or []) + [{"date": now, "change": f"{sid}：{note}"}]
                    if note.startswith(("更正事實", "補充")) and r.get("checked_by") == "human-confirmed":     # §8.9
                        r["checked_by"] = "ai-draft"
                        r["revisions"].append({"date": now, "change": "撤回人工確認：確認後又修改內容"})
                    gate(rid, origs[rid], r)              # report_io: no new blocking lint problem
                if e.get("key") in canon:
                    gate_fact(e["key"], canon_orig.get(e["key"]), canon[e["key"]])
            except (ValueError, KeyError, TypeError, CapReached) as err:
                if e.get("key") in canon and snap is not None:      # undo this entry only
                    canon[e["key"]] = snap
                elif rid0 in reports:
                    if snap is None:
                        del reports[rid0], origs[rid0]
                    else:
                        reports[rid0].clear()
                        reports[rid0].update(snap)
                refused += 1
                print("REFUSED", e.get("key"), e.get("i"), err)
                continue
            done += 1
            if e.get("titles"):                            # headlines given for new sources: the page shows them
                source_titles.remember(e["titles"], fc_dir)
                titles.update({u: t for u, t in e["titles"].items() if t})
            log.write(json.dumps({"date": now, "key": e["key"], "i": e.get("i"), "why": e.get("why") or "",
                                  "before": old, "after": new, "note": note}, ensure_ascii=False) + "\n")
            print("ok", e["key"], e.get("i", ""), note[:60])
            for x in new if isinstance(new, list) else []:     # a tag the public page will hide: no role in people.yaml
                for a in (x.get("actors") or []) if isinstance(x, dict) else []:
                    if not is_public_actor(people.get(alias.get(a, a)), name=alias.get(a, a)):
                        print("  NOTE not public:", a, "— no role in people.yaml; the public page hides this tag")
        if canon_done:
            Path(canon_path).write_text(json.dumps(canon, ensure_ascii=False, indent=2), encoding="utf-8")
        for rid, r in reports.items():
            if any(v.get("date") == now for v in r.get("revisions") or []):
                (fc_dir / f"{rid}.json").write_text(json.dumps(r, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{done} converted, {refused} refused")
    return done, refused


def show(key: str, canon_path: Path = CANON, fc_dir: Path | None = None) -> str:
    canon = json.loads(Path(canon_path).read_text(encoding="utf-8")) if Path(canon_path).exists() else {}
    f = canon.get(key)
    if f is None and "#" in key:                          # a statement in a report
        rid, _, sid = key.partition("#")
        rp = Path(fc_dir or paths.FACTCHECKS) / f"{rid}.json"
        try:
            f = _statement(json.loads(rp.read_text(encoding="utf-8")), sid) if rp.exists() else None
        except ValueError:
            f = None
    if f is None:
        return f"no canonical fact or report statement {key!r}"
    out = [f"{key}  {f.get('date', '')}  {f.get('text', '')}"]
    for i, p in enumerate(f.get("points") or []):
        if isinstance(p, dict):
            out.append(f"[{i}] (structured) {point_line(p)}")
            continue
        out.append(f"[{i}] {p}")
        date, rest = split_date(p)
        if date:
            out.append(f"     suggested: {json.dumps({'key': key, 'i': i, 'date': date, 'role': '', 'actors': [], 'text': rest}, ensure_ascii=False)}")
    return "\n".join(out)


def main(argv: list[str]) -> int:
    if argv[:1] == ["show"] and len(argv) == 2:
        print(show(argv[1]))
        return 0
    if argv[:1] == ["apply"] and len(argv) == 2:
        return 1 if apply(argv[1])[1] else 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
