"""Export the timeline as a static site (exports/timeline_site/).

    uv run python -m twmemokit.timeline_export                    # with resized screenshots
    uv run python -m twmemokit.timeline_export --no-screenshots   # links + dates only
"""
from __future__ import annotations
import argparse
import json
import shutil
from pathlib import Path

from twmemokit import paths
from twmemokit.config import load_config
from twmemokit.timeline_serve import STATIC_DIR, timeline_payload

MAX_WIDTH = 1000


def shrink(src: Path, dst: Path) -> None:
    """Copy src to dst, shrinking it to MAX_WIDTH px wide when wider (Pillow; same format)."""
    from PIL import Image
    with Image.open(src) as im:
        if im.width <= MAX_WIDTH:
            shutil.copyfile(src, dst)
            return
        fmt = im.format
        im.resize((MAX_WIDTH, round(im.height * MAX_WIDTH / im.width)), Image.LANCZOS).save(dst, format=fmt)


def export(cfg, attachments_dir: Path, out_dir: Path, screenshots: bool,
           resize=shrink) -> Path:
    if out_dir.exists():
        shutil.rmtree(out_dir)
    shutil.copytree(STATIC_DIR, out_dir)
    shots_dir = out_dir / "shots"

    def shot(pid: str) -> str | None:
        src = attachments_dir / pid / "screenshot.jpg"
        if not screenshots or not src.exists():
            return None
        shots_dir.mkdir(parents=True, exist_ok=True)
        dst = shots_dir / f"{pid}.jpg"
        if not dst.exists():
            resize(src, dst)
        return f"shots/{pid}.jpg"

    payload = timeline_payload(cfg, shot)
    (out_dir / "data").mkdir(parents=True, exist_ok=True)
    (out_dir / "data" / "events.json").write_text(json.dumps(payload, ensure_ascii=False),
                                                  encoding="utf-8")
    return out_dir


def main() -> None:
    ap = argparse.ArgumentParser(description="Export the timeline as a static site.")
    ap.add_argument("--config", default=str(paths.CONFIG))
    ap.add_argument("--out", default=str(paths.EXPORTS / "timeline_site"))
    ap.add_argument("--no-screenshots", action="store_true")
    args = ap.parse_args()
    cfg = load_config(args.config)
    out = export(cfg, cfg.attachments_dir, Path(args.out), not args.no_screenshots)
    print(f"exported to {out}")


if __name__ == "__main__":
    main()
