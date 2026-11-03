"""Post URLs: one normal form per post, its id, and Threads share links (found, not resolved: resolving them
needs the network, which only the private Threads adapter does)."""
from __future__ import annotations
import re
from urllib.parse import urlsplit, urlunsplit

_SHARE = re.compile(r"https?://(?:www\.)?threads\.(?:net|com)/share/([A-Za-z0-9_-]{6,})")


def normalize_url(url: str) -> str:
    """Unify threads.net/threads.com -> canonical host, drop query + fragment."""
    parts = urlsplit(url.strip())
    host = "www.threads.com"
    path = parts.path.rstrip("/")
    return urlunsplit(("https", host, path, "", ""))


def post_id_from_url(url: str) -> str:
    path = urlsplit(url).path.rstrip("/")
    return path.rsplit("/", 1)[-1]


def find_share_links(text: str) -> list[str]:
    """Return normalized share URLs (``https://www.threads.com/share/<code>``), first-seen order."""
    out: list[str] = []
    seen: set[str] = set()
    for m in _SHARE.finditer(text):
        u = f"https://www.threads.com/share/{m.group(1)}"
        if u not in seen:
            seen.add(u)
            out.append(u)
    return out
