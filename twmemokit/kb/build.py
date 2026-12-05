"""Read a book folder, check it, and render it to one HTML file.

Checks: every citation names a known source (`unknown`) and not a lead (`cited_leads`: unchecked, never
citable), every [[link]] names a page (`wanted`), every page's category is in book.json (`stray`).
Sources no page cites go to 待整理.
Generated pages: one index per category, 待整理, 待查線索 (leads.json, by sub-topic), 內容未存, 說法不一致
(pages with a "## 各家說法" section), 有時效的資訊 (`> **時效**：…` notes), 待寫條目, 最近更新, 所有來源.
"""
from __future__ import annotations
import json
import re
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

CITE = re.compile(r"〔([^〔〕\s]+)〕")            # 〔id〕 or 〔id1,id2〕; ids may be fact keys, post ids or event ids
LINK = re.compile(r"\[\[([^\]|]+)(?:\|([^\]]+))?\]\]")
TIMELY = re.compile(r"^> \*\*時效\*\*[：:]\s*(.+)$", re.M)
FRONT = re.compile(r"---\n(.*?)\n---\n(.*)", re.S)
CONFLICTS = re.compile(r"^## 各家說法", re.M)
TEMPLATE = Path(__file__).resolve().parent.parent / "static" / "kb" / "template.html"
MAINT = ["_recent", "_inbox", "_leads", "_wanted", "_conflicts", "_timely", "_notext", "_sources"]


@dataclass
class Report:
    pages: int = 0
    sources: int = 0
    unknown: list[tuple[str, str]] = field(default_factory=list)
    wanted: dict[str, list[str]] = field(default_factory=dict)
    stray: list[str] = field(default_factory=list)
    inbox: list[str] = field(default_factory=list)
    cited_leads: list[tuple[str, str]] = field(default_factory=list)
    leads: int = 0

    @property
    def ok(self) -> bool:
        return not self.unknown and not self.cited_leads


def read_page(path: Path, kind: str) -> dict:
    text = path.read_text(encoding="utf-8")
    m = FRONT.match(text)
    head, body = (m.group(1), m.group(2)) if m else ("", text)
    meta = dict(line.split(": ", 1) for line in head.splitlines() if ": " in line)
    return {"slug": path.stem, "kind": kind, "title": meta.get("title", path.stem),
            "category": meta.get("category", ""), "summary": meta.get("summary", ""),
            "updated": meta.get("updated", ""), "md": body.strip()}


def cites(md: str) -> list[str]:
    return list(dict.fromkeys(i for g in CITE.findall(md) for i in g.split(",")))


def load_book(folder: Path) -> tuple[dict, dict, dict, dict | None]:
    book = json.loads((folder / "book.json").read_text(encoding="utf-8"))
    sources = json.loads((folder / "sources.json").read_text(encoding="utf-8"))
    lf = folder / "leads.json"
    leads = json.loads(lf.read_text(encoding="utf-8")) if lf.exists() else None
    pages = {}
    for kind, sub in (("guide", "guides"), ("concept", "concepts")):
        for f in sorted((folder / sub).glob("*.md")):
            p = read_page(f, kind)
            pages[p["slug"]] = p
    return book, sources, pages, leads


def load_skipped(folder: Path) -> dict[str, str]:
    """Sources `update` decided not to use ({id: reason}); they stay citable but leave 待整理."""
    f = folder / "skipped.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}


def _generated(slug, title, summary, md, category="維護"):
    return {"slug": slug, "kind": "generated", "title": title, "category": category, "summary": summary,
            "updated": "", "md": md, "sources": cites(md), "meta": {"n": 0, "from": "", "to": ""},
            "backlinks": [], "related": []}


def _src_cell(sources: dict, i: str) -> str:
    s = sources[i]
    return f"[{s.get('title') or i}]({s['url']})" if s.get("url") else (s.get("title") or i)


def _leads_page(leads: dict) -> str:
    by_lane: dict[str, list] = defaultdict(list)
    for i, e in leads.items():
        by_lane[e.get("lane") or "其他"].append((i, e))
    out = ["還沒查核的事件。這裡只列出來讓你知道，**不能引用**：查核過、寫成事實之後，才放進條目。"]
    for lane in sorted(by_lane):
        out.append(f"\n## {lane}\n\n| 日期 | 事件 | 貼文 |\n|---|---|---|")
        for i, e in sorted(by_lane[lane], key=lambda x: x[1].get("date", ""), reverse=True):
            posts = "、".join(f"[{p['label']}]({p['url']})" if p.get("url") else p["label"] for p in e.get("posts", []))
            what = e.get("title", i) + (f"<br>{e['summary']}" if e.get("summary") else "")
            out.append(f"| {e.get('date', '')} | {what} | {posts or '—'} |")
    return "\n".join(out)


