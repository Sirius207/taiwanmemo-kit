"""User corrections (timeline/手動修正.md) applied on read, and the review list (待確認.md)."""
from __future__ import annotations
import copy
import re
from pathlib import Path

from twmemokit.timeline_model import CITIES, LANES, Event, load_city

CORRECTIONS_FILE = "手動修正.md"
REVIEW_FILE = "待確認.md"
_LINE = re.compile(r"^-\s+(move|merge|split|title|summary|date|lane|roundup|event|ok)\s+(.+?)\s*(?:#.*)?$")
WEB_SECTION = "網頁修正"
HEADER = """# 時間軸手動修正

每行一個指令,讀取時套用、永遠優先於 AI 的分群結果(重跑 timeline_build 不會覆蓋)。
指令:`- move <貼文id> -> <事件id>`、`- merge <事件id> <事件id> …`(合併到第一個)、`- split <貼文id>`、
`- title <事件id>: 新標題`、`- summary <事件id>: 新摘要`、`- date <事件id>: YYYY-MM-DD`、`- lane <事件id>: 欄位`、
`- roundup <貼文id>`(設為彙整)、`- event <貼文id>`(不是彙整,放回欄位)、`- ok <事件id>`(確認過,清除待確認)
"""


def parse_corrections(text: str) -> list[tuple[str, list[str]]]:
    out = []
    for line in text.splitlines():
        m = _LINE.match(line.strip())
        if not m:
            continue
        cmd, rest = m.group(1), m.group(2)
        if cmd == "move":
            args = [s.strip() for s in rest.split("->")]
        elif cmd in ("title", "summary", "date", "lane"):
            args = [s.strip() for s in rest.split(":", 1)]
        else:
            args = rest.split()
        out.append((cmd, args))
    return out


def _single(src: Event, pid: str, roundup: bool) -> Event:
    return Event(id=f"{src.id.rsplit('-', 1)[0]}-{pid}", lane=src.lane, date=src.date,
                 date_source=src.date_source, title=src.title, summary="", location="",
                 post_ids=[pid], is_roundup=roundup)


def apply_corrections(events: list[Event], cmds: list[tuple[str, list[str]]],
                      lanes=tuple(LANES)) -> tuple[list[Event], list[str]]:
    """lanes: the timeline's allowed lanes for `lane` commands (None accepts any lane)."""
    evs = [copy.deepcopy(e) for e in events]
    warnings: list[str] = []

    def find_event(eid):
        return next((e for e in evs if e.id == eid), None)

    def owner(pid):
        return next((e for e in evs if pid in e.post_ids), None)

    for cmd, args in cmds:
        if cmd == "move" and len(args) == 2:
            src, dst = owner(args[0]), find_event(args[1])
            if src is None or dst is None:
                warnings.append(f"move {args[0]} -> {args[1]}: unknown post or event"); continue
            if src is not dst:
                src.post_ids.remove(args[0]); dst.post_ids.append(args[0])
        elif cmd == "merge" and len(args) >= 2:
            head = find_event(args[0])
            for other_id in args[1:]:
                other = find_event(other_id)
                if head is None or other is None or other is head:
                    warnings.append(f"merge {args[0]} {other_id}: unknown event"); continue
                head.post_ids += [p for p in other.post_ids if p not in head.post_ids]
                head.date = min(head.date, other.date)
                evs.remove(other)
        elif cmd in ("split", "roundup") and args:
            pid = args[0]
            src = owner(pid)
            if src is None:
                warnings.append(f"{cmd} {pid}: unknown post"); continue
            new_id = f"{src.id.rsplit('-', 1)[0]}-{pid}"
            if src.id == new_id or (cmd == "roundup" and src.post_ids == [pid]):
                src.is_roundup = src.is_roundup or cmd == "roundup"; continue
            src.post_ids.remove(pid)
            evs.append(_single(src, pid, cmd == "roundup"))
        elif cmd == "event" and args:            # not a roundup: back into its lane
            src = owner(args[0])
            if src is None:
                warnings.append(f"event {args[0]}: unknown post"); continue
            src.is_roundup = False
        elif cmd in ("title", "summary", "date", "lane") and len(args) == 2:
            e = find_event(args[0])
            if e is None or (cmd == "lane" and lanes is not None and args[1] not in lanes):
                warnings.append(f"{cmd} {args[0]}: unknown event or lane"); continue
            setattr(e, cmd, args[1])
            if cmd == "date":
                e.date_source = "event"
        elif cmd == "ok" and args:
            e = find_event(args[0])
            if e is None:
                warnings.append(f"ok {args[0]}: unknown event"); continue
            e.uncertain, e.uncertain_reason = False, ""
    return [e for e in evs if e.post_ids], warnings


