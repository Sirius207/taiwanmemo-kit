from __future__ import annotations
import re
import subprocess
from typing import Callable
from urllib.parse import urlsplit, urlunsplit
from bs4 import BeautifulSoup
from twmemokit.models import Category, DiscoveredLink
from twmemokit.urls import find_share_links, normalize_url, post_id_from_url  # noqa: F401

# Record separator between notes; tab separator between name and body.
_REC_SEP = "\x1e"

# One AppleScript run per folder: batch-fetch {name, body} for all notes (perf per spec §4.1).
_APPLESCRIPT = r'''
on run argv
  set folderName to item 1 of argv
  set sep to (ASCII character 30)
  set out to ""
  tell application "Notes"
    if not (exists folder folderName) then return ""
    repeat with n in notes of folder folderName
      set out to out & (name of n) & tab & (body of n) & sep
    end repeat
  end tell
  return out
end run
'''

# Leading emoji / pictographic symbols to strip when they appear as a title prefix.
# Covers arrows, misc symbols & dingbats (incl. ⭐ U+2B50), variation selectors, ZWJ,
# and the emoji supplementary planes. Anything not in the configured prefix list.
_LEADING_SYMBOLS = re.compile(
    r"^[\s←-⇿⌀-➿⬀-⯿️‍\U0001F000-\U0001FAFF]+"
)
# Trailing serial numbers: bare digits or a "-2"/"_3" style suffix (政治7, 政治文-2).
_TRAILING_DIGITS = re.compile(r"[-_\s]*[0-9]+$")


def normalize_category(title: str, prefixes: list[str]) -> Category:
    s = title.strip()

    # Strip configured prefixes + leading symbols, repeatedly (order-independent).
    changed = True
    while changed:
        changed = False
        stripped = _LEADING_SYMBOLS.sub("", s)
        if stripped != s:
            s, changed = stripped.strip(), True
        for p in prefixes:
            if s.startswith(p):
                s, changed = s[len(p):].strip(), True

    # Subcategory split on first full/half-width colon.
    parts = re.split(r"[:：]", s, maxsplit=1)
    main = parts[0].strip()
    sub = parts[1].strip() if len(parts) > 1 and parts[1].strip() else None

    # Strip trailing serial digits from main and sub.
    main = _TRAILING_DIGITS.sub("", main).strip()
    if sub is not None:
        sub = _TRAILING_DIGITS.sub("", sub).strip() or None

    stem = main if sub is None else f"{main}-{sub}"
    display = main if sub is None else f"{main}:{sub}"
    return Category(main=main, sub=sub, filename_stem=stem, display=display)


def canonical_category(cat: Category, valid: set[str], aliases: dict[str, str]) -> str | None:
    """Map a title-derived Category onto one of the fixed vault categories, or None if unmapped.

    Priority: a valid subcategory beats the full stem beats the main. Aliases fill the gaps
    (e.g. 裝潢 -> 租房-裝潢). None means "needs a mapping" — surfaced in the dry-run report.
    """
    for candidate in (cat.sub, cat.filename_stem, cat.main):
        if not candidate:
            continue
        if candidate in valid:
            return candidate
        if candidate in aliases:
            return aliases[candidate]
    return None


def canonicalize_links(
    links: list[DiscoveredLink], valid: set[str], aliases: dict[str, str],
) -> tuple[list[DiscoveredLink], list[DiscoveredLink]]:
    """Split links into (mapped, unmapped). Mapped links get their category rewritten to the
    canonical vault category so the DB and output files use it (e.g. 生活-常識 -> 常識)."""
    mapped: list[DiscoveredLink] = []
    unmapped: list[DiscoveredLink] = []
    for l in links:
        canon = canonical_category(l.category, valid, aliases)
        if canon is None:
            unmapped.append(l)
        else:
            cat = Category(main=canon, sub=None, filename_stem=canon, display=canon)
            mapped.append(DiscoveredLink(l.url_original, l.url_normalized, cat, l.note_title))
    return mapped, unmapped


