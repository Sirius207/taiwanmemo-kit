"""Points of a fact (its timeline): plain strings, or structured objects that say when and who.

    "2026-09-09 校方說明停課安排"                                  # a plain point (older facts)
    {"date": "09-09", "role": "校方", "actors": ["某某國小"], "text": "說明停課安排"}

`date` is "YYYY-MM-DD", "MM-DD" or ""; `role` is the speaking side in a few characters (校方, 家長, 主管機關…);
`actors` are names as written in people.yaml (aliases resolve). Optional: `side` (SIDES: 支持方 cards sit left, 質疑方
cards right; a point of neither side, such as a court or a news report, has none; the older 官方／民間 read as 支持方／質疑方),
`marks` (phrases of the text to highlight, e.g. the figures two sides give differently) and `src` (URLs of the
fact's sources that state this point; the page shows them, with their 存檔 link, under the point).
A fact may mix both forms. The built page payload
carries structured points as {"date", "role", "tags": [{"label", "title"}], "text"}; every reader of points goes
through point_text / point_parts / point_strings here, so both forms (and the payload form) work everywhere.
"""
from __future__ import annotations

import datetime
import re

from twmemokit.people import party_at

# a leading date written into a plain point: 2026-09-23 / 2026/9/23 / 09-23 / 9/23 / 9 月 23 日, then a space or 「：」
_DATE_PREFIX = re.compile(r"^\s*(?:(\d{4})\s*[-/年]\s*)?(\d{1,2})\s*(?:[-/](\d{1,2})[\s：:，,]+|月\s*(\d{1,2})\s*日[\s：:，,]*)")
# any date token in a text (for telling a format-only conversion from a rewrite)
DATES = re.compile(r"\d{4}\s*[-/年]\s*\d{1,2}\s*(?:[-/]\s*\d{1,2}|月\s*\d{1,2}\s*日|月)?"   # 2026-09-09, 2026-09, 2026 年 9 月
                   r"|\d{1,2}\s*(?:[-/]\s*\d{1,2}|月\s*\d{1,2}\s*日)")


SIDES = ("支持方", "質疑方")
_OLD_SIDES = {"官方": "支持方", "民間": "質疑方"}     # the first names of the two sides


def is_structured(p) -> bool:
    return isinstance(p, dict)


def point_text(p) -> str:
    """The point's sentence (a plain point is all sentence)."""
    return (p.get("text") or "") if isinstance(p, dict) else str(p or "")


def point_parts(p) -> dict:
    """{"date", "role", "actors", "text"} for either form (and for the page payload's {"tags": [{"label"}]})."""
    if not isinstance(p, dict):
        return {"date": "", "role": "", "actors": [], "text": str(p or "")}
    actors = p.get("actors")
    if actors is None:
        actors = [t.get("label") or "" for t in p.get("tags") or [] if isinstance(t, dict)]
    return {"date": str(p.get("date") or ""), "role": p.get("role") or "", "actors": [str(a) for a in actors or []],
            "text": p.get("text") or "", "side": _OLD_SIDES.get(p.get("side"), p.get("side") or ""), "marks": [str(m) for m in p.get("marks") or [] if m],
            "src": [str(u) for u in p.get("src") or [] if u]}


def point_strings(p) -> list[str]:
    """Every reader-facing string of a point: text, role and actor names (for search, lint and privacy checks)."""
    x = point_parts(p)
    return [s for s in [x["text"], x["role"], *x["actors"]] if s]


def point_line(p) -> str:
    """One line for tools and model prompts: 「09-09 校方（某某國小）：說明停課安排」, or the plain point."""
    x = point_parts(p)
    if not isinstance(p, dict):
        return x["text"]
    who = x["role"] + (f"（{'、'.join(x['actors'])}）" if x["actors"] else "")
    head = " ".join(s for s in (x["date"], who) if s)
    return f"{head}：{x['text']}" if head else x["text"]


def points_text(points) -> str:
    """All of a fact's point strings joined by spaces (search, regex checks)."""
    return " ".join(s for p in points or [] for s in point_strings(p))


