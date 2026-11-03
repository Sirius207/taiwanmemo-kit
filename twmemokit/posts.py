"""Where post text comes from: the collected posts in the standard format (posts.jsonl
), or whatever a site's extension provides (hook `post_store`; 台灣備忘錄 reads its index.db).

Every store answers get(post_id) -> Post | None, all_records() -> list[Post] and category_counts() -> {category: n}.
"""
from __future__ import annotations
import json
from dataclasses import dataclass
from pathlib import Path

from twmemokit import ext, paths
from twmemokit.urls import post_id_from_url


@dataclass
class Post:
    post_id: str
    url: str
    username: str
    posted_at: str
    category: str
    caption: str
    ocr_text: str


def from_line(d: dict) -> Post:
    """One posts.jsonl line (url, author, text, created_at, …) as a Post."""
    url = str(d.get("url") or "")
    return Post(post_id=str(d.get("post_id") or post_id_from_url(url)), url=url, username=str(d.get("author") or ""),
                posted_at=str(d.get("created_at") or ""), category=str(d.get("category") or ""),
                caption=str(d.get("text") or ""), ocr_text=str(d.get("image_text") or ""))


class JsonlStore:
    """posts.jsonl, read once; later lines replace earlier ones with the same post id."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self._posts: dict[str, Post] | None = None

    def _load(self) -> dict[str, Post]:
        if self._posts is None:
            self._posts = {}
            if self.path.exists():
                for line in self.path.read_text(encoding="utf-8").splitlines():
                    if line.strip():
                        p = from_line(json.loads(line))
                        self._posts[p.post_id] = p
        return self._posts

    def get(self, post_id: str) -> Post | None:
        return self._load().get(post_id)

    def all_records(self) -> list[Post]:
        return list(self._load().values())

    def category_counts(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for p in self._load().values():
            out[p.category] = out.get(p.category, 0) + 1
        return out


def open_store(cfg=None):
    """The site's post store (extension hook `post_store`), else posts.jsonl."""
    provider = ext.first("post_store")
    return provider(cfg) if provider else JsonlStore(paths.POSTS)