def assemble(book: dict, sources: dict, pages: dict, leads: dict | None = None,
             skipped: dict | None = None) -> tuple[dict, Report]:
    """All pages (written and generated) with citations, backlinks and related pages filled in."""
    rep = Report(pages=len(pages), sources=len(sources), leads=len(leads or {}))
    cited_by, wanted, backlinks = defaultdict(list), defaultdict(list), defaultdict(list)
    for p in pages.values():
        p["sources"] = cites(p["md"])
        for i in p["sources"]:
            if i in sources:
                cited_by[i].append(p["slug"])
            elif leads and i in leads:
                rep.cited_leads.append((p["slug"], i))
            else:
                rep.unknown.append((p["slug"], i))
        for target, _ in LINK.findall(p["md"]):
            target = target.strip()
            if target not in pages:
                wanted[target].append(p["slug"])
            elif target != p["slug"] and p["slug"] not in backlinks[target]:
                backlinks[target].append(p["slug"])

    for p in pages.values():
        ids = [i for i in p["sources"] if i in sources]
        dates = sorted(sources[i]["date"] for i in ids if sources[i].get("date"))
        p["meta"] = {"n": len(ids), "from": dates[0] if dates else "", "to": dates[-1] if dates else ""}
        p["backlinks"] = backlinks.get(p["slug"], [])
        rel = []
        if p["kind"] == "concept":             # pages sharing 2+ sources that are not already linked either way
            mine, linked = set(ids), set(p["backlinks"]) | {s.strip() for s, _ in LINK.findall(p["md"])}
            for q in pages.values():
                shared = len(mine & set(q["sources"]))
                if q is not p and q["kind"] == "concept" and shared >= 2 and q["slug"] not in linked:
                    rel.append((shared, q["slug"]))
        p["related"] = [s for _, s in sorted(rel, reverse=True)[:5]]

    link = "[[{}]]".format
    concepts = [p for p in pages.values() if p["kind"] == "concept"]
    gen = []
    for cat in book.get("categories", []):
        rows = [p for p in concepts if p["category"] == cat]
        md = "| 條目 | 一句話 | 來源 |\n|---|---|---|\n" + "\n".join(
            f"| {link(p['slug'])} | {p['summary']} | {p['meta']['n']} |" for p in rows)
        gen.append(_generated(f"cat:{cat}", cat, f"這個分類有 {len(rows)} 個條目。", md, category=cat))
    rep.stray = sorted({p["category"] for p in concepts} - set(book.get("categories", [])))

    skipped = {i: r for i, r in (skipped or {}).items() if i in sources and not cited_by.get(i)}
    rep.inbox = [i for i, s in sources.items() if not cited_by.get(i) and not s.get("no_text") and i not in skipped]
    rep.inbox.sort(key=lambda i: (sources[i].get("captured") or sources[i].get("date") or ""), reverse=True)
    md = "還沒有被任何條目引用的來源。整理時把它們放進既有條目，或開新條目。\n\n" + (
        "| 日期 | 來源 |\n|---|---|\n" + "\n".join(f"| {sources[i].get('date', '')} | {_src_cell(sources, i)} |"
                                         for i in rep.inbox)
        if rep.inbox else "目前沒有。每一則來源都已引用或略過。") + (
        "\n\n## 略過\n\n整理時判斷不放進條目的來源（skipped.json）。\n\n| 來源 | 原因 |\n|---|---|\n" + "\n".join(
            f"| {_src_cell(sources, i)} | {r} |" for i, r in skipped.items()) if skipped else "")
    gen.append(_generated("_inbox", "待整理", f"{len(rep.inbox)} 則來源還沒被引用。", md))

    if leads is not None:
        gen.append(_generated("_leads", "待查線索", f"{len(leads)} 件還沒查核，不能引用。", _leads_page(leads)))

    notext = [i for i, s in sources.items() if s.get("no_text")]
    md = "沒有存到文字的來源（只有圖片或影片）。補上文字後就能整理進條目。\n\n| 來源 | 被引用於 |\n|---|---|\n" + "\n".join(
        f"| {_src_cell(sources, i)} | {'、'.join(link(s) for s in cited_by.get(i, [])) or '—'} |" for i in notext)
    gen.append(_generated("_notext", "內容未存", f"{len(notext)} 則來源沒有文字。", md))

    conf = [p for p in pages.values() if CONFLICTS.search(p["md"])]
    md = "這些條目裡，不同來源對同一件事給了不同的數字或說法。\n\n" + "\n".join(
        f"- {link(p['slug'])}：{p['summary']}" for p in conf)
    gen.append(_generated("_conflicts", "說法不一致", f"{len(conf)} 個條目有不同說法。", md))

    tl = [(p, t) for p in pages.values() for t in TIMELY.findall(p["md"])]
    md = "寫下時成立、之後可能改變的資訊。用之前再查一次。\n\n| 條目 | 內容 |\n|---|---|\n" + "\n".join(
        f"| {link(p['slug'])} | {t} |" for p, t in tl)
    gen.append(_generated("_timely", "有時效的資訊", f"{len(tl)} 則需要定期確認。", md))

    rep.wanted = dict(sorted(wanted.items()))
    md = ("有條目連過去、但還沒寫的頁面。\n\n| 條目代號 | 被誰連到 |\n|---|---|\n" + "\n".join(
        f"| `{w}` | {'、'.join(link(s) for s in refs)} |" for w, refs in rep.wanted.items())
        if rep.wanted else "目前沒有。所有連結都指向已存在的條目。")
    gen.append(_generated("_wanted", "待寫條目", f"{len(rep.wanted)} 個。", md))

    recent = sorted(pages.values(), key=lambda p: p["updated"], reverse=True)[:15]
    newest = sorted(sources, key=lambda i: sources[i].get("captured") or sources[i].get("date") or "",
                    reverse=True)[:10]
    md = "## 最近更新的條目\n\n| 更新 | 條目 |\n|---|---|\n" + "\n".join(
        f"| {p['updated']} | {link(p['slug'])} |" for p in recent) + \
        "\n\n## 最新的來源\n\n| 日期 | 來源 | 被引用於 |\n|---|---|---|\n" + "\n".join(
        f"| {sources[i].get('captured') or sources[i].get('date', '')} | {_src_cell(sources, i)} | "
        f"{'、'.join(link(s) for s in cited_by.get(i, [])) or '待整理'} |" for i in newest)
    gen.append(_generated("_recent", "最近更新", "條目更新與最新的來源。", md))

    md = f"共 {len(sources)} 則來源。\n\n| 日期 | 來源 | 被引用於 |\n|---|---|---|\n" + "\n".join(
        f"| {s.get('date', '')} | {_src_cell(sources, i)} | {'、'.join(link(x) for x in cited_by.get(i, [])) or '—'} |"
        for i, s in sorted(sources.items(), key=lambda kv: kv[1].get("date", "")))
    gen.append(_generated("_sources", "所有來源", f"{len(sources)} 則來源。", md))

    return {p["slug"]: p for p in list(pages.values()) + gen}, rep