def split_date(text: str) -> tuple[str, str]:
    """(date, rest) when a plain point starts with a date (「09-23 校方說明」 -> ("09-23", "校方說明")); else ("", text).
    The date comes back as YYYY-MM-DD or MM-DD."""
    m = _DATE_PREFIX.match(text or "")
    day = m and (m[3] or m[4])
    if not m or not (1 <= int(m[2]) <= 12 and 1 <= int(day) <= 31):
        return "", text or ""
    md = f"{int(m[2]):02d}-{int(day):02d}"
    return (f"{m[1]}-{md}" if m[1] else md), text[m.end():].lstrip()


def full_date(point_date: str, fact_date: str) -> str:
    """The point's date with the fact's year when it has none (「09-09」 on a 2026 fact -> 2026-09-09)."""
    d = str(point_date or "")
    if re.fullmatch(r"\d{2}-\d{2}", d) and re.match(r"\d{4}", str(fact_date or "")):
        return f"{str(fact_date)[:4]}-{d}"
    return d or str(fact_date or "")


def actor_title(entry: dict | None, date: str) -> str:
    """What a tag's tooltip says: a person's role (and party) on that date from people.yaml, or 「機構」."""
    if not entry:
        return ""
    if entry.get("kind") == "機構":
        return "機構" + (f"（{entry['party']}）" if entry.get("party") else "")
    party, role = party_at(entry, date)
    return f"{role}（{party}）" if role and party else role or party or ""


def is_public_actor(entry: dict | None, figures: set[str] = frozenset(), name: str = "") -> bool:
    """May the public page name this actor? Organisations and public figures only (principles §9): a people.yaml
    entry not marked `exclude` that is a 機構, has a role in its affiliations, or a public-figure account. A name not
    in people.yaml is treated as a private person."""
    if not entry or entry.get("exclude"):
        return False
    if entry.get("kind") == "機構":
        return True
    return name in figures or any((a or {}).get("role") for a in entry.get("affiliations") or [])


def payload_point(p, people: dict, alias: dict, fact_date: str, figures: set[str] = frozenset()):
    """A point as the page payload carries it: plain points stay strings; structured ones become
    {"date", "role", "tags": [{"label", "title", "public"}], "text", "side", "marks", "src"}. `public` says whether the public page may show
    the tag (public_payload drops the flag and the private tags)."""
    if not isinstance(p, dict):
        return str(p or "")
    x = point_parts(p)
    when = full_date(x["date"], fact_date)
    tags = []
    for a in x["actors"]:
        name = alias.get(a, a)
        entry = people.get(name)
        tags.append({"label": name, "title": actor_title(entry, when), "public": is_public_actor(entry, figures, name)})
    return {"date": x["date"], "role": x["role"], "tags": tags, "text": x["text"],
            "side": x["side"] if x["side"] in SIDES else "", "marks": [m for m in x["marks"] if m in x["text"]],
            "src": x["src"]}


def private_names(points) -> list[str]:
    """Labels of the actor tags the public page must not show (payload points)."""
    return [t["label"] for p in points or [] if isinstance(p, dict) for t in p.get("tags") or []
            if isinstance(t, dict) and not t.get("public") and t.get("label")]


# a date written in a fact's text or points: 2026-09-09 / 2026/9/9 / 2026 年 9 月 9 日 / 09-09 / 9 月 9 日 / 2026-09 / 2026 年 9 月
_ANY_DATE = re.compile(r"(?<![\d.])(?:(\d{4})\s*[-/年]\s*)?(\d{1,2})\s*(?:[-/]|月)\s*(\d{1,2})(?:\s*日)?(?![\d.])"
                       r"|(?<![\d.])(\d{4})\s*[-/年]\s*(\d{1,2})(?:\s*月)?(?![\d.\-/])")
