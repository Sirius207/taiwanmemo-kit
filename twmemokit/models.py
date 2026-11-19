"""Shared records."""
from __future__ import annotations
from dataclasses import dataclass, field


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