STATIC = ("kb.js", "marked.min.js")     # copied next to index.html; data.js is written per book


def render(book: dict, sources: dict, all_pages: dict, template: Path = TEMPLATE) -> dict[str, str]:
    """The site's files: index.html (no inline script, so a strict CSP allows it), data.js, kb.js, marked.min.js."""
    slim = {i: {k: v for k, v in s.items() if k != "text"} for i, s in sources.items()}   # full text is for the model
    data = {"book": book, "pages": all_pages, "sources": slim, "maint": [m for m in MAINT if m in all_pages]}
    title = book.get("title", "").replace("&", "&amp;").replace("<", "&lt;")
    files = {"index.html": template.read_text(encoding="utf-8").replace("__TITLE__", title),
             "data.js": "window.KB_DATA = " + json.dumps(data, ensure_ascii=False) + ";\n"}
    for name in STATIC:
        files[name] = (template.parent / name).read_text(encoding="utf-8")
    return files


def write_site(out: Path, files: dict[str, str]) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        (out / name).write_text(text, encoding="utf-8")


def build(folder: Path) -> Report:
    book, sources, pages, leads = load_book(folder)
    all_pages, rep = assemble(book, sources, pages, leads, load_skipped(folder))
    write_site(folder, render(book, sources, all_pages))
    return rep
