"""Second link source: CSV exports of saved posts (e.g. ThreadPocket: Title,URL,...,Categories).

Each row's first category (「主要： 政治; 學習： 社交」 -> 「主要： 政治」) becomes a pseudo
note title, so CSV links flow through the same discover_links / canonicalize_links path as
Apple Notes: 「X： Y」 maps via the subcategory Y, config aliases fill gaps, and links already
archived are deduped by URL. Rows without a category go to the 其他 catch-all.
"""
from __future__ import annotations
import csv
import glob
import re
from collections import OrderedDict

FALLBACK_CATEGORY = "其他"
_THREADS = re.compile(r"https?://(?:www\.)?threads\.(?:net|com)/")


def read_csv_sources(patterns: list[str]) -> tuple[list[tuple[str, str]], list[str]]:
    """Return (notes, skipped). notes = [(category title, newline-joined Threads URLs)];
    skipped = non-Threads URLs (Instagram etc.) the scraper can't fetch."""
    grouped: OrderedDict[str, list[str]] = OrderedDict()
    skipped: list[str] = []
    for path in sorted({p for pat in patterns for p in glob.glob(pat)}):
        with open(path, encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                url = (row.get("URL") or "").strip()
                if not url:
                    continue
                if not _THREADS.match(url):
                    skipped.append(url)
                    continue
                first = (row.get("Categories") or "").split(";")[0].strip()
                grouped.setdefault(first or FALLBACK_CATEGORY, []).append(url)
    # Wrapped as HTML (like an Apple Note body) so the shared extractor parses it quietly.
    return [(title, "<div>" + "<br>".join(urls) + "</div>") for title, urls in grouped.items()], skipped
