import json
from unittest.mock import MagicMock

import anthropic
import httpx
import pytest

from twmemokit.timeline_llm import Truncated, assign_new, group_batch, merge_candidates
from twmemokit.timeline_model import Event
from twmemokit.timeline_select import PostInput


def _client(*texts, stop_reason="end_turn"):
    """Fake client whose .messages.stream(...) yields messages with the given texts in order.

    An exception instance in `texts` is raised by that stream call instead."""
    client = MagicMock()
    msgs = []
    for t in texts:
        if isinstance(t, Exception):
            msgs.append(t)
            continue
        m = MagicMock(); m.content = [MagicMock(type="text", text=t)]
        m.stop_reason = stop_reason
        s = MagicMock(); s.__enter__.return_value.get_final_message.return_value = m
        msgs.append(s)
    client.messages.stream.side_effect = msgs
    return client


POSTS = [PostInput("A", "2026-10-18", "松機遷移", "摘要", "主文", "圖", "交通")]


def test_group_batch_returns_event_dicts_and_prompt_has_rules():
    out = {"events": [{"lane": "交通", "title": "松機遷移", "post_ids": ["A"]}]}
    client = _client(json.dumps(out, ensure_ascii=False))
    assert group_batch("台北", POSTS, client, "m") == out["events"]
    prompt = client.messages.stream.call_args.kwargs["messages"][0]["content"]
    assert "台北" in prompt and "[A]" in prompt and "地點" in prompt and "is_roundup" in prompt


def test_invalid_json_is_retried_once_then_raises():
    good = json.dumps({"events": []})
    assert group_batch("台北", POSTS, _client("不是 JSON", good), "m") == []
    with pytest.raises(ValueError):
        group_batch("台北", POSTS, _client("壞", "還是壞"), "m")


def test_merge_candidates_returns_id_groups():
    ev = Event("t1", "食安", "2026-07-02", "event", "南方食品問題油", "", "", ["A"])
    client = _client(json.dumps({"merge": [["t1", "t2"]]}))
    assert merge_candidates([ev], client, "m") == [["t1", "t2"]]


def test_assign_new_returns_assignments():
    ev = Event("台北-0001", "交通", "2026-10-18", "event", "松機遷移", "", "松山機場", ["X"])
    out = {"assign": [{"post_id": "A", "event_id": "台北-0001"}]}
    client = _client(json.dumps(out))
    assert assign_new("台北", POSTS, [ev], client, "m") == out["assign"]
    prompt = client.messages.stream.call_args.kwargs["messages"][0]["content"]
    assert "台北-0001" in prompt and "new_event" not in prompt and '"event_id"' in prompt


def _status_error(cls, code):
    req = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    return cls("err", response=httpx.Response(code, request=req), body=None)


def test_non_dict_json_is_retried_then_raises():
    good = json.dumps({"events": []})
    assert group_batch("台北", POSTS, _client("[1, 2]", good), "m") == []
    with pytest.raises(ValueError):
        group_batch("台北", POSTS, _client("[1]", "\"str\""), "m")


def test_json_inside_prose_is_extracted():
    text = '好的,以下是結果:\n{"events": [{"post_ids": ["A"]}]}\n希望有幫助'
    client = _client(text)
    assert group_batch("台北", POSTS, client, "m") == [{"post_ids": ["A"]}]
    assert client.messages.stream.call_count == 1


def test_max_tokens_raises_truncated_without_retry():
    client = _client('{"events": [', '{"events": []}', stop_reason="max_tokens")
    with pytest.raises(Truncated):
        group_batch("台北", POSTS, client, "m")
    assert client.messages.stream.call_count == 1


def test_server_and_connection_errors_are_retried_once():
    good = json.dumps({"events": []})
    for err in (_status_error(anthropic.InternalServerError, 529),
                anthropic.APIConnectionError(request=httpx.Request("POST", "https://x"))):
        assert group_batch("台北", POSTS, _client(err, good), "m") == []
    with pytest.raises(anthropic.InternalServerError):
        group_batch("台北", POSTS, _client(_status_error(anthropic.InternalServerError, 500),
                                         _status_error(anthropic.InternalServerError, 503)), "m")


def test_client_errors_are_not_retried():
    client = _client(_status_error(anthropic.BadRequestError, 400), json.dumps({"events": []}))
    with pytest.raises(anthropic.BadRequestError):
        group_batch("台北", POSTS, client, "m")
    assert client.messages.stream.call_count == 1


def test_malformed_lists_are_tolerated():
    assert group_batch("台北", POSTS, _client('{"events": 5}'), "m") == []
    client = _client(json.dumps({"merge": [["t1", 3, "t2"], 7, "x", ["t3"]]}))
    assert merge_candidates([], client, "m") == [["t1", "t2"], ["t3"]]
