"""Bring posts into the memo in the standard format (posts.jsonl).

    uv run python -m twmemokit.importers jsonl my-posts.jsonl
    uv run python -m twmemokit.importers csv saved.csv --map url=連結 text=內文 created_at=日期 author=帳號
    uv run python -m twmemokit.importers links urls.txt          # url only: recorded as 待補內文

Importers never call a model or the network (OCR of images runs locally with macOS Vision when installed). A post already in posts.jsonl (same post id) is kept, unless the new
copy has text and the old one had none (a link filled in later). Images listed in `images` (relative to the
imported file) are copied to <attachments>/<post id>/ so OCR and fact-checks can see them.
Fields (§4.1.1): url, author, text, created_at are required (links: url only); post_id, author_name, category,
images, image_text, source are optional.
"""
from __future__ import annotations
import argparse
import csv
import json
import shutil
from pathlib import Path

from twmemokit import paths
from twmemokit.urls import post_id_from_url

REQUIRED = ("url", "author", "text", "created_at")
FIELDS = REQUIRED + ("post_id", "author_name", "category", "images", "image_text", "source")
NO_TEXT = "待補內文"


def normalize(d: dict, base: Path | None = None) -> dict:
    """One post in the standard format; raises ValueError naming what is missing."""
    post = {k: d[k] for k in FIELDS if d.get(k) not in (None, "")}
    if not post.get("url"):
        raise ValueError("url missing")
    post.setdefault("post_id", post_id_from_url(post["url"]))
    if not post.get("text"):
        post["status"] = NO_TEXT                       # kept out of fact-checks until someone pastes the text
    missing = [k for k in REQUIRED if k != "text" and not post.get(k)]
    if missing and post.get("status") != NO_TEXT:
        raise ValueError(f"{', '.join(missing)} missing")
    if isinstance(post.get("images"), str):
        post["images"] = [p for p in post["images"].split(";") if p]
    if base is not None:
        post["_base"] = str(base)
    return post


def _copy_images(post: dict, attachments: Path) -> None:
    base = Path(post.pop("_base", "."))
    out = []
    for i, rel in enumerate(post.get("images") or [], 1):
        src = (base / rel).resolve()
        if not src.is_file():
            continue
        dst = attachments / post["post_id"] / f"{i:02d}{src.suffix.lower()}"
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
        out.append(str(dst.relative_to(attachments)))
    if out:
        post["images"] = out


def _ocr(post: dict, attachments: Path) -> None:
    """Image text for a post that has images but no image_text, when macOS Vision is installed (else skipped)."""
    if post.get("image_text") or not post.get("images"):
        return
    from twmemokit import ocr
    if not ocr.available():
        return
    texts = ocr.ocr_post_images(attachments / post["post_id"])
    if text := "\n".join(t for t in texts.values() if t).strip():
        post["image_text"] = text


def save(posts: list[dict], attachments: Path, store: Path | None = None) -> tuple[int, int]:
    """Merge into posts.jsonl (images copied, and read with OCR when Vision is installed). Returns (added, updated)."""
    store = Path(store or paths.POSTS)
    have: dict[str, dict] = {}
    if store.exists():
        for line in store.read_text(encoding="utf-8").splitlines():
            if line.strip():
                d = json.loads(line)
                have[d["post_id"]] = d
    added = updated = 0
    for p in posts:
        _copy_images(p, attachments)
        old = have.get(p["post_id"])
        if old is None or (old.get("status") == NO_TEXT and p.get("text")):
            _ocr(p, attachments)
        if old is None:
            added += 1
        elif old.get("status") == NO_TEXT and p.get("text"):
            updated += 1
        else:
            continue
        have[p["post_id"]] = p
    store.parent.mkdir(parents=True, exist_ok=True)
    store.write_text("".join(json.dumps(d, ensure_ascii=False) + "\n" for d in have.values()), encoding="utf-8")
    return added, updated


def read_jsonl(path: Path) -> list[dict]:
    return [normalize(json.loads(ln), path.parent) for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]


def read_csv(path: Path, mapping: dict[str, str]) -> list[dict]:
    """mapping: standard field -> CSV column name (unmapped fields use their own name as the column)."""
    with open(path, encoding="utf-8-sig", newline="") as f:
        return [normalize({k: row.get(mapping.get(k, k)) for k in FIELDS}, path.parent) for row in csv.DictReader(f)]


def read_links(path: Path) -> list[dict]:
    return [normalize({"url": ln.strip()}) for ln in path.read_text(encoding="utf-8").splitlines()
            if ln.strip().startswith("http")]


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="Import posts into posts.jsonl.")
    ap.add_argument("kind", choices=["jsonl", "csv", "links"])
    ap.add_argument("file", type=Path)
    ap.add_argument("--map", nargs="*", default=[], help="csv: field=column pairs")
    args = ap.parse_args(argv)
    if args.kind == "jsonl":
        posts = read_jsonl(args.file)
    elif args.kind == "csv":
        posts = read_csv(args.file, dict(m.split("=", 1) for m in args.map))
    else:
        posts = read_links(args.file)
    from twmemokit.config import load_config
    attachments = load_config().attachments_dir if paths.CONFIG.exists() else paths.ROOT / "attachments"
    added, updated = save(posts, attachments)
    waiting = sum(1 for p in posts if p.get("status") == NO_TEXT)
    print(f"{added} added, {updated} filled in, {len(posts) - added - updated} already there"
          + (f"; {waiting} without text (待補內文: paste the text into a jsonl line and import it again)" if waiting else ""))


if __name__ == "__main__":
    main()