# A well-formed Threads post URL: /@<handle>/post/<id>. Handles are IG-style
# ([A-Za-z0-9._]); post ids are ~11-char shortcodes — require >= 9 to reject the
# garbage that manual double-pastes leave behind (e.g. .../post/Dpost, .../post/DV2g).
_THREADS_POST = re.compile(
    r"https?://(?:www\.)?threads\.(?:net|com)/@[A-Za-z0-9._]+/post/[A-Za-z0-9_-]{9,}"
)
# Anything that looks like it was meant to be a Threads post link, for corruption reporting.
_THREADS_LOOSE = re.compile(
    r"https?://[^\s\"'<>]*threads\.(?:net|com)[^\s\"'<>]*post[^\s\"'<>]*", re.IGNORECASE
)


def _href_and_text(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    hrefs = [a.get("href", "") for a in soup.find_all("a", href=True)]
    return " ".join(hrefs) + " " + soup.get_text(" ")


def extract_threads_links(html: str) -> list[str]:
    """Collect well-formed Threads post URLs from note HTML (<a href> + plain-text), first-seen order.

    Uses a strict pattern with finditer, so a double-paste like
    ``threads.https://www.threads.com/@x/post/<id>`` still yields the clean trailing URL,
    while truncated/garbled links produce no match (surfaced via find_malformed_threads_refs).
    """
    found: list[str] = []
    seen: set[str] = set()
    for m in _THREADS_POST.finditer(_href_and_text(html)):
        u = m.group(0)
        if u not in seen:
            seen.add(u)
            found.append(u)
    return found


def find_malformed_threads_refs(html: str) -> list[str]:
    """Return threads-looking tokens that contain no valid post URL (corrupted / truncated)."""
    text = _href_and_text(html)
    bad: list[str] = []
    seen: set[str] = set()
    for m in _THREADS_LOOSE.finditer(text):
        token = m.group(0)
        if _THREADS_POST.search(token):
            continue  # a valid URL lives inside (e.g. repaired double-domain)
        if token not in seen:
            seen.add(token)
            bad.append(token)
    return bad


def read_notes(folder_names: list[str]) -> list[tuple[str, str]]:
    """Return (note_title, body_html) for every note in the given Apple Notes folders."""
    results: list[tuple[str, str]] = []
    for folder in folder_names:
        proc = subprocess.run(
            ["osascript", "-e", _APPLESCRIPT, folder],
            capture_output=True, text=True, timeout=180,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"osascript failed for folder {folder!r}: {proc.stderr.strip()}")
        for record in proc.stdout.split(_REC_SEP):
            record = record.strip("\n")
            if not record or "\t" not in record:
                continue
            name, body = record.split("\t", 1)
            results.append((name, body))
    return results


def discover_links(
    notes: list[tuple[str, str]],
    prefixes: list[str],
    skip_titles: set[str] | None = None,
    resolve_share: Callable[[str], str | None] | None = None,
) -> list[DiscoveredLink]:
    """Turn (title, body_html) pairs into DiscoveredLinks; dedup by normalized URL (first-seen wins).

    Notes whose title is in ``skip_titles`` (e.g. a single saved post named after its share title)
    are ignored entirely. With ``resolve_share``, ``threads.com/share/<code>`` short links are
    resolved to their post URL (unresolvable ones are dropped); without it they are ignored.
    """
    skip = skip_titles or set()
    seen: set[str] = set()
    out: list[DiscoveredLink] = []
    for title, body in notes:
        if title.strip() in skip:
            continue
        cat = normalize_category(title, prefixes)
        raws = extract_threads_links(body)
        if resolve_share is not None:
            for share in find_share_links(_href_and_text(body)):
                resolved = resolve_share(share)
                if resolved:
                    raws.append(resolved)
        for raw in raws:
            norm = normalize_url(raw)
            if norm in seen:
                continue
            seen.add(norm)
            out.append(DiscoveredLink(raw, norm, cat, title))
    return out
