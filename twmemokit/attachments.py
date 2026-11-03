"""Layout of attachments/<post_id>/: the post's own images plus an optional screenshot."""
from __future__ import annotations
from pathlib import Path

SCREENSHOT_NAME = "screenshot.jpg"


def post_image_files(post_dir: Path) -> list[Path]:
    """The post's own downloaded images (NN.jpg), sorted; excludes the page screenshot."""
    if not post_dir.exists():
        return []
    return sorted(p for p in post_dir.glob("*.jpg") if p.name != SCREENSHOT_NAME)
