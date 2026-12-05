"""Command line for knowledge-base books (see twmemokit/kb/__init__.py)."""
from __future__ import annotations
import argparse
import json
import sys
from datetime import date
from pathlib import Path

from twmemokit import llm_tasks, paths, profile, taxonomy
from twmemokit.config import load_config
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
    kind = spec.get("kind")
    if kind == "facts":
        return kb_sources.from_facts(paths.FACTS, spec["region"], spec.get("topics"))
    if kind == "posts":
        return kb_sources.from_posts(paths.POSTS, spec.get("category"))
    if kind == "timeline_posts":
        return kb_sources.from_timeline_posts(load_config(), spec["view"])
    raise SystemExit(f"unknown source kind: {kind!r} (facts, posts or timeline_posts)")


def collect_leads(spec: dict | None) -> dict | None:
    if not spec:
        return None
    if spec.get("kind") == "pending_events":
        return kb_sources.pending_leads(load_config(), spec["view"])
    raise SystemExit(f"unknown leads kind: {spec.get('kind')!r} (pending_events)")


def write_json(path: Path, data) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


CITE_HELP = {
    "facts": "引用已查核的事實；還沒查核的時間軸事件列在「待查線索」，不能引用（公共事務、政治類建議用這個）",
    "posts": "直接引用貼文；每頁會標示「這是貼文的說法，不是查核過的事實」（生活、興趣類可用）",
}


def cmd_init(a) -> int:
    d = folder(a.name)
    if (d / "book.json").exists():
        print(f"{d}/book.json already exists; use `sources` to refresh")
        return 1
    cite = a.cite or ("facts" if a.region else "posts")
    if cite == "facts" and not a.region:
        raise SystemExit("--cite facts needs --region (facts are tagged by region)")
    leads = None
    if a.region:
        view = taxonomy.region_id(a.region)
        cats = [t for t in taxonomy.lanes(a.region) if t != taxonomy.OTHER_LANE]
        if cite == "facts":
            spec, leads = {"kind": "facts", "region": a.region}, {"kind": "pending_events", "view": view}
        else:
            spec = {"kind": "timeline_posts", "view": view}
    else:
        spec, cats = {"kind": "posts", "category": a.category}, []
    title = a.title or a.name
    book = {"title": title, "cite": cite, "source": spec, "guides": ["home"], "categories": cats}
    if leads:
        book["leads"] = leads
    (d / "guides").mkdir(parents=True, exist_ok=True)
    (d / "concepts").mkdir(exist_ok=True)
    write_json(d / "book.json", book)
    src = collect(spec)
    write_json(d / "sources.json", src)
    got = collect_leads(leads)
    if got is not None:
        write_json(d / "leads.json", got)
    (d / "guides" / "home.md").write_text(HOME.format(title=title, summary=f"{title}的知識庫。",
                                                     today=date.today().isoformat()), encoding="utf-8")
    picked = "" if a.cite else "（預設；要改用 --cite）"
    print(f"{d}: cite={cite}{picked} — {CITE_HELP[cite]}")
    print(f"  {len(src)} sources, {len(cats)} categories" + (f", {len(got)} leads" if got is not None else ""))
    return 0


def cmd_sources(a) -> int:
    d = folder(a.name)
    book = json.loads((d / "book.json").read_text(encoding="utf-8"))
    old = json.loads((d / "sources.json").read_text(encoding="utf-8")) if (d / "sources.json").exists() else {}
    new = collect(book["source"])
    for k, v in new.items():                       # keep what the book added by hand (captured, no_text)
        for f in ("captured", "no_text"):
            if old.get(k, {}).get(f):
                v[f] = old[k][f]
    write_json(d / "sources.json", new)
    added, gone = set(new) - set(old), set(old) - set(new)
    print(f"{d}: {len(new)} sources (+{len(added)} new, -{len(gone)} gone); new ones show up in 待整理")
    got = collect_leads(book.get("leads"))
    if got is not None:
        write_json(d / "leads.json", got)
        print(f"  {len(got)} leads (待查線索: not checked yet, not citable)")
    return 0


def principles_path() -> str:
    """Where the writing rules are, for the prompt (the session reads the file; it is too long to paste)."""
    return str(paths.PRINCIPLES if paths.PRINCIPLES.exists() else profile.folder() / "principles.md")


def cmd_update(a) -> int:
    from twmemokit.kb.update import run
    if a.llm:
        llm_tasks.use(a.llm)
    d = folder(a.name)
    r = run(d, principles_path(), yes=a.yes, batch=a.batch)
    print(f"{d}: assigned {r['assigned']}, skipped {r['skipped']}, pages written {r['written']}")
    for e in r["errors"]:
        print(f"  ! {e}")
    if r["waiting"]:
        print(f"  {r['waiting']} Claude Code task(s) waiting in {llm_tasks.TASKS_DIR}/ — answer them, then run again")
    elif not r["errors"]:
        print("  done; run `build` to check and write index.html")
    return 1 if r["errors"] else 0


def cmd_build(a) -> int:
    d = folder(a.name)
    rep = build(d)
    print(f"{d}/index.html: {rep.pages} pages, {rep.sources} sources, inbox={len(rep.inbox)} "
          f"wanted={len(rep.wanted)} unknown={len(rep.unknown)}")
    for slug, i in rep.unknown:
        print(f"  unknown source {i} in {slug}")
    for w, refs in rep.wanted.items():
        print(f"  wanted [[{w}]] from {', '.join(refs)}")
    for slug, i in rep.cited_leads:
        print(f"  {slug} cites lead {i}: it is not checked yet; check it and cite the fact instead")
    for c in rep.stray:
        print(f"  category not in book.json: {c}")
    return 0 if rep.ok else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m twmemokit.kb")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("init", help="new book: book.json, sources.json, guides/home.md")
    p.add_argument("name")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--region", help="a taxonomy region; categories = its sub-topics")
    g.add_argument("--category", help="a collector category of posts.jsonl (cite mode posts)")
    p.add_argument("--cite", choices=sorted(CITE_HELP),
                   help="facts: cite checked facts only (default with --region); posts: cite posts directly")
    p.add_argument("--title")
    p.set_defaults(fn=cmd_init)
    p = sub.add_parser("sources", help="refresh sources.json; pages are kept")
    p.add_argument("name")
    p.set_defaults(fn=cmd_sources)
    p = sub.add_parser("update", help="model step: put sources from 待整理 into pages (one page rewrite at a time)")
    p.add_argument("name")
    p.add_argument("--llm", choices=["api", llm_tasks.CLAUDE_CODE])
    p.add_argument("--yes", action="store_true", help="API mode only: agree to spend on the API")
    p.add_argument("--batch", type=int, default=20, help="sources per assignment prompt")
    p.set_defaults(fn=cmd_update)
    p = sub.add_parser("build", help="check citations and links, write index.html")
    p.add_argument("name")
    p.set_defaults(fn=cmd_build)
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
