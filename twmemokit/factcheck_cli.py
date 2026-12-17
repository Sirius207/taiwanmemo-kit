"""Fact-check from a Claude Code session instead of the API (runs on the user's Claude subscription, no per-token API bill): Claude Code does
the searching and reading with its own tools; this CLI hands it the material and saves the result
through the same code as the API check (twmemokit/factcheck.finalize).

    uv run python -m twmemokit.factcheck_cli pending --view 台灣/中央/立法院/法案   # events not checked yet
    uv run python -m twmemokit.factcheck_cli rules                                # principles + output spec
    uv run python -m twmemokit.factcheck_cli prepare <post_id> [<post_id> ...]    # the posts to check
    uv run python -m twmemokit.factcheck_cli save <report.json>                   # validate + save (under the save lock);
                                                                                  # refused while lint_report finds a problem,
                                                                                  # reminders (warn_report) printed after

API mode (needs ANTHROPIC_API_KEY; costs money, so it shows an estimate and asks first):

    uv run python -m twmemokit.factcheck_cli check --view <path> [--max-events 10] [--yes]
"""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path

from twmemokit import keys, paths
from twmemokit import factcheck as fc
from twmemokit.attachments import SCREENSHOT_NAME, post_image_files
from twmemokit.config import load_config
from twmemokit.locks import save_lock
from twmemokit.posts import open_store

VIA = "claude-code"
MODEL = "claude-code (claude-opus-5-5)"


def fc_post_images(post_dir: Path) -> list[Path]:
    """The post's own images, or its page screenshot when no image was downloaded."""
    shot = post_dir / SCREENSHOT_NAME
    return post_image_files(post_dir) or ([shot] if shot.exists() else [])


def pending_events(cfg, view: str, root: Path = fc.FACTCHECK_DIR) -> list[dict]:
    """Events of the view whose posts are not all covered by a saved report."""
    from twmemokit.timeline_serve import timeline_payload
    tl = timeline_payload(cfg, lambda pid: None)["timelines"].get(view)
    if tl is None:
        raise SystemExit(f"no timeline {view!r}")
    done = fc.summaries(root)
    return [{"event_id": e["id"], "title": e["title"], "date": e["date"],
             "is_roundup": e["is_roundup"], "post_ids": [p["post_id"] for p in e["posts"]]}
            for e in tl["events"] if not all(p["post_id"] in done for p in e["posts"])]


def rules() -> str:
    return "\n\n".join([fc.system_prompt(), fc.FETCH_NOTE, fc.IMAGE_NOTE, SAVE_SPEC])


SAVE_SPEC = """---
存檔:把上面 OUTPUT_SPEC 的 JSON 物件再加上這幾個欄位,寫成檔案後執行
`uv run python -m twmemokit.factcheck_cli save <檔案>`:
 "post_ids": [這次查核的所有貼文 id],
 "event_title": "時間軸事件標題",
 "searches": ["實際搜尋過的關鍵字"],
 "fetches": [{"url": "打開過的網址", "ok": true, "error": null}],
 "images_checked": 看過的圖片張數"""


def prepare(cfg, post_ids: list[str], root: Path = fc.FACTCHECK_DIR) -> str:
    store = open_store(cfg)
    blocks = []
    for i, pid in enumerate(post_ids, 1):
        r = store.get(pid)
        if r is None:
            blocks.append(f"### 貼文 {i}(post_id: {pid})\n(索引裡找不到)")
            continue
        imgs = fc_post_images(cfg.attachments_dir / pid)
        note = ("(OCR 已足夠,圖片可不看)" if len(r.ocr_text or "") >= fc.OCR_ENOUGH
                else "(只有頁面截圖,貼文圖片未下載:請用 Read 看截圖)" if imgs and imgs[0].name == SCREENSHOT_NAME
                else "")
        blocks.append(fc._post_block(i, {"post_id": pid, "author": r.username,
                                         "posted_at": r.posted_at, "url": r.url,
                                         "caption": r.caption, "ocr": r.ocr_text})
                      + "\n圖片檔:" + ("\n".join(str(p) for p in imgs) + note if imgs else "(無)"))
    policies = fc.load_policies(root)
    lib = "\n".join(f"- {k}|{p.get('name', '')}|{p.get('status', '')}(截至 {p.get('status_as_of', '?')})"
                    for k, p in sorted(policies.items())) or "(空)"
    return "\n\n".join(blocks) + f"\n\n政策庫:\n{lib}"


DEFAULT_EVENT_USD = 0.4          # per event, until costs.jsonl has runs to average


def event_cost(root: Path = fc.FACTCHECK_DIR) -> float:
    """Average US$ per checked event from costs.jsonl (successful API runs), else DEFAULT_EVENT_USD."""
    p = root / fc.COSTS_FILE
    runs = [json.loads(ln) for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()] if p.exists() else []
    paid = [r["cost_usd"] for r in runs if r.get("status") != "failed" and (r.get("cost_usd") or 0) > 0]
    return sum(paid) / len(paid) if paid else DEFAULT_EVENT_USD


