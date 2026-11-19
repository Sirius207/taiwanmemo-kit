"""Post URLs: one normal form per post, its id, and Threads share links (found, not resolved: resolving them
needs the network, which only the private Threads adapter does)."""
from __future__ import annotations
import hashlib
import re
from urllib.parse import parse_qsl, unquote, urlencode, urlsplit, urlunsplit

_SHARE = re.compile(r"https?://(?:www\.)?threads\.(?:net|com)/share/([A-Za-z0-9_-]{6,})")


def normalize_url(url: str) -> str:
    """Unify threads.net/threads.com -> canonical host, drop query + fragment."""
    parts = urlsplit(url.strip())
    host = "www.threads.com"
    path = parts.path.rstrip("/")
    return urlunsplit(("https", host, path, "", ""))


# social platforms: the post's own id sits at a known place in the path
_SOCIAL_ID = [
    (re.compile(r"(?:^|\.)threads\.(?:com|net)$"), re.compile(r"/post/([^/]+)|/share/([^/]+)")),   # share links: the share code
    (re.compile(r"(?:^|\.)instagram\.com$"), re.compile(r"/(?:p|reel|reels|tv)/([^/]+)")),
    (re.compile(r"(?:^|\.)(?:x|twitter)\.com$"), re.compile(r"/status(?:es)?/(\d+)")),
    (re.compile(r"(?:^|\.)facebook\.com$"), re.compile(r"/(?:posts|videos|reel)/([^/]+)|/share/(?:[prv]/)?([^/]+)")),
]
# query keys that only track where a link was shared from; everything else in a query names the page
_TRACKING = {"fbclid", "gclid", "igsh", "igshid", "xmt", "mibextid", "ref", "ref_src", "ref_url", "si", "share",
             "__cft__", "__tn__", "rdid", "sfnsn", "from", "feature", "spm"}
_HOST_PREFIX = re.compile(r"^(?:www|m|mobile|mbasic|web)\.")


def _host(parts) -> str:
    return _HOST_PREFIX.sub("", parts.netloc.lower().split(":")[0])


def post_id_from_url(url: str) -> str:
    """The post's id. Threads, Instagram, X and Facebook posts keep the platform's own id (…/post/<id>, /share/<code>, /p/<id>,
    /status/<id>, /posts/<id>); any other page (news, a government page, facebook.com/permalink.php?…) gets "u" + a
    short hash of its host, path and query minus tracking keys, so two different pages never share an id and a long
    or non-ASCII path still gives a short one."""
    parts = urlsplit(url.strip())
    host = _host(parts)
    path = unquote(parts.path).rstrip("/")
    for host_rx, id_rx in _SOCIAL_ID:
        if host_rx.search(host) and (m := id_rx.search(path)):
            return next(g for g in m.groups() if g)
    query = sorted((k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
                   if k.lower() not in _TRACKING and not k.lower().startswith("utm_"))
    key = host + path + "?" + urlencode(query)
    return "u" + hashlib.sha1(key.encode("utf-8")).hexdigest()[:11]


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
