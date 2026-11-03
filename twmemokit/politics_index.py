"""政治 index: AI-classify every 政治 post into a fixed tree (politics_tree.yaml), then
write one Obsidian page per tree node under <vault>/政治index/ and a nested-tag line
(#政治index/<path>) onto each post's ocr/政治/<post_id>.md note.

Classifications are cached in state.db (politics_index table), so runs are resumable and
`--rebuild-only` regenerates pages/tags without calling the API.
"""
from __future__ import annotations
import argparse
import json
import logging
import os
import re
import sqlite3
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from dotenv import load_dotenv

from twmemokit import keys, paths
from twmemokit import llm_tasks
from twmemokit.config import load_config
from twmemokit.enrich import _strip_fence
from twmemokit.logs import setup_logging as _setup_logging

log = logging.getLogger("twmemokit.politics")

ROOT = "政治index"
CATEGORY = "政治"
GENERATED_MARK = "generated: politics_index"
TAG_LINE = re.compile(rf"^{ROOT}: .*$", re.MULTILINE)
OVERRIDES_FILE = "手動分類.md"     # user-owned, inside 政治index/; never overwritten
_OVERRIDE = re.compile(r"^- (?P<pid>[A-Za-z0-9_-]+): (?P<paths>[^|\n]+)", re.MULTILINE)


@dataclass
class PostEntry:
    post_id: str
    title: str
    author: str
    posted_at: str
    url: str
    summary: str = ""
    tags: list[str] = field(default_factory=list)


# ---------- tree ----------

def load_tree(path: str | Path) -> dict[str, str]:
    """Return {node_path: description} in file order."""
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    return {str(k): str(v) for k, v in data.items()}


def valid_nodes(tree: dict[str, str]) -> list[str]:
    """Every listed path plus all of its prefixes, in first-seen order."""
    out: dict[str, None] = {}
    for p in tree:
        parts = p.split("/")
        for i in range(1, len(parts) + 1):
            out["/".join(parts[:i])] = None
    return list(out)


# ---------- notes/政治.md parsing ----------

_HEAD = re.compile(r"^### (?P<title>.+) — @(?P<author>\S+)\s*$", re.MULTILINE)
_URL = re.compile(r"\[Threads 連結\]\((?P<url>[^)\s]+)\)")
_RAW = re.compile(r"原文:\[\[[^#\]]*#@\S+ — (?P<date>[^\]]*)\]\]")
_TAGS = re.compile(r"^標籤:(?P<tags>.*)$", re.MULTILINE)
_POST_ID = re.compile(r"/post/([^/?#]+)")


def parse_notes(text: str) -> list[PostEntry]:
    entries = []
    for block in text.split("\n---\n"):
        head, url = _HEAD.search(block), _URL.search(block)
        if not head or not url:
            continue
        pid = _POST_ID.search(url.group("url"))
        if not pid:
            continue
        raw = _RAW.search(block)
        tags = _TAGS.search(block)
        body = block[head.end():].strip().split("\n\n")
        entries.append(PostEntry(
            post_id=pid.group(1), title=head.group("title").strip(),
            author=head.group("author"), posted_at=raw.group("date").strip() if raw else "",
            url=url.group("url"), summary=body[0].strip() if body else "",
            tags=tags.group("tags").split() if tags else [],
        ))
    return entries


# ---------- classification ----------

def build_classify_prompt(entries: list[PostEntry], tree: dict[str, str]) -> str:
    nodes = "\n".join(f"- {p}: {d}" for p, d in tree.items())
    posts = "\n\n".join(
        f"[{i}] {e.title}\n摘要:{e.summary}\n標籤:{' '.join(e.tags)}"
        for i, e in enumerate(entries, 1)
    )
    return (
        "你是政治資料整理助手。請把每則貼文分到下列樹狀分類的節點。\n"
        "規則:\n"
        "- 每則給 1-3 個節點路徑,選最具體且適合的;同一則若涉及多個面向(例如中國網軍"
        "與兩岸)可給多個。\n"
        "- 若沒有適合的細分類,可用上層路徑(例如「台灣/中央/立法院」)。\n"
        "- 「立法院/法案/...」只用於討論法案本身(立法、修法、審查);個案偵查、起訴、"
        "判決放「行政院/法務」或「中央/司法」。\n"
        "- 與政治、公共事務無關的貼文給「問題分類」。\n"
        "- 路徑必須逐字使用下列清單中的路徑(或其上層)。\n\n"
        f"分類節點:\n{nodes}\n\n貼文:\n{posts}\n\n"
        '只回傳 JSON(不要 markdown 圍欄),格式:{"1": ["路徑", ...], "2": [...], ...}'
    )