def set_roundup(timeline_dir: Path, post_id: str, roundup: bool | None, today: str) -> None:
    """Record (from the web pages) whether a post is a roundup: drops every earlier
    `roundup`/`event` line for the post, then appends `- roundup <id>` (True) or
    `- event <id>` (False) under today's 網頁修正 section; None only drops them."""
    path = timeline_dir / CORRECTIONS_FILE
    text = path.read_text(encoding="utf-8") if path.exists() else HEADER
    mine = re.compile(rf"^-\s+(?:roundup|event)\s+{re.escape(post_id)}\s*(?:#.*)?$")
    lines = [ln for ln in text.split("\n") if not mine.match(ln.strip())]
    text = "\n".join(lines).rstrip("\n") + "\n"
    if roundup is not None:
        header = f"## {today} {WEB_SECTION}"
        if header not in text:
            text += f"\n{header}\n\n"
        text += f"- {'roundup' if roundup else 'event'} {post_id}\n"
    timeline_dir.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def set_lane(timeline_dir: Path, event_id: str, lane: str, today: str) -> None:
    """Record (from the timeline page) an event's lane: drops earlier `lane`/`ok` lines for the event,
    then appends `- lane <id>: <lane>` and `- ok <id>` (the user decided, so it is no longer 待確認)
    under today's 網頁修正 section."""
    path = timeline_dir / CORRECTIONS_FILE
    text = path.read_text(encoding="utf-8") if path.exists() else HEADER
    mine = re.compile(rf"^-\s+(?:lane\s+{re.escape(event_id)}\s*:.*|ok\s+{re.escape(event_id)}\s*(?:#.*)?)$")
    text = "\n".join(ln for ln in text.split("\n") if not mine.match(ln.strip())).rstrip("\n") + "\n"
    header = f"## {today} {WEB_SECTION}"
    if header not in text:
        text += f"\n{header}\n\n"
    text += f"- lane {event_id}: {lane}\n- ok {event_id}\n"
    timeline_dir.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def load_corrections(timeline_dir: Path) -> list[tuple[str, list[str]]]:
    path = timeline_dir / CORRECTIONS_FILE
    return parse_corrections(path.read_text(encoding="utf-8")) if path.exists() else []


def write_review_list(timeline_dir: Path, events_dir: Path) -> Path:
    cmds = load_corrections(timeline_dir)
    lines = ["# 待確認的事件", "",
             "AI 不確定分群或欄位的事件。確認後在 手動修正.md 加修正,或 `- ok <事件id>` 清除標記。", ""]
    # cities in their usual order first, then the other timelines (中央 views) by name
    keys = sorted((p.stem for p in events_dir.glob("*.json")),
                  key=lambda k: (k not in CITIES, CITIES.index(k) if k in CITIES else 0, k))
    for key in keys:
        tl = load_city(events_dir, key)
        if tl is None:
            continue
        evs, _ = apply_corrections(tl.events, cmds, lanes=None)
        for e in evs:
            if e.uncertain:
                lines.append(f"- {e.id} [{e.lane}] {e.date} {e.title} — {e.uncertain_reason}"
                             f"(貼文: {', '.join(e.post_ids)})")
    path = timeline_dir / REVIEW_FILE
    timeline_dir.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
