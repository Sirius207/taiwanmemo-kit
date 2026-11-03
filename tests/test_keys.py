import json
from types import SimpleNamespace

import pytest

from twmemokit import keys, paths

NAMES = ("ANTHROPIC_API_KEY", "GEMINI_API_KEY", "OPENAI_API_KEY", "GPT_API_KEY")


@pytest.fixture
def no_keys(tmp_path, monkeypatch):
    """No key anywhere: none in the environment, an empty .env."""
    for n in NAMES:
        monkeypatch.delenv(n, raising=False)
    env = tmp_path / ".env"
    env.write_text("", encoding="utf-8")
    monkeypatch.setattr(paths, "ENV_FILE", env)
    return env


def test_key_from_environment_then_env_file_then_old_name(no_keys, monkeypatch):
    no_keys.write_text('export GPT_API_KEY="sk-old"\nGEMINI_API_KEY=\n', encoding="utf-8")
    assert keys.get("OPENAI_API_KEY", "GPT_API_KEY") == "sk-old"           # the old name still works
    assert keys.get("GEMINI_API_KEY") == ""                                 # empty counts as not set
    monkeypatch.setenv("OPENAI_API_KEY", "sk-new")
    assert keys.get("OPENAI_API_KEY", "GPT_API_KEY") == "sk-new"


def test_missing_key_skips_with_one_line_and_exit_0(no_keys, capsys):
    with pytest.raises(SystemExit) as e:
        keys.anthropic("分類")
    assert e.value.code == 0 and "ANTHROPIC_API_KEY 未設定，跳過" in capsys.readouterr().out
    with pytest.raises(keys.MissingKey):
        keys.anthropic("查核", exit=False)


def test_crosschecks_skip_without_keys(no_keys, capsys, tmp_path, monkeypatch):
    from twmemokit.tools import gemini_batch, gpt_batch
    for mod in (gemini_batch, gpt_batch):
        monkeypatch.setattr(mod, "DIR", tmp_path)
        (tmp_path / "requests.jsonl").write_text("{}\n", encoding="utf-8")
        with pytest.raises(SystemExit) as e:
            mod.submit()
        assert e.value.code == 0
    out = capsys.readouterr().out
    assert "GEMINI_API_KEY 未設定，跳過" in out and "OPENAI_API_KEY 未設定，跳過" in out


def test_no_terminal_means_no(monkeypatch, capsys):
    monkeypatch.setattr("sys.stdin", SimpleNamespace(isatty=lambda: False))
    assert keys.confirm("花錢？") is False and "--yes" in capsys.readouterr().out
    assert keys.confirm("花錢？", yes=True) is True


def test_estimate_counts_requests_and_price(tmp_path):
    from twmemokit.tools.crosscheck import OUT_TOKENS, estimate
    f = tmp_path / "requests.jsonl"
    f.write_text("x" * 1600 + "\n" + "y" * 1600 + "\n", encoding="utf-8")
    n, usd = estimate(f, [1.0, 5.0])
    assert n == 2 and usd == pytest.approx((2000 * 1.0 + 2 * OUT_TOKENS * 5.0) / 1e6)


def test_api_check_asks_before_spending(tmp_path, monkeypatch, capsys):
    from twmemokit import factcheck_cli as cli
    monkeypatch.setattr(cli, "pending_events", lambda cfg, view, root: [
        {"event_id": f"e{i}", "title": "t", "post_ids": [f"P{i}"]} for i in range(3)])
    monkeypatch.setattr(cli.keys, "anthropic", lambda what: object())
    (tmp_path / "costs.jsonl").write_text(json.dumps({"cost_usd": 0.5}) + "\n" + json.dumps({"cost_usd": 0, "status": "failed"}) + "\n",
                                          encoding="utf-8")
    ran = []
    monkeypatch.setattr(cli.fc, "run_check", lambda posts, **kw: ran.append(posts) or {})
    monkeypatch.setattr(cli.keys, "confirm", lambda q, yes: print(q) or False)
    assert cli.check(None, "v", max_events=2, yes=False, root=tmp_path) == 0
    assert not ran and "2 個事件（共 3 個待查），預估約 US$1.00" in capsys.readouterr().out
