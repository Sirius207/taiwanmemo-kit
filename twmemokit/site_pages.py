"""The facts site's files: the kit's pages (static/facts/), with a site's own pages on top.

`site.static_overrides` in config.yaml names a folder; a file there replaces the kit's file of the same name
(台灣備忘錄 keeps its index.html, about, terms, privacy … in site-pages/). HTML pages may use `{{title}}`,
`{{url}}` and `{{contact}}`, filled from the `site:` settings. The export and the local server both read
the pages through here, so they always show the same thing.
"""
from __future__ import annotations
import html
import json
import re
from pathlib import Path

from twmemokit import settings

KIT_DIR = Path(__file__).resolve().parent / "static" / "facts"
NOT_PUBLISHED = (".tmpl", ".yaml", ".yml", ".md")       # templates and settings that live beside the pages


def files() -> dict[str, Path]:
    """{name: file} for every top-level file of the site: the kit's, replaced by the override folder's."""
    out = {f.name: f for f in KIT_DIR.iterdir() if f.is_file()}
    over = settings.static_overrides()
    if over and over.is_dir():
        out.update({f.name: f for f in over.iterdir()
                    if f.is_file() and not f.name.startswith(".") and not f.name.endswith(NOT_PUBLISHED)})
    return out


MODES = ("personal", "public")
# blocks a page keeps per mode; "internal" is the local server's own page (personal text plus a site's internal parts)
_MODE_BLOCK = re.compile(r"<!--(personal|public|internal)-->(.*?)<!--/\1-->\n?", re.S)
_KEEP = {"personal": {"personal"}, "public": {"public"}, "internal": {"personal", "internal"}}


def render(path: Path, mode: str = "public") -> bytes:
    """The file's bytes; HTML pages get the site settings filled in and keep only this mode's
    <!--personal-->…<!--/personal--> / <!--public-->…<!--/public--> blocks (facts_export --mode)."""
    if path.suffix != ".html":
        return path.read_bytes()
    s = settings.site()
    text = _MODE_BLOCK.sub(lambda m: m[2] + ("\n" if m[0].endswith("\n") else "") if m[1] in _KEEP[mode] else "",
                           path.read_text(encoding="utf-8"))
    for key in ("title", "url", "contact"):
        text = text.replace("{{" + key + "}}", html.escape(str(s.get(key) or "")))
    return text.encode("utf-8")


def site_js(review: bool = False) -> str:
    """data/site.js: what facts.js needs to know about the site (never secrets)."""
    s = settings.site()
    cfg = {"review": review, "title": s["title"], "url": s["url"], "report_form_url": s["report_form_url"],
           "review_form": s["review_form"], "hit_counter": bool(s["hit_counter"])}
    if s["card_label"]:                       # the kit's public cards say what they are (台灣備忘錄 has its own marks)
        cfg["card_label"] = s["card_label"]
    return f"window.FACTS_SITE = {json.dumps(cfg, ensure_ascii=False)};\n"


def template(name: str) -> Path | None:
    """A text template the site keeps beside its pages (e.g. llms.txt.tmpl), or None."""
    over = settings.static_overrides()
    f = over / name if over else None
    return f if f and f.is_file() else None


def write_all(out_dir: Path, mode: str = "public") -> None:
    """Every page for an export; a site's *.internal.* files (its internal page's own scripts) stay out."""
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, f in files().items():
        if ".internal." in name:
            continue
        (out_dir / name).write_bytes(render(f, mode))
