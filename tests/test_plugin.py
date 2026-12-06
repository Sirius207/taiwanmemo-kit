"""The repo is a Claude Code plugin and its own marketplace; the skills call `twmemo`, never the clone's layout."""
import json
import re
import tomllib
from pathlib import Path

import pytest
import yaml

from twmemokit import cli

REPO = Path(__file__).resolve().parent.parent
SKILLS = sorted((REPO / "skills").glob("*/SKILL.md"))
BUILTINS = {"where", "examples", "list", "version", "python", "help"}


def frontmatter(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    assert text.startswith("---\n"), path
    return yaml.safe_load(text.split("---\n", 2)[1])


def test_manifests_agree():
    plugin = json.loads((REPO / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
    market = json.loads((REPO / ".claude-plugin/marketplace.json").read_text(encoding="utf-8"))
    version = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    assert plugin["name"] == "taiwanmemo-kit"
    assert plugin["version"] == version, "bump .claude-plugin/plugin.json with pyproject.toml"
    assert market["owner"]["name"]
    entry, = market["plugins"]
    assert entry["name"] == plugin["name"] and entry["source"] == "./"


def test_project_skills_link_to_the_plugin_skills():
    link = REPO / ".claude/skills"
    assert link.is_symlink() and link.resolve() == (REPO / "skills").resolve()


def test_every_skill_has_a_matching_name_and_description():
    assert len(SKILLS) >= 10
    for path in SKILLS:
        meta = frontmatter(path)
        assert meta["name"] == path.parent.name
        assert meta["description"].strip()


@pytest.mark.parametrize("path", SKILLS + [REPO / "examples/CLAUDE.example.md"], ids=lambda p: p.parent.name if p.name == "SKILL.md" else p.name)
def test_skills_work_outside_a_clone(path):
    text = path.read_text(encoding="utf-8")
    assert "uv run" not in text and "python -m twmemokit" not in text, "use `twmemo <module>`"
    bare = re.findall(r"(?<![)/\w])twmemokit/[\w/.]+", text)
    assert not bare, f"write $(twmemo where)/… instead of {bare}"
    bare = re.findall(r"(?<![)/\w])examples/[\w.]+", text)
    assert not bare, f"write $(twmemo examples)/… instead of {bare}"
    for name in re.findall(r"`twmemo ([\w.<]+)", text):
        assert name.startswith("<") or name in BUILTINS or cli.resolve(name), f"twmemo {name}: no such module"


def test_cli_resolves_package_and_tool_modules():
    assert cli.resolve("factcheck_cli") == "twmemokit.factcheck_cli"
    assert cli.resolve("lint_text") == "twmemokit.tools.lint_text"
    assert cli.resolve("twmemokit.tools.lint_text") == "twmemokit.tools.lint_text"
    assert cli.resolve("kb") == "twmemokit.kb"
    assert cli.resolve("nope") is None
    names = cli.runnable()
    assert {"factcheck_cli", "importers", "kb", "lint_text", "privacy_lint"} <= set(names)
    assert "cli" not in names


def test_cli_finds_the_examples_and_runs_a_module(capsys, monkeypatch):
    assert (cli.examples_dir() / "CLAUDE.example.md").is_file()
    cli.main(["where"])
    assert capsys.readouterr().out.strip() == str(cli.PKG)
    monkeypatch.setattr("sys.argv", ["twmemo"])
    cli.main(["factcheck_cli", "rules"])
    assert "查核原則" in capsys.readouterr().out
    with pytest.raises(SystemExit, match="沒有這個模組"):
        cli.main(["nope"])