def parse_classification(raw: str, entries: list[PostEntry],
                         valid: set[str]) -> dict[str, list[str]]:
    """Map post_id -> valid node paths. Posts with no valid path are omitted (retry later)."""
    data = json.loads(_strip_fence(raw))
    out: dict[str, list[str]] = {}
    for i, e in enumerate(entries, 1):
        paths = data.get(str(i)) or []
        if isinstance(paths, str):
            paths = [paths]
        good = list(dict.fromkeys(p.strip().strip("/") for p in paths
                                  if isinstance(p, str) and p.strip().strip("/") in valid))
        if good:
            out[e.post_id] = good[:3]
    return out


def classify_batch(entries: list[PostEntry], tree: dict[str, str], model: str,
                   client) -> dict[str, list[str]]:
    prompt = build_classify_prompt(entries, tree)
    if llm_tasks.enabled():                     # answered in a Claude Code session, not the API
        text = llm_tasks.ask(prompt, "politics")
    else:
        resp = client.messages.create(model=model, max_tokens=4096,
                                      messages=[{"role": "user", "content": prompt}])
        text = resp.content[0].text
    return parse_classification(text, entries, set(valid_nodes(tree)))


# ---------- manual overrides ----------

def parse_overrides(text: str, valid: set[str]) -> tuple[dict[str, list[str]], list[str]]:
    """Parse '- <post_id>: path, path | optional note' lines. Returns (overrides, bad paths)."""
    out: dict[str, list[str]] = {}
    bad: list[str] = []
    for m in _OVERRIDE.finditer(text):
        paths = [p.strip().strip("/") for p in m.group("paths").split(",") if p.strip()]
        bad += [p for p in paths if p not in valid]
        good = [p for p in paths if p in valid]
        if good:
            out[m.group("pid")] = good
    return out, bad


def load_assignments(state_db: str | Path, index_dir: Path,
                     tree: dict[str, str]) -> dict[str, list[str]]:
    """post_id -> node paths: cached AI results with manual overrides on top."""
    done = Cache(state_db).all()
    path = index_dir / OVERRIDES_FILE
    if path.exists():
        done.update(parse_overrides(path.read_text(encoding="utf-8"),
                                    set(valid_nodes(tree)))[0])
    return done


# ---------- cache ----------

class Cache:
    def __init__(self, path: str | Path):
        self.conn = sqlite3.connect(str(path))
        self.conn.execute(
            "CREATE TABLE IF NOT EXISTS politics_index "
            "(post_id TEXT PRIMARY KEY, paths TEXT NOT NULL)")
        # Tag lines last written to ocr notes, so unchanged notes are never re-read
        # (reading an iCloud-evicted note forces a slow download).
        self.conn.execute(
            "CREATE TABLE IF NOT EXISTS politics_tagged "
            "(post_id TEXT PRIMARY KEY, paths TEXT NOT NULL)")
        self.conn.commit()

    def all(self) -> dict[str, list[str]]:
        return {pid: json.loads(p) for pid, p in
                self.conn.execute("SELECT post_id, paths FROM politics_index")}

    def put_many(self, items: dict[str, list[str]]) -> None:
        self.conn.executemany(
            "INSERT OR REPLACE INTO politics_index (post_id, paths) VALUES (?, ?)",
            [(pid, json.dumps(p, ensure_ascii=False)) for pid, p in items.items()])
        self.conn.commit()

    def tagged(self) -> dict[str, list[str]]:
        return {pid: json.loads(p) for pid, p in
                self.conn.execute("SELECT post_id, paths FROM politics_tagged")}

    def mark_tagged(self, items: dict[str, list[str]]) -> None:
        self.conn.executemany(
            "INSERT OR REPLACE INTO politics_tagged (post_id, paths) VALUES (?, ?)",
            [(pid, json.dumps(p, ensure_ascii=False)) for pid, p in items.items()])
        self.conn.commit()

    def drop_under(self, prefixes: list[str]) -> int:
        """Drop cached posts with any path at or below one of prefixes; return how many."""
        def hit(p: str) -> bool:
            return any(p == x or p.startswith(x + "/") for x in prefixes)
        gone = [pid for pid, paths in self.all().items() if any(hit(p) for p in paths)]
        self.conn.executemany("DELETE FROM politics_index WHERE post_id=?",
                              [(pid,) for pid in gone])
        self.conn.commit()
        return len(gone)

    def clear(self) -> None:
        self.conn.execute("DELETE FROM politics_index")
        self.conn.commit()


# ---------- rendering ----------

def _page_link(path: str, label: str | None = None) -> str:
    target = f"{ROOT}/{ROOT}" if path == "" else f"{ROOT}/{path}"
    return f"[[{target}|{label or path.rsplit('/', 1)[-1] or ROOT}]]"


