"""Claude Code mode: model calls become task files answered in a Claude Code session (no API).

With LLM_BACKEND=claude-code (or a script's --llm claude-code), each prompt is written to
llm_tasks/<id>.prompt.md and the call raises Pending. The session reads the prompt, writes the
reply to llm_tasks/<id>.response.md, and the script is run again: the same prompt (same id,
a hash of the prompt) now returns that reply. Multi-step jobs (assign new posts, then group,
then merge) take a few rounds. Answered tasks can be archived with `archive()`.

    uv run python -m twmemokit.llm_tasks status      # pending / answered counts
    uv run python -m twmemokit.llm_tasks list        # pending prompt files
    uv run python -m twmemokit.llm_tasks archive     # move answered tasks to llm_tasks/done/
"""
from __future__ import annotations
import hashlib
import os
import sys
from pathlib import Path

from twmemokit import paths

TASKS_DIR = paths.LLM_TASKS
ENV = "LLM_BACKEND"
CLAUDE_CODE = "claude-code"


class Pending(Exception):
    """The prompt is waiting for an answer from the Claude Code session."""

    def __init__(self, ids: list[str]):
        self.ids = list(dict.fromkeys(ids))
        super().__init__(f"{len(self.ids)} task(s) waiting in {TASKS_DIR}/")


def enabled() -> bool:
    return os.environ.get(ENV, "api") == CLAUDE_CODE


def use(backend: str) -> None:
    """Pick the backend for this process ("api" or "claude-code")."""
    os.environ[ENV] = backend


def task_id(prompt: str) -> str:
    return hashlib.sha1(prompt.encode("utf-8")).hexdigest()[:16]


def ask(prompt: str, kind: str, tasks_dir: Path = TASKS_DIR) -> str:
    """The session's reply to this prompt; raises Pending (after writing the prompt) if none."""
    tid = task_id(prompt)
    response = tasks_dir / f"{tid}.response.md"
    if response.exists():
        return response.read_text(encoding="utf-8")
    tasks_dir.mkdir(parents=True, exist_ok=True)
    prompt_file = tasks_dir / f"{tid}.prompt.md"
    if not prompt_file.exists():
        prompt_file.write_text(f"<!-- kind: {kind} | reply in {tid}.response.md -->\n{prompt}",
                               encoding="utf-8")
    raise Pending([tid])


def pending(tasks_dir: Path = TASKS_DIR) -> list[Path]:
    return sorted(p for p in tasks_dir.glob("*.prompt.md")
                  if not (tasks_dir / p.name.replace(".prompt.md", ".response.md")).exists())


def archive(tasks_dir: Path = TASKS_DIR) -> int:
    """Move answered prompt/response pairs to done/ (their results are already applied)."""
    done = tasks_dir / "done"
    n = 0
    for resp in tasks_dir.glob("*.response.md"):
        done.mkdir(parents=True, exist_ok=True)
        prompt = tasks_dir / resp.name.replace(".response.md", ".prompt.md")
        for f in (prompt, resp):
            if f.exists():
                f.rename(done / f.name)
        n += 1
    return n


def main() -> None:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "list":
        for p in pending():
            print(p)
    elif cmd == "archive":
        print(f"archived {archive()} answered task(s)")
    else:
        answered = len(list(TASKS_DIR.glob("*.response.md")))
        print(f"pending: {len(pending())}, answered (not archived): {answered}")


if __name__ == "__main__":
    main()


def strip_fence(raw: str) -> str:
    """A model's JSON reply without the ```json … ``` fence some replies come wrapped in."""
    raw = raw.strip()
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[-1].rsplit("```", 1)[0]
    return raw.strip()