# someone saying something: a side's claim, answer or rebuttal (支持方、質疑方 and the like)
SAYS = re.compile(r"稱|表示|回應|批評|質疑|指出|反駁|澄清|否認|強調|主張|宣布")
TIMELINE_DATES, TIMELINE_SPAN_DAYS, TIMELINE_SAYS = 3, 7, 3
# dates that are not a step of the story: an as-of date (「截至查核日（DATE）」), a range's end (「至 DATE」), the second
# spelling of one date (「X 或 Y」「（某報寫 DATE）」), when a report came out (「據某報 DATE、某台 DATE 報導」「DATE 刊出」),
# and the dates a cited document shows (「公文顯示 DATE…」): evidence for the sentence, not events of the fact
_NOT_A_STEP = re.compile(rf"(?:截至[^，。；（(]{{0,8}}[（(]?\s*|[至到–~－]\s*|或\s*)(?:{_ANY_DATE.pattern})"
                         rf"|[（(][^）)]{{0,30}}寫\s*(?:{_ANY_DATE.pattern})\s*[）)]"
                         rf"|據[^，。；]{{0,40}}?報導(?:[、及與和][^，。；]{{0,40}}?報導)*|(?:{_ANY_DATE.pattern})\s*(?:報導|刊出|翻譯|整理)"
                         r"|(?:公文|資料|紀錄)顯示[^。；，]*")


def fact_dates(f: dict) -> list[datetime.date]:
    """The distinct dates a fact's text and points mention (a month-only date counts as its first day; an MM-DD date
    takes the year of the full date before it, else the fact's year). Dates in _NOT_A_STEP are left out."""
    year = str(f.get("date") or "")[:4]
    texts = [f.get("text") or ""] + [point_text(p) for p in f.get("points") or []]
    texts += [point_parts(p)["date"] for p in f.get("points") or [] if isinstance(p, dict)]
    out = set()
    for t in texts:
        t = _NOT_A_STEP.sub("", t)
        last = year                          # an MM-DD date takes the year of the full date before it in the same text
        for m in _ANY_DATE.finditer(t):
            last = m[1] or m[4] or last
            y, mo, d = (m[1] or last, m[2], m[3]) if m[2] else (m[4], m[5], "1")
            try:
                out.add(datetime.date(int(y), int(mo), int(d)))
            except (TypeError, ValueError):
                continue
    return sorted(out)


def timeline_hint(f: dict) -> str:
    """Why a fact's points would read better as a timeline (twmemokit/tools/points.py), or "" — a fact already written
    as one gets "". Either the story runs over time (TIMELINE_DATES dates or more, at least TIMELINE_SPAN_DAYS apart)
    or several sides speak (TIMELINE_SAYS statements or more, or a 說法不一 note) on at least two dates."""
    if any(isinstance(p, dict) for p in f.get("points") or []):
        return ""
    ds = fact_dates(f)
    span = (ds[-1] - ds[0]).days if len(ds) > 1 else 0
    if len(ds) >= TIMELINE_DATES and span >= TIMELINE_SPAN_DAYS:
        return f"內文與要點有 {len(ds)} 個日期、前後 {span} 天"
    says = len(SAYS.findall((f.get("text") or "") + " " + points_text(f.get("points"))))
    if len(ds) >= 2 and (says >= TIMELINE_SAYS or f.get("disputed")):
        return f"{says} 處各方說法（支持方、質疑方）、{len(ds)} 個日期"
    return ""


# a title before a name, or a point's role, that marks a public figure (官員、民代、參選人、公眾人物)
PUBLIC_TITLE = re.compile(r"立委|議員|市長|縣長|鄉長|鎮長|部長|主委|局長|署長|處長|院長|總統|發言人|參選人|主席|秘書長|總召|"
                          r"董事長|總裁|理事長|司令|將領|大使|檢察長|藝人|主播|主持人|專家|教授|作家|網紅|網路名人")


def hidden_public_hints(f: dict) -> list[tuple[str, str]]:
    """(name, why) for actor tags the public page hides (people.yaml has no role for them) on a payload fact whose
    point calls them by a public title — likely a public figure whose people.yaml entry is still an empty draft."""
    out = []
    for p in f.get("points") or []:
        if not isinstance(p, dict):
            continue
        for t in p.get("tags") or []:
            name = t.get("label") or ""
            if t.get("public") is not False or not name:
                continue
            text = p.get("text") or ""
            at = text.find(name)
            near = text[max(0, at - 15):at] if at >= 0 else ""
            if m := PUBLIC_TITLE.search(p.get("role") or "") or PUBLIC_TITLE.search(near):
                out.append((name, f"要點稱「{m.group(0)}」（{(p.get('role') or '').strip() or near.strip()}）"))
    return list(dict.fromkeys(out))
