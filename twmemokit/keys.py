"""Optional API keys (D24): ANTHROPIC_API_KEY, GEMINI_API_KEY, OPENAI_API_KEY in the environment or .env.

Nothing reads a key at import time. A step that needs a missing key prints one line and exits normally, so
someone without keys can still run everything in Claude Code mode.
"""
from __future__ import annotations
import os
import sys

from twmemokit import paths


def get(name: str, *aliases: str) -> str:
    """The key from the environment, else from .env (first of name, aliases); '' when not set."""
    for n in (name, *aliases):
        if os.environ.get(n):
            return os.environ[n].strip()
    try:
        lines = paths.ENV_FILE.read_text(encoding="utf-8").splitlines()
    except OSError:
        return ""
    for n in (name, *aliases):
        for line in lines:
            k, sep, v = line.strip().removeprefix("export ").partition("=")
            if sep and k.strip() == n and v.strip().strip('"').strip("'"):
                return v.strip().strip('"').strip("'")
    return ""


def need(name: str, *aliases: str, what: str = "") -> str:
    """The key, or exit 0 with 「<what>：<name> 未設定，跳過」."""
    key = get(name, *aliases)
    if not key:
        print(f"{what or '這個步驟'}：{name} 未設定，跳過（填在 .env；見 examples/env.example）")
        sys.exit(0)
    return key


def confirm(question: str, yes: bool = False) -> bool:
    """Ask before spending money. --yes answers for you; without a terminal the answer is no."""
    if yes:
        return True
    if not sys.stdin.isatty():
        print(question + " → 沒有終端機可以確認；看過上面的說明後加 --yes 再跑")
        return False
    return input(question + " [y/N] ").strip().lower() in ("y", "yes")


class MissingKey(RuntimeError):
    """An API step was asked for without its key (raised where exiting is not an option, e.g. the web app)."""


def anthropic(what: str, exit: bool = True):
    """An Anthropic client for API mode. Without ANTHROPIC_API_KEY: one line saying so and pointing at Claude Code
    mode, then exit 0 (or MissingKey when exit=False)."""
    key = get("ANTHROPIC_API_KEY")
    if not key:
        msg = f"{what}：ANTHROPIC_API_KEY 未設定，跳過（用 --llm claude-code 在 Claude Code 裡跑，或在 .env 填 key）"
        if not exit:
            raise MissingKey(msg)
        print(msg)
        sys.exit(0)
    from anthropic import Anthropic
    return Anthropic(api_key=key)
