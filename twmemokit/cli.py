"""`twmemo`: one command for every kit module, so the skills work from any data folder.

    twmemo <module> [args …]     run twmemokit.<module> or twmemokit.tools.<module> (e.g. `twmemo factcheck_cli rules`,
                                 `twmemo lint_text --warn`, `twmemo kb build <書名>`)
    twmemo python [args …]       the Python that has the kit installed (for `twmemo python -c "from twmemokit.tools.stmt import …"`)
    twmemo where                 the installed twmemokit package folder (profiles, topics.py, tools/stmt.py …)
    twmemo examples              the example files (config.example.yaml, people.example.yaml, CLAUDE.example.md …)
    twmemo list                  the modules `twmemo <module>` can run
    twmemo version               the installed kit version

Install: the Claude Code plugin's memo-setup runs `uv tool install --force "taiwanmemo-kit[web] @ <plugin folder>"`;
in a clone, `uv tool install --force --editable "taiwanmemo-kit[web] @ $(pwd)"` (or `uv run twmemo …`, which uses the project's environment).
"""
from __future__ import annotations
import importlib.util
import os
import runpy
import sys
from pathlib import Path

PKG = Path(__file__).resolve().parent
PACKAGES = ("twmemokit", "twmemokit.tools")


def examples_dir() -> Path:
    """The example files: shipped inside the package in a wheel, at the repo root in a clone."""
    for d in (PKG / "examples", PKG.parent / "examples"):
        if (d / "config.example.yaml").is_file():
            return d
    raise SystemExit("找不到範例檔（examples/）")


def runnable() -> list[str]:
    """Modules that run as a command: a `__main__` block, or a package with __main__.py."""
    out = []
    for pkg in PACKAGES:
        base = PKG.joinpath(*pkg.split(".")[1:])
        for f in sorted(base.iterdir()):
            if f.is_dir() and (f / "__main__.py").is_file():
                out.append(f.name)
            elif f.suffix == ".py" and not f.name.startswith("_") and f.name != "cli.py" \
                    and '__name__ == "__main__"' in f.read_text(encoding="utf-8"):
                out.append(f.stem)
    return out


def resolve(name: str) -> str | None:
    name = name.removeprefix("twmemokit.").removeprefix("tools.")
    for pkg in PACKAGES:
        full = f"{pkg}.{name}"
        if importlib.util.find_spec(full) is not None:
            return full
    return None


def main(argv: list[str] | None = None) -> None:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in ("-h", "--help", "help"):
        print(__doc__.strip())
        return
    cmd, rest = args[0], args[1:]
    if cmd == "where":
        print(PKG)
    elif cmd == "examples":
        print(examples_dir())
    elif cmd in ("version", "--version"):
        from importlib.metadata import version
        print(version("taiwanmemo-kit"))
    elif cmd == "list":
        print("\n".join(runnable()))
    elif cmd == "python":
        os.execv(sys.executable, [sys.executable, *rest])
    else:
        module = resolve(cmd)
        if module is None:
            raise SystemExit(f"沒有這個模組：{cmd}（`twmemo list` 列出可以跑的）")
        sys.argv = [module, *rest]
        runpy.run_module(module, run_name="__main__", alter_sys=True)


if __name__ == "__main__":
    main()
