"""Timeline events and their per-city JSON files (timeline/events/<city>.json)."""
from __future__ import annotations
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

CITIES = ["台北", "桃園", "台中", "台南", "花蓮"]
LANES = ["交通", "兒虐", "食安", "治安", "環衛", "行道樹", "防災", "文化", "經濟", "建設",
         "數位", "弊案", "選舉", "言論/其他"]
FALLBACK_LANE = "言論/其他"


@dataclass
class Event:
    id: str
    lane: str
    date: str                     # YYYY-MM-DD
    date_source: str              # "event" (date the event happened) | "post" (earliest post)
    title: str
    summary: str
    location: str
    post_ids: list[str]
    is_roundup: bool = False      # compiles many events / overall data -> right sidebar
    uncertain: bool = False       # LLM unsure about grouping or lane -> review list
    uncertain_reason: str = ""


@dataclass
class CityTimeline:
    city: str
    built_at: str
    post_ids: list[str]           # every post considered (drives incremental updates)
    events: list[Event] = field(default_factory=list)
    last_id: int = 0              # highest NNNN ever assigned, so removed ids are never reused


def save_city(events_dir: Path, tl: CityTimeline) -> Path:
    events_dir.mkdir(parents=True, exist_ok=True)
    path = events_dir / f"{tl.city}.json"
    path.write_text(json.dumps(asdict(tl), ensure_ascii=False, indent=1), encoding="utf-8")
    return path


def load_city(events_dir: Path, city: str) -> CityTimeline | None:
    path = events_dir / f"{city}.json"
    if not path.exists():
        return None
    d = json.loads(path.read_text(encoding="utf-8"))
    return CityTimeline(city=d["city"], built_at=d["built_at"], post_ids=d["post_ids"],
                        events=[Event(**e) for e in d["events"]], last_id=d.get("last_id", 0))
