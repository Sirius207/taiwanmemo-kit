"""Sort collected posts into regions and sub-topics (D27), so they can be grouped into region timelines.

    uv run python -m twmemokit.classify --llm claude-code     # prompts go to llm_tasks/; answer them, run again
    uv run python -m twmemokit.classify                       # API mode (ANTHROPIC_API_KEY)

Each post gets a short title, a one-line summary and 0–3 places [region, sub-topic] from the profile's taxonomy.yaml;
a post that is not about public affairs gets none. Results go to classes.jsonl (paths.CLASSES), one post per line;
a later line for the same post replaces an earlier one, so a person can correct a post by appending a line.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path

from twmemokit import keys, llm_tasks, paths, taxonomy
from twmemokit.config import load_config
from twmemokit.enrich import _strip_fence
from twmemokit.posts import open_store
from twmemokit.terminology import TERMS
from twmemokit.topics import TOPICS, group, normalize

MODEL = "claude-haiku-4-5-20251001"
BATCH = 20
TEXT_CHARS = 1200


def load(path: Path | None = None) -> dict[str, dict]:
    """{post_id: {title, summary, paths}}: the latest line per post."""
    path = Path(path or paths.CLASSES)
    out: dict[str, dict] = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                d = json.loads(line)
                out[d["post_id"]] = d
    return out


def taxonomy_text() -> str:
    regions = "、".join(taxonomy.regions())
    topics = "\n".join(f"- {g}：" + "；".join(f"{k}（{v}）" for k, v in ts.items()) for g, ts in TOPICS.items())
    return f"地區：{regions}\n子分類（依地區所屬的組：兩岸、中國、國際各自一組，其餘地區都用「台灣」組）：\n{topics}"


def build_prompt(posts) -> str:
    body = "\n\n".join(f"[{i}] 作者 {p.username}，{p.posted_at}\n{(p.caption + chr(10) + p.ocr_text).strip()[:TEXT_CHARS]}"
                       for i, p in enumerate(posts, 1))
    return (
        "你是公共事務資料整理助手。請替每則貼文寫一個 20 字內的標題、一句話摘要（只寫貼文說了什麼，不判斷真假），"
        "並分到下列的地區與子分類。\n規則：\n"
        "- 依貼文談的事判斷地區：中央政府與立法院是「中央」，全國性議題是「全國」，地方事務寫縣市。\n"
        "- 每則給 1–3 組 [地區, 子分類]；子分類要用該地區所屬組的名稱，逐字照抄。\n"
        "- 與政治、公共事務無關的貼文，places 給空清單。\n"
        f"- {TERMS}\n\n{taxonomy_text()}\n\n貼文：\n{body}\n\n"
        '只回傳 JSON（不要 markdown 圍欄）：{"1": {"title": "…", "summary": "…", "places": [["地區", "子分類"]]}, "2": …}'
    )


def place_paths(places) -> list[str]:
    """Valid [region, topic] pairs as timeline paths (<region id>/<topic>); others dropped."""
    valid = set(taxonomy.regions())
    out = []
    for pl in places or []:
        if not (isinstance(pl, list) and len(pl) == 2 and pl[0] in valid):
            continue
        region, topic = normalize(pl[0], pl[1])
        if topic and topic in TOPICS.get(group(region), {}):
            out.append(f"{taxonomy.region_id(region)}/{topic}")
    return list(dict.fromkeys(out))[:3]


def parse(raw: str, posts) -> list[dict]:
    data = json.loads(_strip_fence(raw))
    out = []
    for i, p in enumerate(posts, 1):
        d = data.get(str(i)) or {}
        out.append({"post_id": p.post_id, "title": str(d.get("title") or "")[:40],
                    "summary": str(d.get("summary") or ""), "paths": place_paths(d.get("places"))})
    return out


def classify_batch(posts, client=None, model: str = MODEL) -> list[dict]:
    prompt = build_prompt(posts)
    if llm_tasks.enabled():
        text = llm_tasks.ask(prompt, "classify")
    else:
        resp = client.messages.create(model=model, max_tokens=4096, messages=[{"role": "user", "content": prompt}])
        text = resp.content[0].text
    return parse(text, posts)


def run(cfg=None, limit: int | None = None) -> tuple[int, int]:
    """Classify posts that have no line in classes.jsonl yet. Returns (classified now, waiting for Claude Code)."""
    done = load()
    todo = [p for p in open_store(cfg).all_records() if p.post_id not in done and (p.caption or p.ocr_text)][:limit]   # 待補內文 waits
    client = None if llm_tasks.enabled() or not todo else keys.anthropic("分類")
    paths.CLASSES.parent.mkdir(parents=True, exist_ok=True)
    n, waiting = 0, 0
    for i in range(0, len(todo), BATCH):
        batch = todo[i:i + BATCH]
        try:
            rows = classify_batch(batch, client)
        except llm_tasks.Pending as e:
            waiting += len(e.ids)
            continue
        with paths.CLASSES.open("a", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        n += len(rows)
    return n, waiting


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="Sort collected posts into regions and sub-topics.")
    ap.add_argument("--config", default=str(paths.CONFIG))
    ap.add_argument("--limit", type=int)
    ap.add_argument("--llm", choices=["api", llm_tasks.CLAUDE_CODE])
    args = ap.parse_args(argv)
    if args.llm:
        llm_tasks.use(args.llm)
    cfg = load_config(args.config) if Path(args.config).exists() else None
    n, waiting = run(cfg, args.limit)
    print(f"classified {n} post(s)" + (f"; {waiting} Claude Code task(s) waiting in {llm_tasks.TASKS_DIR}/ — answer, then run again"
                                      if waiting else ""))


if __name__ == "__main__":
    main()