def _post_line(e: PostEntry, has_ocr: bool, link_prefix: str) -> str:
    target = (f"{link_prefix}ocr/{CATEGORY}/{e.post_id}" if has_ocr
              else f"{link_prefix}raw/{CATEGORY}#@{e.author} — {e.posted_at}")
    title = e.title.replace("|", "／").replace("[", "［").replace("]", "］")
    date = f" · {e.posted_at}" if e.posted_at else ""
    return f"- [[{target}|{title}]] — @{e.author}{date} · [Threads]({e.url})"


def _children(nodes: list[str], parent: str) -> list[str]:
    depth = 0 if parent == "" else parent.count("/") + 1
    pre = "" if parent == "" else parent + "/"
    return [n for n in nodes if n.startswith(pre) and n.count("/") == depth]


def render_pages(tree: dict[str, str], entries: list[PostEntry],
                 assignments: dict[str, list[str]], ocr_ids: set[str],
                 link_prefix: str = "") -> dict[str, str]:
    """Return {relative page path under 政治index/: markdown}."""
    nodes = valid_nodes(tree)
    by_node: dict[str, list[PostEntry]] = {n: [] for n in nodes}
    subtree: dict[str, set[str]] = {n: set() for n in nodes + [""]}
    for e in entries:
        for p in assignments.get(e.post_id, []):
            if p not in by_node:
                continue
            by_node[p].append(e)
            parts = p.split("/")
            for i in range(len(parts) + 1):
                subtree["/".join(parts[:i])].add(e.post_id)

    def tree_lines(parent: str, indent: int) -> list[str]:
        out = []
        for c in _children(nodes, parent):
            out.append(f"{'    ' * indent}- {_page_link(c)} ({len(subtree[c])})")
            out += tree_lines(c, indent + 1)
        return out

    head = f"---\n{GENERATED_MARK}\n---\n"
    unclassified = len(entries) - len(subtree[""])
    pages = {f"{ROOT}.md": "\n".join([
        head, f"# {ROOT}", "",
        f"政治貼文樹狀索引:共 {len(entries)} 則,已分類 {len(subtree[''])} 則"
        + (f",未分類 {unclassified} 則" if unclassified else "") + "。",
        f"每則貼文的 ocr 筆記也帶有 `#{ROOT}/...` 巢狀標籤,可在標籤面板瀏覽。", "",
        *tree_lines("", 0), "",
    ])}

    for n in nodes:
        parts = n.split("/")
        crumbs = [_page_link("")] + [_page_link("/".join(parts[:i]))
                                     for i in range(1, len(parts))] + [parts[-1]]
        lines = [head, f"# {parts[-1]}", "", " / ".join(crumbs), ""]
        if n in tree:
            lines += [f"> {tree[n]}", ""]
        kids = _children(nodes, n)
        if kids:
            lines += ["## 子分類", ""] + [f"- {_page_link(c)} ({len(subtree[c])})"
                                         for c in kids] + [""]
        posts = sorted(by_node[n], key=lambda e: e.posted_at, reverse=True)
        if posts:
            lines += [f"## 貼文 ({len(posts)})", ""]
            lines += [_post_line(e, e.post_id in ocr_ids, link_prefix) for e in posts] + [""]
        lines.append(f"標籤搜尋:`tag:#{ROOT}/{n}`")
        pages[f"{n}.md"] = "\n".join(lines) + "\n"
    return pages


