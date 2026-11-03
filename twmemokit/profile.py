"""The profile: what makes the kit fit one country's public affairs (source tiers, wording rules, places, the
election date, outlet names). v0.1 ships one, taiwan_politics (twmemokit/profiles/taiwan_politics/).

config.yaml `profile:` names a built-in profile or a folder with the same files (copy one and edit it).
`profile_overrides:` names a folder whose files add to the profile's: YAML files key by key (a site's own aliases), and a
principles.md there is appended to the profile's principles as the site's own rules.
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


def principles() -> str:
    """The fact-check and writing principles: a site's own complete file (config.yaml paths.principles) when it has
    one, else the profile's principles.md followed by the site's additions (principles.md in profile_overrides)."""
    if paths.PRINCIPLES.exists():
        return paths.PRINCIPLES.read_text(encoding="utf-8")
    text = (folder() / "principles.md").read_text(encoding="utf-8")
    over = settings.profile_overrides()
    if over and (over / "principles.md").is_file():
        text = text.rstrip() + "\n\n" + (over / "principles.md").read_text(encoding="utf-8")
    return text
