from __future__ import annotations
import json
import logging
import os
from functools import lru_cache
from pathlib import Path

from twmemokit.attachments import SCREENSHOT_NAME, post_image_files

CACHE_NAME = "ocr.json"
log = logging.getLogger(__name__)


@lru_cache(maxsize=None)
def available() -> bool:
    """macOS Vision is installed (`uv sync --extra ocr-mac` on a Mac). Without it OCR is skipped: images stay out
    of ocr.json, so a later run on a Mac still reads them."""
    try:
        import Vision  # noqa: F401
    except ImportError:
        log.warning("OCR skipped: macOS Vision is not available (install the ocr-mac extra on a Mac)")
        return False
    return True


def _best_revision():
    """Highest VNRecognizeTextRequest revision that this macOS supports (prefer 3, then 2).

    Traditional Chinese is only exposed at accurate level on revision >= 2; the default
    revision only offers Latin languages, so we must request a newer one explicitly.
    """
    import Vision
    try:
        revs = {int(r) for r in Vision.VNRecognizeTextRequest.supportedRevisions()}
    except Exception:                       # noqa: BLE001 - older macOS lacks the class method
        return None
    for r in (3, 2):
        if r in revs:
            return r
    return None


def ocr_image(path: Path, languages: tuple[str, ...] = ("zh-Hant", "en-US")) -> str:
    """Return recognized text from one image via macOS Vision (accurate, newest revision).

    Uses pyobjc's Vision framework directly (not ocrmac) so we can select a request
    revision that supports Traditional Chinese and keep the accurate recognizer.
    """
    import objc
    import Vision
    from Foundation import NSURL

    with objc.autorelease_pool():
        url = NSURL.fileURLWithPath_(str(path))
        req = Vision.VNRecognizeTextRequest.alloc().init()
        req.setRecognitionLevel_(0)                     # 0 = accurate in Vision's enum
        rev = _best_revision()
        if rev is not None:
            req.setRevision_(rev)
        req.setRecognitionLanguages_(list(languages))
        req.setUsesLanguageCorrection_(True)
        handler = Vision.VNImageRequestHandler.alloc().initWithURL_options_(url, None)
        handler.performRequests_error_([req], None)
        results = req.results() or []
        lines = [r.topCandidates_(1)[0].string() for r in results if r.topCandidates_(1)]
    return "\n".join(lines).strip()


def ocr_post_images(post_dir: Path) -> dict[str, str]:
    """OCR the post's own images (see ``post_image_files``), caching results in ocr.json. Idempotent.

    Only images missing from the cache are sent to macOS Vision; the cache is
    rewritten with the merged result. Returns {filename: text} for all images.
    """
    cache_path = post_dir / CACHE_NAME
    cache: dict[str, str] = {}
    if cache_path.exists():
        try:
            cache = json.loads(cache_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            # A truncated/corrupt cache (e.g. crash mid-write) must not halt the batch;
            # treat it as empty and re-OCR, overwriting it with a valid file below.
            cache = {}

    changed = False
    result: dict[str, str] = {}
    for img in post_image_files(post_dir):
        if img.name in cache:
            result[img.name] = cache[img.name]
        elif available():
            text = ocr_image(img)
            cache[img.name] = text
            result[img.name] = text
            changed = True

    if changed:
        # Write atomically (temp file in the same dir + rename) so a crash mid-write
        # can never leave a truncated ocr.json behind.
        tmp_path = post_dir / (CACHE_NAME + ".tmp")
        tmp_path.write_text(
            json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        os.replace(tmp_path, cache_path)
    return result


def ocr_screenshot(post_dir: Path) -> str:
    """OCR the full-post screenshot (cached in ocr.json under its filename); '' if absent.

    Last-resort text source for posts whose caption is empty and that have no images of
    their own: the screenshot shows the whole post, so its text recovers the content."""
    shot = post_dir / SCREENSHOT_NAME
    if not shot.exists():
        return ""
    cache_path = post_dir / CACHE_NAME
    cache: dict[str, str] = {}
    if cache_path.exists():
        try:
            cache = json.loads(cache_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            cache = {}
    if SCREENSHOT_NAME not in cache:
        if not available():
            return ""
        cache[SCREENSHOT_NAME] = ocr_image(shot)
        tmp_path = post_dir / (CACHE_NAME + ".tmp")
        tmp_path.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp_path, cache_path)
    return cache[SCREENSHOT_NAME]


def read_cached_ocr(post_dir: Path) -> str:
    """Return the concatenated OCR text from post_dir/ocr.json, or '' if none."""
    cache_path = post_dir / CACHE_NAME
    if not cache_path.exists():
        return ""
    try:
        cache = json.loads(cache_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return ""
    return "\n".join(v for v in cache.values() if v)
