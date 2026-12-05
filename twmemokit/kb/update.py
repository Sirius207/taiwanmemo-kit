"""The model step: put the sources waiting in 待整理 into pages, one page rewrite at a time.

    uv run python -m twmemokit.kb update <name> --llm claude-code   # prompts go to llm_tasks/; answer, run again
    uv run python -m twmemokit.kb update <name> --yes               # API mode (ANTHROPIC_API_KEY; costs money)

Round 1 (kb-assign): the waiting sources and the page list go to the model one batch at a time (the next batch is
asked only after this one is answered, so it sees the pages this one opens); it answers which page each source
belongs to, which new pages to open, and which sources to skip. Answers are kept in plan.json, so a source is
assigned once even when the inbox changes between runs.
Round 2 (kb-write), once every source is assigned: one prompt per page that gets sources: the page as it is, the new
sources in full, the rules, and every page it may link to (including new pages written in the same round); the
model returns the whole page. Before it is written: frontmatter present, every old citation kept, every new source
cited, nothing cited that is unknown or a lead. The old page goes to .history/, the change to updates.jsonl.
Skipped sources go to skipped.json and leave 待整理.
"""
from __future__ import annotations
import json
import re
from datetime import date, datetime
from pathlib import Path

from twmemokit import keys, llm_tasks
from twmemokit.llm_tasks import strip_fence
from twmemokit.kb.build import FRONT, assemble, cites, load_book, load_skipped, read_page

MODEL = "claude-sonnet-5"
BATCH = 20
SLUG = re.compile(r"^[a-z0-9][a-z0-9\-]*$")

RULES = """寫作規則：
- 只寫來源裡有的事；不確定就照實寫，不要補。每一句事實後面用〔來源ID〕標出處，多個用〔ID1,ID2〕。
- 說法要標明是誰說的（「議員指…；市府稱…」）；不同立場用同一把尺，雙方的回應都放。
- 來源互相矛盾時，在「## 各家說法」用表格並列，不選邊。
- 之後可能改變的資訊（審理中、預計日期、金額會變）寫成一行「> **時效**：…〔ID〕」。
- 連到其他條目用 [[slug]]，只能連到下面列出的條目。
- 一般人不寫姓名與可回推身分的細節；未成年人、自殺、性犯罪被害人照原則 §9。
- 用字精簡，表格優先於長段落；不寫評論、不下結論。"""


def _ask(prompt: str, kind: str, client) -> str:
    if llm_tasks.enabled():
        return llm_tasks.ask(prompt, kind)
    resp = client.messages.create(model=MODEL, max_tokens=8192, messages=[{"role": "user", "content": prompt}])
    return resp.content[0].text


def _source_block(i: str, s: dict) -> str:
    where = f"（{s['where']}）" if s.get("where") else ""
    return f"[{i}] {s.get('date', '')} {s.get('label', '')}{where}\n{s.get('text') or s.get('title', '')}"


def _page_list(pages: dict, planned: dict | None = None) -> str:
    rows = [f"- {p['slug']} | {p['title']} | {p['category']} | {p['summary']}" for p in pages.values() if p["kind"] == "concept"]
    rows += [f"- {s} | {m.get('title', '')} | {m.get('category', '')} | {m.get('summary', '')}（新條目，這次會寫）"
             for s, m in (planned or {}).items() if s not in pages]
    return "\n".join(rows)


def assign_prompt(book: dict, pages: dict, batch: list[tuple[str, dict]], planned: dict | None = None) -> str:
    cats = "、".join(book.get("categories", [])) or "（沒有固定分類，可以新開）"
    return f"""你在整理知識庫「{book.get('title', '')}」（引用方式：{book.get('cite', 'facts')}）。
把下面每一則來源放進一個既有條目，或開新條目；跟這本書無關、或只是重複既有內容的，列為略過。
一個條目寫一件持續發展的事；能放進既有條目就不要新開。

分類：{cats}

既有條目（slug | 標題 | 分類 | 一句話）：
{_page_list(pages, planned) or '（還沒有）'}

來源：
{chr(10).join(_source_block(i, s) for i, s in batch)}

只回 JSON：
{{"assign": [{{"source": "來源ID", "page": "既有或新條目的 slug"}}],
  "new": [{{"slug": "英文小寫與連字號", "title": "標題", "category": "上面的分類之一", "summary": "一句話"}}],
  "skip": [{{"source": "來源ID", "reason": "為什麼略過"}}]}}
每一則來源剛好出現在 assign 或 skip 其中一處。"""


