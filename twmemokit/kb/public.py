"""The public version of a book (cite mode facts only), built from the public facts page's own data.

    uv run python -m twmemokit.kb build <name> --mode public --facts exports/my-memo-public/data/facts.json \\
        --out exports/kb/<name> [--facts-url ../../] [--yes]

What is public is decided by the facts page, not here: a fact is public when it is in the public facts.json that
`facts_export --mode public` wrote (hide list, redactions and privacy rules already applied there). Then:
- a page citing a fact that is not public stops the build, unless the page is listed in book.json "public_exclude";
- page text gets the same redactions (public-redact.txt), names of private people tagged on the cited facts become
  〇〇〇, personal @handles become 「作者」, Threads links are dropped;
- citations link to the fact on the facts page (`<facts-url>#f=<public id>`), not to the internal key;
- 待整理, 待查線索, 待寫條目, 內容未存 and 最近更新 are left out; links to left-out pages become plain text;
- the pages go through privacy_lint like the facts page; any hit stops the build.
"""
from __future__ import annotations
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from twmemokit.fact_points import private_names
from twmemokit.facts_data import THREADS_URL, public_key, scrub
from twmemokit.kb.build import LINK, assemble, cites, load_book, render
from twmemokit.kb.sources import _short

PUBLIC_PAGES = ("_conflicts", "_timely", "_sources")


@dataclass
class PublicReport:
    pages: int = 0
    sources: int = 0
    blocked: dict[str, list[str]] = field(default_factory=dict)     # page -> cited facts that are not public
    excluded: list[str] = field(default_factory=list)
    privacy: list[tuple[str, str, str]] = field(default_factory=list)
    refused: str = ""

    @property
    def ok(self) -> bool:
        return not (self.blocked or self.privacy or self.refused)


def public_facts(path: Path) -> dict[str, dict]:
    """{public id: fact} from the public facts page's data/facts.json."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return {f["key"]: f for f in data.get("facts") or []}


def hidden_names(internal: dict, keys: list[str]) -> list[str]:
    """Private people tagged on these facts' points: never named in public text."""
    return sorted({n for k in keys for n in private_names((internal.get(k) or {}).get("points"))}, key=len, reverse=True)


def clean_text(text: str, redact, names: list[str], accounts: set[str]) -> str:
    t = THREADS_URL.sub("", scrub(text, accounts))
    for pat, repl in redact:
        t = pat.sub(repl, t)
    for n in names:
        t = t.replace(n, "〇〇〇")
    return t


def build_public(folder: Path, public_path: Path, internal: dict, redact, accounts: set[str],
                 facts_url: str = "../../", scan=None, shelf_url: str | None = None) -> tuple[str | None, PublicReport]:
    """(files, report); files ({name: text}, see build.render) is None when the report is not ok. `scan(payload) -> [(key, rule, snippet)]` is
    privacy_lint's check (passed in so tests can stub it)."""
    book, sources, pages, _leads = load_book(folder)
    rep = PublicReport()
    if book.get("cite", "facts") != "facts":
        rep.refused = "公開版只給 cite=facts 的書：引用貼文的書含帳號與未查核的說法"
        return None, rep
    pub = public_facts(public_path)
    pk = {k: public_key("f", k) for k in sources}
    is_public = {k for k in sources if pk[k] in pub}
    exclude = set(book.get("public_exclude") or [])

    kept = {}
    for slug, p in pages.items():
        if slug in exclude:
            rep.excluded.append(slug)
            continue
        bad = [i for i in cites(p["md"]) if i in sources and i not in is_public]
        if bad:
            rep.blocked[slug] = bad
            continue
        names = hidden_names(internal, cites(p["md"]))
        kept[slug] = {**p, **{k: clean_text(p[k], redact, names, accounts) for k in ("md", "title", "summary")}}
    gone = re.compile(r"^\s*[-*] \[\[([^\]|]+)(?:\|[^\]]+)?\]\][：:，,\s].*$|^\s*[-*] \[\[([^\]|]+)(?:\|[^\]]+)?\]\]\s*$", re.M)
    for p in kept.values():
        # a list item that starts with a link to a left-out page (a 相關 entry) goes; any other such link keeps only
        # its link text, never the page's slug or title
        p["md"] = gone.sub(lambda m: m.group(0) if (m.group(1) or m.group(2)).strip() in kept else "", p["md"])
        p["md"] = re.sub(r"\n{3,}", "\n\n", p["md"])
        p["md"] = LINK.sub(lambda m: m.group(0) if m.group(1).strip() in kept else (m.group(2) or "（未公開條目）"), p["md"])

    src = {k: {"label": s.get("date") or "事實", "date": s.get("date", ""), "url": f"{facts_url}#f={pk[k]}",
               "title": _short(clean_text(pub[pk[k]].get("text", ""), redact, [], accounts)), "no_text": False}
           for k, s in sources.items() if k in is_public}
    rep.excluded.sort()
    if scan is not None:
        payload = {"facts": [{"key": slug, "text": p["md"], "summary": p["summary"]} for slug, p in kept.items()]}
        rep.privacy = scan(payload)
    if not rep.ok:
        return None, rep

    all_pages, _ = assemble(book, src, kept)
    out = {s: p for s, p in all_pages.items() if p["kind"] != "generated" or s.startswith("cat:") or s in PUBLIC_PAGES}
    for p in out.values():                 # generated pages may name left-out pages
        p["backlinks"] = [b for b in p["backlinks"] if b in out]
        p["related"] = [b for b in p["related"] if b in out]
    rep.pages, rep.sources = len(kept), len(src)
    shown = {k: v for k, v in book.items() if k in ("title", "cite", "guides", "categories")}   # not the source spec
    links = {"facts_url": facts_url, **({"shelf_url": shelf_url} if shelf_url else {})}
    return render({**shown, "mode": "public", **links}, src, out), rep
