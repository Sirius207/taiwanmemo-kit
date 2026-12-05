"""Command line for knowledge-base books (see twmemokit/kb/__init__.py)."""
from __future__ import annotations
import argparse
import json
import sys
from datetime import date
from pathlib import Path

from twmemokit import paths, taxonomy
from twmemokit.kb import sources as kb_sources
from twmemokit.kb.build import build

HOME = """---
title: {title}
category: 首頁
summary: {summary}
updated: {today}
---
## 從哪裡開始

左邊的分類，或上面搜尋。
"""


def folder(name: str) -> Path:
    return paths.KB / name


def collect(spec: dict) -> dict:
    if spec.get("kind") == "facts":
        return kb_sources.from_facts(paths.FACTS, spec["region"], spec.get("topics"))
    if spec.get("kind") == "posts":
        return kb_sources.from_posts(paths.POSTS, spec.get("category"))
    raise SystemExit(f"unknown source kind: {spec.get('kind')!r} (facts or posts)")


def cmd_init(a) -> int:
    d = folder(a.name)
    if (d / "book.json").exists():
        print(f"{d}/book.json already exists; use `sources` to refresh")
        return 1
    if a.region:
        spec = {"kind": "facts", "region": a.region}
        cats = [t for t in taxonomy.lanes(a.region) if t != taxonomy.OTHER_LANE]
    else:
        spec = {"kind": "posts", "category": a.category}
        cats = []
    title = a.title or a.name
    book = {"title": title, "source": spec, "guides": ["home"], "categories": cats}
    (d / "guides").mkdir(parents=True, exist_ok=True)
    (d / "concepts").mkdir(exist_ok=True)
    (d / "book.json").write_text(json.dumps(book, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    src = collect(spec)
    (d / "sources.json").write_text(json.dumps(src, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (d / "guides" / "home.md").write_text(HOME.format(title=title, summary=f"{title}的知識庫。",
                                                     today=date.today().isoformat()), encoding="utf-8")
    print(f"{d}: {len(src)} sources, {len(cats)} categories")
    return 0


def cmd_sources(a) -> int:
    d = folder(a.name)
    book = json.loads((d / "book.json").read_text(encoding="utf-8"))
    old = json.loads((d / "sources.json").read_text(encoding="utf-8")) if (d / "sources.json").exists() else {}
    new = collect(book["source"])
    for k, v in new.items():                       # keep what the book added by hand (captured, no_text, title)
        for f in ("captured", "no_text"):
            if old.get(k, {}).get(f):
                v[f] = old[k][f]
    (d / "sources.json").write_text(json.dumps(new, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    added, gone = set(new) - set(old), set(old) - set(new)
    print(f"{d}: {len(new)} sources (+{len(added)} new, -{len(gone)} gone); new ones show up in 待整理")
    return 0


def cmd_build(a) -> int:
    d = folder(a.name)
    rep = build(d)
    print(f"{d}/index.html: {rep.pages} pages, {rep.sources} sources, inbox={len(rep.inbox)} "
          f"wanted={len(rep.wanted)} unknown={len(rep.unknown)}")
    for slug, i in rep.unknown:
        print(f"  unknown source {i} in {slug}")
    for w, refs in rep.wanted.items():
        print(f"  wanted [[{w}]] from {', '.join(refs)}")
    for c in rep.stray:
        print(f"  category not in book.json: {c}")
    return 0 if rep.ok else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m twmemokit.kb")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("init", help="new book: book.json, sources.json, guides/home.md")
    p.add_argument("name")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--region", help="cite checked facts for this region; categories = its sub-topics")
    g.add_argument("--category", help="cite collected posts of this category")
    p.add_argument("--title")
    p.set_defaults(fn=cmd_init)
    p = sub.add_parser("sources", help="refresh sources.json; pages are kept")
    p.add_argument("name")
    p.set_defaults(fn=cmd_sources)
    p = sub.add_parser("build", help="check citations and links, write index.html")
    p.add_argument("name")
    p.set_defaults(fn=cmd_build)
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
