"""Turn a canonical fact's plain points into structured timeline points (date, speaking side, actors, text), logged
with the before and after in timeline/rewrites/points.jsonl.

    uv run python -m twmemokit.tools.points show <fact key>     # the points with their numbers, and a suggested date split
    uv run python -m twmemokit.tools.points apply FILE.json     # [{"key", "i", "date", "actors", "role", "text", "why"}, …]

A structured point is {"date": "2026-09-09" | "09-09" | "", "role": "校方", "actors": ["<people.yaml name>", …],
"text": "…", "side": "官方" | "民間" (optional: left or right card), "marks": ["…"] (optional: phrases of the text to
highlight, such as the figures the sides give differently), "src": ["<url>", …] (optional: the fact's sources that
state the point, shown under it with their 存檔 link)}. An entry's "add_evidence": [url, …] adds those URLs to the
fact's own sources first (a source the rewritten point rests on that the fact did not list yet) (twmemokit/fact_points.py); the facts page shows a fact with any of them as a timeline. One plain point
can become several: {"key", "i", "split": [{"date", "actors", "role", "text"}, …], "why"}. Points are numbered from 0
as `show` prints them; in one file, give a fact's edits from the highest `i` down, since a split shifts the points after it.

Refused: an empty `role` on a point with actors (a background point with no actors may have none); an actor that is not a name or alias in people.yaml (leave `actors` empty for a point that
names only the side, 「家長」「校方」); a number in the old point missing from the new text and date (for a split, from
all the pieces together); an `i` that is not a point of the fact.

Converting is wording, not a correction: when the text is unchanged apart from the date moved out of it (and the
punctuation between split pieces), the revision is 「寫法：要點加上日期與發言方（…，只改格式，文字未改）」 and no human
check is withdrawn. If the text itself changes, the revision is 「更正事實：…」 (listed on the public 更正紀錄) unless
the entry has "wording": true (「寫法：…（只改用字）」), as with report_edit's fact_point.
"""
from __future__ import annotations

import datetime
import json
import re
import sys
from pathlib import Path

from twmemokit import paths
from twmemokit.fact_points import DATES, SIDES, point_line, point_parts, point_text, split_date
from twmemokit.locks import save_lock
from twmemokit.people import load_people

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
    if lost := sorted(_nums(old_text + " " + point_parts(old)["date"]) - _nums(new_all)):
        raise ValueError(f"numbers missing from the new text: {lost}")
    why = e.get("why") or ""
    if _bare(old_text) == _bare("".join(p["text"] for p in pieces)):
        note = f"寫法：要點加上日期與發言方（{why}，只改格式，文字未改）"
    elif e.get("wording"):
        note = f"寫法：要點加上日期與發言方並改寫（{why}，只改用字）"
    else:
        note = f"更正事實：要點改寫（{why}）"
    f["points"] = pts[:i] + pieces + pts[i + 1:]
    for u in e.get("add_evidence") or []:                # the source the rewritten point rests on, not yet on the fact
        if u not in f.setdefault("evidence", []):
            f["evidence"].append(u)
    f["revisions"] = (f.get("revisions") or []) + [{"date": now[:10], "note": note}]
    return old, pieces, note


def apply(path: str | Path, canon_path: Path = CANON, people_path: Path = PEOPLE, log_path: Path = LOG,
          lock_path: Path | None = None) -> tuple[int, int]:
    """Apply the entries in FILE.json; returns (done, refused)."""
    edits = json.loads(Path(path).read_text(encoding="utf-8"))
    alias = load_people(people_path)[1]
    now = datetime.datetime.now().isoformat(timespec="seconds")
    done = refused = 0
    Path(log_path).parent.mkdir(parents=True, exist_ok=True)
    with save_lock(*([lock_path] if lock_path else [])), Path(log_path).open("a", encoding="utf-8") as log:
        canon = json.loads(Path(canon_path).read_text(encoding="utf-8")) if Path(canon_path).exists() else {}
        for e in edits:
            try:
                old, new, note = convert(canon, e, alias, now)
            except (ValueError, KeyError, TypeError) as err:
                refused += 1
                print("REFUSED", e.get("key"), e.get("i"), err)
                continue
            done += 1
            log.write(json.dumps({"date": now, "key": e["key"], "i": e["i"], "why": e.get("why") or "",
                                  "before": old, "after": new, "note": note}, ensure_ascii=False) + "\n")
            print("ok", e["key"], e["i"], note[:60])
        if done:
            Path(canon_path).write_text(json.dumps(canon, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{done} converted, {refused} refused")
    return done, refused


def show(key: str, canon_path: Path = CANON) -> str:
    canon = json.loads(Path(canon_path).read_text(encoding="utf-8")) if Path(canon_path).exists() else {}
    f = canon.get(key)
    if f is None:
        return f"no canonical fact {key!r}"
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
