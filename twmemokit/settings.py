"""Site and risk settings from config.yaml (the `site:` and `risk:` sections).

config.yaml may name other YAML files under `include:` (relative to the data root); their sections are merged
under config.yaml's own, one level deep. A site keeps its settings in a tracked file that way, while
config.yaml itself (paths, vault, keys) stays out of git.

    include: [site-pages/settings.yaml]
    extensions: []               # modules with register(reg) that add a site's own parts (twmemokit/ext.py)
    profile: taiwan_politics     # source tiers, wording rules, places … (twmemokit/profile.py)
    profile_overrides: ""        # a folder of files that add to the profile's (e.g. your own taxonomy aliases)
    site:
      title: 我的備忘錄          # page title, footer, llms.txt
      url: ""                    # public address with a trailing slash; empty = links stay relative
      contact: ""                # email shown on the pages; empty = no contact line
      report_form_url: ""        # 回報錯誤 form (hidden fields id, text, url, ver); empty = no link
      static_overrides: ""       # folder whose files replace the kit's pages (index.html, about.html …)
      third_party: []            # extra origins the pages may load from (CSP), e.g. a form provider
      hit_counter: false         # public pages send /hit beacons (needs a server function)
      card_label: 個人整理・AI 初稿・未經審核   # on every public card; empty = none
      allowed_urls: ""           # file of Threads/Instagram URLs the public export may contain (one per line)
      show_sensitivity: false    # personal export keeps the 敏感度 scores in its data (D18)
    risk:
      incumbents: []             # people running for re-election (sensitivity: 2026 參選人)
    archive:
      submit: false              # ask archive.org to capture sources without a copy (default: only look them up)
    crosscheck:                  # optional second / third model (keys in .env; twmemokit/tools/crosscheck.py)
      server: http://127.0.0.1:5001
      gemini: {model: gemini-3.8-flash, label: Gemini 3.8 Flash, price: [0.75, 3.75], batch_price: [0.375, 1.875]}
      gpt: {model: gpt-6-sol, label: GPT-6 Sol, batch_price: [1.00, 5.00]}      # US$ per million tokens in / out
"""
from __future__ import annotations
from functools import lru_cache
from pathlib import Path

import yaml

from twmemokit import paths

SITE_DEFAULTS = {"title": "我的備忘錄", "url": "", "contact": "", "report_form_url": "", "review_form": "",
                 "static_overrides": "", "third_party": [], "hit_counter": False,
                 "card_label": "個人整理・AI 初稿・未經審核", "allowed_urls": "", "show_sensitivity": False}
RISK_DEFAULTS = {"incumbents": []}
ARCHIVE_DEFAULTS = {"submit": False}
CROSSCHECK_DEFAULTS = {
    "server": "http://127.0.0.1:5001",
    "gemini": {"model": "gemini-3.8-flash", "label": "Gemini 3.8 Flash", "price": [0.75, 3.75], "batch_price": [0.375, 1.875]},
    "gpt": {"model": "gpt-6-sol", "label": "GPT-6 Sol", "batch_price": [1.00, 5.00]},
}


def _read(path: Path) -> dict:
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except OSError:
        return {}


def load(config: Path | None = None) -> dict:
    """config.yaml with its `include:` files merged in (config.yaml wins, section by section)."""
    config = Path(config) if config else paths.CONFIG
    data = _read(config)
    inc = data.get("include") or []
    merged: dict = {}
    for name in [inc] if isinstance(inc, str) else inc:
        for k, v in _read(paths.resolve(name, config.resolve().parent)).items():
            merged[k] = {**merged.get(k, {}), **v} if isinstance(v, dict) else v
    for k, v in data.items():
        merged[k] = {**merged.get(k, {}), **v} if isinstance(v, dict) and isinstance(merged.get(k), dict) else v
    return merged


@lru_cache(maxsize=None)
def _cached() -> dict:
    return load()


def site() -> dict:
    return {**SITE_DEFAULTS, **(_cached().get("site") or {})}


def risk() -> dict:
    return {**RISK_DEFAULTS, **(_cached().get("risk") or {})}


def crosscheck(model: str | None = None) -> dict:
    """The cross-check settings, or one model's ({model, label, price, batch_price})."""
    got = _cached().get("crosscheck") or {}
    merged = {**CROSSCHECK_DEFAULTS, **{k: v for k, v in got.items() if k == "server"}}
    for m in ("gemini", "gpt"):
        merged[m] = {**CROSSCHECK_DEFAULTS[m], **(got.get(m) or {})}
    return merged[model] if model else merged


def archive() -> dict:
    """archive.submit: ask archive.org to capture sources that have no copy (off by default; D25)."""
    return {**ARCHIVE_DEFAULTS, **(_cached().get("archive") or {})}


def profile_name() -> str:
    """config.yaml `profile:` (twmemokit/profile.py); empty = the default profile."""
    return str(_cached().get("profile") or "")


def profile_overrides() -> Path | None:
    """A folder whose files add to the profile's (twmemokit/profile.py), or None."""
    d = _cached().get("profile_overrides")
    return paths.resolve(d) if d else None


def extensions() -> list[str]:
    """Modules that add a site's own parts (twmemokit/ext.py)."""
    return list(_cached().get("extensions") or [])


def static_overrides() -> Path | None:
    """The folder whose files replace the kit's pages, or None."""
    d = site()["static_overrides"]
    return paths.resolve(d) if d else None
