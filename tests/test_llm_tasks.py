import pytest

from twmemokit import llm_tasks
from twmemokit.llm_tasks import Pending


@pytest.fixture
def cc(tmp_path, monkeypatch):
    """Claude Code mode with tasks in a temp dir."""
    monkeypatch.setenv(llm_tasks.ENV, llm_tasks.CLAUDE_CODE)
    monkeypatch.setattr(llm_tasks, "TASKS_DIR", tmp_path)
    real = llm_tasks.ask
    monkeypatch.setattr(llm_tasks, "ask", lambda prompt, kind, tasks_dir=tmp_path: real(prompt, kind, tasks_dir))
    return tmp_path


def answer_all(tasks_dir, reply):
    for p in llm_tasks.pending(tasks_dir):
        text = p.read_text(encoding="utf-8")
        (tasks_dir / p.name.replace(".prompt.md", ".response.md")).write_text(
            reply(text), encoding="utf-8")


def test_ask_writes_prompt_then_returns_answer_and_archives(tmp_path):
    with pytest.raises(Pending) as exc:
        llm_tasks.ask("問題", "test", tmp_path)
    tid = exc.value.ids[0]
    assert (tmp_path / f"{tid}.prompt.md").read_text("utf-8").endswith("問題")
    assert llm_tasks.pending(tmp_path) == [tmp_path / f"{tid}.prompt.md"]
    (tmp_path / f"{tid}.response.md").write_text("答案", encoding="utf-8")
    assert llm_tasks.ask("問題", "test", tmp_path) == "答案"
    assert llm_tasks.pending(tmp_path) == []
    assert llm_tasks.archive(tmp_path) == 1 and (tmp_path / "done" / f"{tid}.response.md").exists()


def test_enabled_follows_env(monkeypatch):
    monkeypatch.setenv(llm_tasks.ENV, "api")          # restored by monkeypatch afterwards
    assert not llm_tasks.enabled()
    llm_tasks.use(llm_tasks.CLAUDE_CODE)
    assert llm_tasks.enabled()


def test_timeline_grouping_writes_every_batch_then_uses_answers(cc):
    import re
    from twmemokit.timeline_group import group_posts
    from twmemokit.timeline_select import PostInput
    posts = [PostInput("A", "2026-10-01", "t", "s", "c", "", "交通"),
             PostInput("B", "2026-10-02", "t", "s", "c", "", "食安")]
    with pytest.raises(Pending) as exc:
        group_posts("台北", posts, None, "m")
    assert len(exc.value.ids) == 2                      # one task per batch, both written

    def reply(prompt):
        ids = re.findall(r"^\[(\w+)\]", prompt, re.M)
        return '{"events": [' + ",".join(
            f'{{"lane": "交通", "date": "2026-10-01", "title": "事件{i}", "post_ids": ["{i}"]}}'
            for i in ids) + "]}"
    answer_all(cc, reply)
    with pytest.raises(Pending):                        # round 2: the merge pass
        group_posts("台北", posts, None, "m")
    answer_all(cc, lambda p: '{"merge": []}')
    events, failed = group_posts("台北", posts, None, "m")
    assert sorted(e.title for e in events) == ["事件A", "事件B"] and failed == set()
    assert [e.id for e in sorted(events, key=lambda e: e.id)] == ["台北-0001", "台北-0002"]


def test_politics_classification_uses_task_answer(cc):
    from twmemokit.politics_index import PostEntry, classify_batch
    tree = {"台灣/地方/台北": "台北", "兩岸": "兩岸"}
    entries = [PostEntry(post_id="A", title="t", author="x", posted_at="2026-10-01", url="",
                         summary="s")]
    with pytest.raises(Pending):
        classify_batch(entries, tree, "m", None)
    answer_all(cc, lambda p: '{"1": ["台灣/地方/台北", "不存在"]}')
    assert classify_batch(entries, tree, "m", None) == {"A": ["台灣/地方/台北"]}


def test_new_posts_lists_politics_written_since(tmp_path):
    import sqlite3
    from twmemokit.new_posts import events_with, politics_written_since
    db = tmp_path / "s.db"
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE posts (url_normalized TEXT, category TEXT, status TEXT, processed_at TEXT)")
    c.executemany("INSERT INTO posts VALUES (?,?,?,?)", [
        ("https://www.threads.com/@a/post/OLD", "政治", "written", "2026-10-01T00:00"),
        ("https://www.threads.com/@a/post/NEW", "政治", "written", "2026-10-23T07:00"),
        ("https://www.threads.com/@a/post/JOB", "職涯", "written", "2026-10-23T07:00"),
        ("https://www.threads.com/@a/post/RAW", "政治", "scraped", "2026-10-23T07:00")])
    c.commit()
    assert politics_written_since(db, "2026-10-23T06:00") == ["NEW"]
    ev = tmp_path / "events"; ev.mkdir()
    (ev / "台北.json").write_text('{"events": [{"id": "台北-0001", "title": "t", "post_ids": ["NEW", "X"]}]}',
                                 encoding="utf-8")
    assert events_with(["NEW"], ev)[0]["id"] == "台北-0001"
