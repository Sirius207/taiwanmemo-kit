from __future__ import annotations
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Category:
    """Result of normalizing an Apple Note title into a category."""
    main: str            # e.g. "政治", "休閒"
    sub: str | None      # e.g. "旅遊" or None
    filename_stem: str   # e.g. "政治" or "休閒-旅遊" (no extension, colon-safe)
    display: str         # human label, e.g. "政治" or "休閒:旅遊"


@dataclass
class DiscoveredLink:
    url_original: str
    url_normalized: str
    category: Category
    note_title: str


@dataclass
class ReplyItem:
    text: str
    image_paths: list[str] = field(default_factory=list)  # vault-relative


@dataclass
class ThreadsPost:
    url_original: str
    url_normalized: str
    post_id: str
    username: str
    display_name: str
    posted_at: str        # "YYYY-MM-DD" (best effort)
    text: str
    image_paths: list[str] = field(default_factory=list)   # vault-relative wikilink targets
    has_video: bool = False
    author_replies: list[ReplyItem] = field(default_factory=list)
    screenshot_path: str | None = None   # vault-relative wikilink target, if captured


@dataclass
class AiSummary:
    title: str            # one-line AI title
    summary: str          # 2–4 line summary
    tags: list[str]       # ["#政治/選舉", ...]
    why_revisit: str
    matches_category: bool = True   # False only if content clearly does not fit assigned category


@dataclass
class PostEntry:
    """One post as the timelines see it: id, short title, author, date, link, summary."""
    post_id: str
    title: str
    author: str
    posted_at: str
    url: str
    summary: str = ""
    tags: list[str] = field(default_factory=list)

