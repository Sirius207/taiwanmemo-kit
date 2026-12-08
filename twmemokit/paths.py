"""Where the data lives, so no module works it out from its own location or the current directory.

The data root is the folder that holds config.yaml: $TWMEMOKIT_ROOT if set, else the nearest folder from the
current directory upwards that has a config.yaml, else the current directory. Each file below can be moved in
config.yaml under `paths:` (relative paths are relative to the data root); the defaults are 台灣備忘錄's layout.

    paths:
      timeline: timeline                      # factchecks/, events/, facts.json, rewrites/ …
      people: people.yaml
      sources: timeline_sources.yaml
      hide: tools/facts/public-hide.txt
      redact: tools/facts/public-redact.txt

Point a whole run at a copy of the data with `TWMEMOKIT_ROOT=<folder> uv run python -m twmemokit.<module>`.
"""
from __future__ import annotations
import os
from pathlib import Path

import yaml


def find_root(start: Path | None = None) -> Path:
    env = os.environ.get("TWMEMOKIT_ROOT")
    if env:
        return Path(env).expanduser().resolve()
    here = (start or Path.cwd()).resolve()
    for d in (here, *here.parents):
        if (d / "config.yaml").is_file():
            return d
    return here


ROOT = find_root()
CONFIG = ROOT / "config.yaml"


def _configured() -> dict:
    try:
        data = yaml.safe_load(CONFIG.read_text(encoding="utf-8")) or {}
    except OSError:
        return {}
    return data.get("paths") or {}


_PATHS = _configured()


def resolve(value: str | Path, root: Path = ROOT) -> Path:
    """A path from config.yaml: absolute as given, relative ones under the data root."""
    p = Path(value).expanduser()
    return p if p.is_absolute() else root / p


def path(key: str, default: str) -> Path:
    return resolve(_PATHS.get(key) or default)


TIMELINE = path("timeline", "timeline")
FACTCHECKS = TIMELINE / "factchecks"
EVENTS = TIMELINE / "events"
FACTS = TIMELINE / "facts.json"
REWRITES = TIMELINE / "rewrites"
MERGE_DECISIONS = TIMELINE / "merge-decisions.json"   # pairs the organizer decided are not the same matter (fact_match.py)
LINT_BASELINE = TIMELINE / "lint-baseline.json"     # promoted reminders already there (twmemokit/lint_baseline.py)
PEOPLE = path("people", "people.yaml")
POSTS = path("posts", "posts.jsonl")          # collected posts in the standard format (twmemokit/posts.py)
CLASSES = path("classes", "classes.jsonl")    # each post's regions and sub-topics (twmemokit/classify.py)
SOURCES = path("sources", "timeline_sources.yaml")
POLITICS_TREE = path("politics_tree", "politics_tree.yaml")
PRINCIPLES = path("principles", "docs/factcheck-principles.md")
HIDE = path("hide", "tools/facts/public-hide.txt")
REDACT = path("redact", "tools/facts/public-redact.txt")
PRIVACY_OK = path("privacy_ok", "tools/facts/privacy-ok.txt")
SKIP = path("skip", "tools/facts/skip.txt")
TAKEDOWN_LOG = path("takedown_log", "tools/facts/takedown-log.jsonl")
EXPORTS = path("exports", "exports")
LLM_TASKS = path("llm_tasks", "llm_tasks")
KB = path("kb", "kb")                          # knowledge-base books, one folder each (twmemokit/kb)
QA_HISTORY = path("qa_history", "qa_history.db")   # read by a site's extension, not the kit
ENV_FILE = path("env", ".env")
