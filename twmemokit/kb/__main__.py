"""Command line for knowledge-base books (see twmemokit/kb/__init__.py)."""
from __future__ import annotations
import argparse
import json
import sys
from datetime import date
from pathlib import Path

from twmemokit import keys, llm_tasks, paths, profile, taxonomy
from twmemokit.config import load_config
from twmemokit.kb import sources as kb_sources
from twmemokit.kb.build import build, write_site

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
        return kb_sources.from_facts(paths.FACTS, spec.get("regions") or spec["region"], spec.get("topics"))
    if kind == "posts":
        return kb_sources.from_posts(paths.POSTS, spec.get("category"))
    if kind == "timeline_posts":
        return kb_sources.from_timeline_posts(load_config(), spec["view"])
    raise SystemExit(f"unknown source kind: {kind!r} (facts, posts or timeline_posts)")


def collect_leads(spec: dict | None) -> dict | None:
    if not spec:
        return None
    if spec.get("kind") == "pending_events":
        return kb_sources.pending_leads(load_config(), spec.get("views") or spec["view"])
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
    if a.region and len(a.region) > 1:     # a book of several small regions: the regions are its categories
        if cite != "facts":
            raise SystemExit("several --region work with --cite facts only")
        cats = list(dict.fromkeys(a.region))
        spec = {"kind": "facts", "regions": cats}
        leads = {"kind": "pending_events", "views": [taxonomy.region_id(r) for r in cats]}
    elif a.region:
        region = a.region[0]
        view = taxonomy.region_id(region)
        cats = [t for t in taxonomy.lanes(region) if t != taxonomy.OTHER_LANE]
        if cite == "facts":
            spec, leads = {"kind": "facts", "region": region}, {"kind": "pending_events", "view": view}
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
        print(f"  {r['waiting']} Claude Code task(s) for this book — answer them all, then run again:")
        for tid in r["tasks"]:
            print(f"    {llm_tasks.TASKS_DIR / (tid + '.prompt.md')}")
    elif not r["errors"]:
        print("  done; run `build` to check and write index.html")
    return 1 if r["errors"] else 0


PUBLIC_CONFIRM = """知識庫公開版的內容會被別人看到。
- 只放 cite=facts 的書；條目引用到公開版隱藏的事實就停下來（或在 book.json 的 public_exclude 排除那頁）。
- 已套用公開版的遮蔽（public-redact.txt）、一般人姓名改成〇〇〇、個人帳號改成「作者」，並跑隱私檢查。
- 條目是 AI 依事實整理的，可能有錯；發布後，內容的責任在發布者。
繼續輸出？"""


def cmd_build_public(a, d: Path) -> int:
    from twmemokit import facts_data
    from twmemokit.kb.public import build_public
    from twmemokit.people import load_people
    from twmemokit.tools import privacy_lint
    if not a.facts:
        raise SystemExit("--mode public needs --facts <public facts.json> (facts_export --mode public writes it)")
    if not a.check and not keys.confirm(PUBLIC_CONFIRM, a.yes):
        raise SystemExit("not exported")
    people = load_people(paths.PEOPLE)[0] if paths.PEOPLE.exists() else {}
    internal = json.loads(paths.FACTS.read_text(encoding="utf-8")) if paths.FACTS.exists() else {}
    allow = privacy_lint.load_allow()

    def scan(payload):
        return [h for h in privacy_lint.scan(payload) + privacy_lint.poll_scan(payload) if (h[0], h[1]) not in allow]
    files, rep = build_public(d, Path(a.facts), internal, facts_data.load_redact(paths.REDACT),
                             facts_data.public_accounts(people), a.facts_url, scan, a.shelf_url)
    if rep.refused:
        print(rep.refused)
    for slug, ids in rep.blocked.items():
        print(f"  {slug} cites facts hidden on the public page: {', '.join(ids)} — rewrite it or add it to public_exclude")
    for key, rule, snip in rep.privacy:
        print(f"  privacy [{rule}] {key}: …{snip}…")
    if files is None:
        print("public version not written")
        return 1
    left = f"; left out: {', '.join(rep.excluded)}" if rep.excluded else ""
    if a.check:
        print(f"public check passed: {rep.pages} pages, {rep.sources} public facts{left} (nothing written)")
        return 0
    out = Path(a.out) if a.out else paths.EXPORTS / "kb" / a.name
    write_site(out, files)
    print(f"{out}/index.html: {rep.pages} pages, {rep.sources} public facts{left}")
    return 0


def cmd_build(a) -> int:
    d = folder(a.name)
    if a.mode == "public":
        return cmd_build_public(a, d)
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
    g.add_argument("--region", action="append",
                   help="a taxonomy region; categories = its sub-topics. Repeat it for one book of several small "
                        "regions (e.g. 其他縣市); the regions are then its categories")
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
    p.add_argument("--mode", choices=["personal", "public"], default="personal")
    p.add_argument("--facts", help="public: the public facts page's data/facts.json")
    p.add_argument("--out", help="public: output folder (default exports/kb/<name>)")
    p.add_argument("--facts-url", default="../../", help="public: where the facts page is, from the book's page")
    p.add_argument("--shelf-url", help="public: a page listing all books (e.g. ../), linked as 所有知識庫")
    p.add_argument("--yes", action="store_true", help="public: skip the question (after reading it)")
    p.add_argument("--check", action="store_true", help="public: run every check, write nothing (no question)")
    p.set_defaults(fn=cmd_build)
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