def api_posts(cfg, post_ids: list[str]) -> list[dict]:
    """The posts as run_check takes them (text, OCR, image files)."""
    store = open_store(cfg)
    return [{"post_id": r.post_id, "author": r.username, "posted_at": r.posted_at, "url": r.url,
             "caption": r.caption, "ocr": r.ocr_text, "images": fc_post_images(cfg.attachments_dir / r.post_id)}
            for pid in dict.fromkeys(post_ids) if (r := store.get(pid)) is not None]


def check(cfg, view: str, max_events: int, yes: bool, root: Path = fc.FACTCHECK_DIR) -> int:
    """API mode: check up to max_events unchecked events of the view, after showing the estimated cost."""
    evs = pending_events(cfg, view, root)
    todo = evs[:max_events]
    if not todo:
        print("沒有待查核的事件")
        return 0
    client = keys.anthropic("查核（API mode）")
    each = event_cost(root)
    if not keys.confirm(f"用 API 查核 {len(todo)} 個事件（共 {len(evs)} 個待查），預估約 US${each * len(todo):.2f}"
                        f"（每個約 US${each:.2f}），繼續？", yes):
        return 0
    done = 0
    for e in todo:
        posts = api_posts(cfg, e["post_ids"])
        if not posts:
            print(f"{e['event_id']}: 索引裡找不到這些貼文，跳過")
            continue
        r = fc.run_check(posts, client=client, root=root, event={"title": e["title"], "summary": ""})
        done += 1
        print(f"{e['event_id']} → {r['report_id']}: {r['verdict_tag']} | {r['summary']}", flush=True)
    return done


def _lint_or_stop(report: dict) -> None:
    """The same rules as lint_text and the public export, on the report about to be saved: fix the file, save again."""
    from twmemokit.facts_lint import lint_report
    from twmemokit.report_io import LintRefused, new_page_issues, promoted_report, refuse_duplicates
    rid = report.get("report_id") or ""
    old = paths.FACTCHECKS / f"{rid}.json"          # a re-check of the same posts: what is on the page already is old
    before = json.loads(old.read_text(encoding="utf-8")) if rid and old.exists() else None
    if bad := lint_report(report) + promoted_report(report) + new_page_issues(rid, before, report):
        raise SystemExit("not saved — fix these first (principles §6.4):\n" +
                         "\n".join(f"  [{rule}] {field}：{text[:80]}" for field, rule, text in bad))
    try:
        refuse_duplicates(report)
    except LintRefused as err:
        raise SystemExit(f"not saved — {err}") from err


def save(cfg, path: Path, root: Path = fc.FACTCHECK_DIR) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    pids = data.get("post_ids")
    if not isinstance(pids, list) or not pids:
        raise SystemExit("post_ids missing")
    tag = data.get("verdict_tag")
    if tag not in fc.VERDICT_TAGS:       # the API path falls back to 無法確認; here the file can be fixed
        raise SystemExit(f"verdict_tag {tag!r} is not a main tag; use one of: {'、'.join(fc.VERDICT_TAGS)}")
    store = open_store(cfg)
    posts = []
    for pid in pids:
        r = store.get(pid)
        if r is None:
            raise SystemExit(f"post {pid} not in the index")
        posts.append({"post_id": pid, "url": r.url, "author": r.username, "posted_at": r.posted_at})
    fetches = [f if isinstance(f, dict) else {"url": f, "ok": True, "error": None}
               for f in data.get("fetches") or []]
    return fc.finalize(data, posts, str(data.get("event_title") or ""), MODEL, root,
                       searches=list(data.get("searches") or []), fetches=fetches,
                       n_images=int(data.get("images_checked") or 0),
                       usage={"cost_usd": 0}, effort=None, via=VIA, before_save=_lint_or_stop)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default=str(paths.CONFIG))
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("pending"); p.add_argument("--view", required=True)
    sub.add_parser("rules")
    p = sub.add_parser("prepare"); p.add_argument("post_ids", nargs="+")
    p = sub.add_parser("save"); p.add_argument("file", type=Path)
    p = sub.add_parser("check"); p.add_argument("--view", required=True)
    p.add_argument("--max-events", type=int, default=10); p.add_argument("--yes", action="store_true")
    args = ap.parse_args(argv)
    cfg = load_config(args.config)
    if args.cmd == "pending":
        evs = pending_events(cfg, args.view)
        print(json.dumps(evs, ensure_ascii=False, indent=1))
        print(f"{len(evs)} events left", file=sys.stderr)
    elif args.cmd == "rules":
        print(rules())
    elif args.cmd == "prepare":
        print(prepare(cfg, args.post_ids))
    elif args.cmd == "check":
        check(cfg, args.view, args.max_events, args.yes)
    else:
        with save_lock():                # other sessions and the report tools share policies.json
            r = save(cfg, args.file)
        print(f"saved {r['report_id']}: {r['verdict_tag']} | {r['summary']}")
        from twmemokit.report_io import remind
        if remind(r["report_id"], None, r):
            print("上面的提醒逐條看（原則 §6.4）；要改用 report_edit 等工具")


if __name__ == "__main__":
    main()