def write_prompt(book: dict, pages: dict, sources: dict, slug: str, new_ids: list[str], new_meta: dict | None,
                 principles: str, planned: dict | None = None) -> str:
    p = pages.get(slug)
    if p:
        current = (ROOT_FMT.format(title=p["title"], category=p["category"], summary=p["summary"],
                                   updated=p["updated"]) + p["md"])
        old_ids = [i for i in cites(p["md"]) if i in sources]
    else:
        m = new_meta or {"title": slug, "category": "", "summary": ""}
        current = f"（新條目）title: {m['title']}；category: {m['category']}；summary: {m['summary']}"
        old_ids = []
    others = "\n".join([f"- [[{q['slug']}]] {q['title']}" for q in pages.values() if q["slug"] != slug] +
                       [f"- [[{s}]] {m.get('title', '')}（新條目，這次會寫）" for s, m in (planned or {}).items()
                        if s != slug and s not in pages])
    known = "\n".join(f"- {i}：{sources[i].get('title', '')}" for i in old_ids)
    return f"""你在更新知識庫「{book.get('title', '')}」的條目 `{slug}`。把新來源寫進去，回傳整頁（含 frontmatter）。

{RULES}
完整原則見 {principles}（照它寫，特別是用字、隱私與政治人物的部分）。

格式：
---
title: …
category: …
summary: 一句話，這頁現在的結論
updated: {date.today().isoformat()}
---
（內文，不要再寫一次 # 標題）

必須：保留現在每一個〔來源ID〕（可以改寫句子，不能拿掉出處）；每一則新來源至少引用一次；只能引用下面列出的來源ID。

現在的條目：
{current}

條目已引用的來源：
{known or '（沒有）'}

新來源（全文）：
{chr(10).join(_source_block(i, sources[i]) for i in new_ids)}

可以連到的其他條目：
{others or '（沒有）'}

只回整頁 Markdown，不要加說明。"""


ROOT_FMT = "---\ntitle: {title}\ncategory: {category}\nsummary: {summary}\nupdated: {updated}\n---\n"


def check_page(text: str, old_ids: list[str], new_ids: list[str], sources: dict, leads: dict | None) -> list[str]:
    """Problems with a rewritten page; empty when it can be written."""
    m = FRONT.match(text.strip() + "\n")
    if not m or "title: " not in m.group(1) or "category: " not in m.group(1):
        return ["沒有 frontmatter（title、category）"]
    got = set(cites(m.group(2)))
    out = [f"拿掉了原本的出處 {i}" for i in old_ids if i not in got]
    out += [f"沒有引用新來源 {i}" for i in new_ids if i not in got]
    for i in sorted(got - set(sources)):
        out.append(f"引用了待查線索 {i}" if leads and i in leads else f"引用了不存在的來源 {i}")
    return out


