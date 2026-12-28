import pytest

from twmemokit import ext, locks


@pytest.fixture
def calls(monkeypatch, tmp_path):
    monkeypatch.setattr(locks, "SAVE_LOCK", tmp_path / ".save.lock")
    got = []
    monkeypatch.setattr(ext, "hooks", lambda name: [lambda: got.append(name)])
    return got


def test_hooks_run_around_a_save(calls, tmp_path):
    with locks.save_lock(tmp_path / ".save.lock"):
        calls.append("write")
    assert calls == ["before_save", "write", "after_save"]


def test_no_after_save_when_the_save_fails(calls, tmp_path):
    with pytest.raises(ValueError):
        with locks.save_lock(tmp_path / ".save.lock"):
            raise ValueError
    assert calls == ["before_save"]


def test_another_lock_file_runs_no_hooks(calls, tmp_path):
    with locks.save_lock(tmp_path / "copy" / ".save.lock"):
        pass
    assert calls == []


def test_before_save_can_stop_the_save(monkeypatch, tmp_path):
    monkeypatch.setattr(locks, "SAVE_LOCK", tmp_path / ".save.lock")

    def stop():
        raise SystemExit("newer data fetched, run again")
    monkeypatch.setattr(ext, "hooks", lambda name: [stop])
    wrote = []
    with pytest.raises(SystemExit):
        with locks.save_lock(tmp_path / ".save.lock"):
            wrote.append(1)
    assert not wrote
