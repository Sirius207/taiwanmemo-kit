"""The profile: what makes the kit fit one country's public affairs (source tiers, wording rules, places, the
election date, outlet names). v0.1 ships one, taiwan_politics (twmemokit/profiles/taiwan_politics/).

config.yaml `profile:` names a built-in profile or a folder with the same files (copy one and edit it).
`profile_overrides:` names a folder whose files add to the profile's, key by key (台灣備忘錄: its 政治樹 aliases).
"""
from __future__ import annotations
from functools import lru_cache
from pathlib import Path

import yaml

from twmemokit import paths, settings

BUILT_IN = Path(__file__).resolve().parent / "profiles"
DEFAULT = "taiwan_politics"


def folder() -> Path:
    name = settings.profile_name() or DEFAULT
    built_in = BUILT_IN / name
    return built_in if built_in.is_dir() else paths.resolve(name)


@lru_cache(maxsize=None)
def _load(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def _merge(base, extra):
    if isinstance(base, dict) and isinstance(extra, dict):
        return {**base, **{k: _merge(base.get(k), v) for k, v in extra.items()}}
    return extra if extra is not None else base


def data(name: str) -> dict:
    """One profile file (sources, terms, lint, taxonomy …) as a dict, with the site's overrides merged in."""
    out = _load(folder() / f"{name}.yaml")
    over = settings.profile_overrides()
    if over and (over / f"{name}.yaml").is_file():
        out = _merge(out, _load(over / f"{name}.yaml"))
    return out