def _load(path: Path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def _save(path: Path, data) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def parse_assign(raw: str, batch_ids: list[str]) -> dict:
    data = json.loads(strip_fence(raw))
    out = {"assign": {}, "new": {}, "skip": {}}
    for n in data.get("new") or []:
        if SLUG.match(n.get("slug", "")):
            out["new"][n["slug"]] = {k: n.get(k, "") for k in ("title", "category", "summary")}
    for a in data.get("assign") or []:
        if a.get("source") in batch_ids and a.get("page"):
            out["assign"][a["source"]] = a["page"]
    for s in data.get("skip") or []:
        if s.get("source") in batch_ids:
            out["skip"][s["source"]] = s.get("reason", "")
    return out


def run(folder: Path, principles: str, yes: bool = False, batch: int = BATCH) -> dict:
    """One pass. Returns counts: assigned, skipped, written, waiting (Claude Code tasks), errors."""
    book, sources, pages, leads = load_book(folder)
    skipped = load_skipped(folder)
    _, rep = assemble(book, sources, dict(pages), leads, skipped)
    plan = _load(folder / "plan.json", {"assign": {}, "new": {}})
    out = {"assigned": 0, "skipped": 0, "written": 0, "waiting": 0, "errors": [], "tasks": []}

    todo = [i for i in rep.inbox if i not in plan["assign"] and i not in skipped]
    client = None
    if not llm_tasks.enabled() and (todo or plan["assign"]):
        chars = sum(len(_source_block(i, sources[i])) for i in todo) + len(_page_list(pages)) * max(1, len(todo) // batch)
        print(f"API mode: about {chars // 2:,} input tokens for assignment, plus one rewrite per page ({MODEL}).")
        if not yes:
            print("Not run: add --yes to spend on the API, or use --llm claude-code (no API bill).")
            return out
        client = keys.anthropic("知識庫整理")

    for k in range(0, len(todo), batch):     # one batch at a time: the next one sees the pages this one opens
        part = [(i, sources[i]) for i in todo[k:k + batch]]
        try:
            got = parse_assign(_ask(assign_prompt(book, pages, part, plan["new"]), "kb-assign", client),
                               [i for i, _ in part])
        except llm_tasks.Pending as e:
            out["waiting"] += len(e.ids)
            out["tasks"] += e.ids
            break
        except (json.JSONDecodeError, AttributeError) as e:
            out["errors"].append(f"kb-assign 回覆不是預期的 JSON：{e}")
            continue
        plan["new"].update(got["new"])
        for i, page in got["assign"].items():
            if page in pages or page in plan["new"]:
                plan["assign"][i] = page
            else:
                out["errors"].append(f"{i} 指到不存在的條目 {page}（沒列在 new）")
        skipped.update(got["skip"])
        out["assigned"] += len(got["assign"])
        out["skipped"] += len(got["skip"])
    _save(folder / "plan.json", plan)
    _save(folder / "skipped.json", skipped)

    if out["waiting"]:                       # assignment not finished: no rewrites yet, so pages can link each other
        _save(folder / "plan.json", plan)
        return out
    by_page: dict[str, list[str]] = {}
    for i, page in plan["assign"].items():
        if i in sources:
            by_page.setdefault(page, []).append(i)
    hist = folder / ".history"
    snapshot = dict(pages)                 # every prompt of this run sees the same pages and planned pages, so
    planned = dict(plan["new"])            # writing one page mid-run does not change the others' prompts
    for slug, new_ids in sorted(by_page.items()):
        p = pages.get(slug)
        old_ids = [i for i in cites(p["md"]) if i in sources] if p else []
        try:
            raw = _ask(write_prompt(book, snapshot, sources, slug, new_ids, planned.get(slug), principles,
                                    planned), "kb-write", client)
        except llm_tasks.Pending as e:
            out["waiting"] += len(e.ids)
            out["tasks"] += e.ids
            continue
        text = strip_fence(raw) if raw.strip().startswith("```") else raw.strip()
        problems = check_page(text, old_ids, new_ids, sources, leads)
        if problems:
            out["errors"].append(f"{slug}：" + "；".join(problems) + "（改好 response 再跑一次）")
            continue
        target = folder / "concepts" / f"{slug}.md"
        if target.exists():
            hist.mkdir(exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d%H%M%S")
            (hist / f"{slug}.{stamp}.md").write_text(target.read_text(encoding="utf-8"), encoding="utf-8")
        target.parent.mkdir(exist_ok=True)
        target.write_text(text + "\n", encoding="utf-8")
        with (folder / "updates.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps({"at": datetime.now().isoformat(timespec="seconds"), "page": slug,
                                "new_page": p is None, "added": new_ids}, ensure_ascii=False) + "\n")
        for i in new_ids:
            plan["assign"].pop(i, None)
        plan["new"].pop(slug, None)
        pages[slug] = read_page(target, "concept")
        out["written"] += 1
    _save(folder / "plan.json", plan)
    return out


