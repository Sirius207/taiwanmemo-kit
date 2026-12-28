"""Extension points: a site adds its own parts without changing the kit.

config.yaml (or an included settings file) lists modules under `extensions:`; each has `register(reg)`, which
adds functions to named hooks:

    def register(reg):
        reg.add("post_store", lambda cfg: MyStore(cfg))            # where post text comes from
        reg.add("web", lambda app, ctx: app.register_blueprint(bp))  # extra pages and APIs on the local server
        reg.add("timeline_tags", lambda cfg, cities: (order, tags))  # extra lanes on city timelines
        reg.add("before_save", fetch_newest)                       # around every save of reports (twmemokit/locks.py)
        reg.add("after_save", pass_on)

The registry is built once per extension list, so a process (or test) that changes settings gets the right one.
"""
from __future__ import annotations
import importlib
from collections import defaultdict

from twmemokit import settings


class Registry:
    def __init__(self) -> None:
        self._hooks: dict[str, list] = defaultdict(list)

    def add(self, hook: str, fn) -> None:
        self._hooks[hook].append(fn)

    def get(self, hook: str) -> list:
        return list(self._hooks.get(hook, ()))


_BUILT: dict[tuple[str, ...], Registry] = {}


def registry() -> Registry:
    names = tuple(settings.extensions())
    if names not in _BUILT:
        reg = Registry()
        for name in names:
            importlib.import_module(name).register(reg)
        _BUILT[names] = reg
    return _BUILT[names]


def hooks(name: str) -> list:
    return registry().get(name)


def first(name: str, default=None):
    """The first extension's function for a hook, or default."""
    got = hooks(name)
    return got[0] if got else default