def write_pages(out_dir: Path, pages: dict[str, str]) -> None:
    """Write pages and delete stale generated pages (only ones carrying GENERATED_MARK)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.rglob("*.md"):
        rel = old.relative_to(out_dir).as_posix()
        if rel not in pages and GENERATED_MARK in old.read_text(encoding="utf-8"):
            old.unlink()
    for rel, text in pages.items():
        target = out_dir / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists() or target.read_text(encoding="utf-8") != text:
            target.write_text(text, encoding="utf-8")


def apply_tag_line(note: str, paths: list[str]) -> str:
    """Set (or replace, or remove when paths is empty) the '政治index: #政治index/...' line."""
    line = f"{ROOT}: " + " ".join(f"#{ROOT}/{p}" for p in paths) if paths else ""
    if TAG_LINE.search(note):
        new = TAG_LINE.sub(line, note) if line else TAG_LINE.sub("", note).rstrip("\n") + "\n"
        return new
    return note.rstrip("\n") + f"\n\n{line}\n" if line else note


# ---------- driver ----------

def run(config_path: str, tree_path: str, limit: int | None, rebuild_only: bool,
        reclassify: bool, reclassify_under: list[str] | None = None,
        batch_size: int = 20, workers: int = 4) -> None:
    load_dotenv()
    cfg = load_config(config_path)
    _setup_logging(cfg.logs_dir)
    tree = load_tree(tree_path)
    entries = parse_notes((cfg.notes_dir / f"{CATEGORY}.md").read_text(encoding="utf-8"))
    cache = Cache(cfg.state_db)
    if reclassify:
        cache.clear()
    elif reclassify_under:
        log.info("政治index: dropped %d cached posts under %s for re-sorting.",
                 cache.drop_under(reclassify_under), reclassify_under)
    out_dir = cfg.vault_root / cfg.threads_subdir / ROOT
    overrides_path = out_dir / OVERRIDES_FILE
    overrides, bad = (parse_overrides(overrides_path.read_text(encoding="utf-8"),
                                      set(valid_nodes(tree)))
                      if overrides_path.exists() else ({}, []))
    if bad:
        log.warning("%s: unknown paths ignored: %s", OVERRIDES_FILE, sorted(set(bad)))
    done = cache.all()
    todo = [e for e in entries if e.post_id not in done and e.post_id not in overrides][:limit]
    log.info("政治index: %d posts, %d cached, %d manual, %d to classify.", len(entries),
             len(done), len(overrides), 0 if rebuild_only else len(todo))

    waiting = 0                                     # Claude Code mode: unanswered batches
    if todo and not rebuild_only:
        if llm_tasks.enabled():
            client = None
        else:
            client = keys.anthropic("分類")
        batches = [todo[i:i + batch_size] for i in range(0, len(todo), batch_size)]
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = {pool.submit(classify_batch, b, tree, cfg.ai_model, client): b
                       for b in batches}
            for n, fut in enumerate(as_completed(futures), 1):
                try:
                    got = fut.result()
                except llm_tasks.Pending:
                    waiting += 1
                    continue
                except Exception as e:                  # noqa: BLE001 - retry next run
                    log.warning("batch failed (%s); will retry next run", e)
                    continue
                cache.put_many(got)
                log.info("batch %d/%d: %d/%d classified", n, len(batches), len(got),
                         len(futures[fut]))
        done = cache.all()
    done.update(overrides)                          # manual sorting always wins

    ocr_dir = cfg.ocr_dir / CATEGORY
    ocr_ids = {p.stem for p in ocr_dir.glob("*.md")}
    prefix = f"{cfg.threads_subdir}/" if cfg.threads_subdir else ""
    write_pages(out_dir, render_pages(tree, entries, done, ocr_ids, prefix))

    tagged = 0
    already = cache.tagged()
    for e in entries:
        paths = done.get(e.post_id, [])
        if e.post_id not in ocr_ids or already.get(e.post_id) == paths:
            continue
        note_path = ocr_dir / f"{e.post_id}.md"
        old = note_path.read_text(encoding="utf-8")
        new = apply_tag_line(old, paths)
        if new != old:
            note_path.write_text(new, encoding="utf-8")
            tagged += 1
        cache.mark_tagged({e.post_id: paths})
    if waiting:
        log.info("政治index: %d batch(es) waiting as Claude Code tasks in %s/ — answer them, "
                 "then run this again", waiting, llm_tasks.TASKS_DIR)
    log.info("政治index written to %s; %d ocr notes re-tagged; %d posts unclassified.",
             out_dir, tagged, sum(1 for e in entries if e.post_id not in done))


def main() -> None:
    ap = argparse.ArgumentParser(description="Build the 政治 tree index in the vault.")
    ap.add_argument("--config", default=str(paths.CONFIG))
    ap.add_argument("--tree", default=str(paths.POLITICS_TREE))
    ap.add_argument("--limit", type=int, default=None, help="max posts to classify this run")
    ap.add_argument("--rebuild-only", action="store_true", help="no API calls; regen pages/tags")
    ap.add_argument("--reclassify", action="store_true", help="drop cache and re-sort all")
    ap.add_argument("--reclassify-under", default="",
                    help="comma-separated node paths; re-sort only posts placed under them")
    ap.add_argument("--llm", choices=["api", llm_tasks.CLAUDE_CODE],
                    help="claude-code: write tasks to llm_tasks/ for the Claude Code session "
                         "instead of calling the API (default: $LLM_BACKEND or api)")
    args = ap.parse_args()
    if args.llm:
        llm_tasks.use(args.llm)
    under = [p.strip().strip("/") for p in args.reclassify_under.split(",") if p.strip()]
    run(args.config, args.tree, args.limit, args.rebuild_only, args.reclassify, under)


if __name__ == "__main__":
    main()
