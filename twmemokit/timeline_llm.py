"""Sonnet calls that group posts into events, merge duplicates, and file new posts."""
from __future__ import annotations
import json

import anthropic

from twmemokit import llm_tasks
from twmemokit.llm_tasks import Pending
from twmemokit.terminology import TERMS
from twmemokit.llm_tasks import strip_fence
from twmemokit.timeline_model import LANES, Event
from twmemokit.timeline_select import PostInput

MAX_TOKENS = 32000
# Errors retrying or falling back cannot fix (bad key, no access, bad request incl. credit limits).
# Pending (Claude Code mode: waiting for the session's answer) is handled like these: no
# retry, no single-post fallback, nothing saved for the timeline.
FATAL_ERRORS = (anthropic.AuthenticationError, anthropic.PermissionDeniedError,
                anthropic.NotFoundError, anthropic.BadRequestError, Pending)


class Truncated(ValueError):
    """The model hit max_tokens; the caller should send less input."""

LANE_FIELD = "lane(欄位,只能是:" + "、".join(LANES) + ")、"
EVENT_FIELDS = (
    "date(事件發生日 YYYY-MM-DD;"
    "貼文沒寫事件日期就填最早貼文日期)、date_source(\"event\" 或 \"post\")、"
    "title(≤20字)、summary(1-3句)、location(地點,沒有就空字串)、post_ids、"
    "is_roundup(彙整多個事件或整體數據的貼文為 true)、uncertain(不確定是否同一事件或欄位時 true)、"
    "uncertain_reason")
RULES = (
    "規則:1) 講同一件事的貼文放同一事件,即使用詞不同;2) 行道樹這類回報很多的欄位,"
    "有提到地點就依地點分事件,沒地點的依時間分;3) 言論/評論類找不到事件日期就用發文日期;"
    "4) 每則貼文只能出現在一個事件;"
    "4b) 日期相近、針對同一人物同一件事的不同角度批評或回應(例如同一件事被批「未出席會議」"
    "「政見跳票」「說法傲慢」)是同一事件,標題要涵蓋各面向;同一項比較(如兩市同一項目的比較)"
    "的多則貼文也是同一事件;"
    "4c) 判斷內容以「原文」為準,AI標題與AI摘要可能有誤;5) 同一人物對同一議題的發言、評論與回應歸成同一事件;"
    "6) is_roundup 只用在「單一貼文本身彙整多個不同事件或整體數據」(如懶人包、年度盤點),"
    "多則貼文報導同一件事不是彙整。" + TERMS)


def _post_line(p: PostInput) -> str:
    # Original text first; the AI title/summary come from an earlier model pass and can be wrong
    # (e.g. 「一週喝一次」 summarised as 用水 when it is about school milk).
    text = " ".join(t for t in (p.caption, p.ocr) if t).replace("\n", " ")[:500]
    return f"[{p.post_id}] {p.posted_at} 原文:{text}|AI標題:{p.title}|AI摘要:{p.summary}"


def _parse(text: str) -> dict | None:
    """The JSON object in the reply (also when wrapped in prose), or None."""
    text = strip_fence(text)
    candidates = [text]
    start, end = text.find("{"), text.rfind("}")
    if 0 <= start < end:
        candidates.append(text[start:end + 1])
    for c in candidates:
        try:
            data = json.loads(c)
        except json.JSONDecodeError:
            continue
        return data if isinstance(data, dict) else None
    return None


def _call(client, model: str, prompt: str) -> dict:
    """One JSON-object reply; invalid output, 5xx and connection errors are retried once."""
    if llm_tasks.enabled():                    # answered in a Claude Code session, not the API
        text = llm_tasks.ask(prompt, "timeline")
        data = _parse(text)
        if data is None:
            raise ValueError(f"invalid JSON in task {llm_tasks.task_id(prompt)}.response.md")
        return data
    for attempt in range(2):
        try:
            with client.messages.stream(model=model, max_tokens=MAX_TOKENS,
                                        messages=[{"role": "user", "content": prompt}]) as stream:
                msg = stream.get_final_message()
        except anthropic.APIStatusError as e:
            if e.status_code < 500 or attempt:
                raise
            continue
        except anthropic.APIConnectionError:
            if attempt:
                raise
            continue
        if getattr(msg, "stop_reason", None) == "max_tokens":
            raise Truncated(f"output hit max_tokens ({MAX_TOKENS})")
        text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
        data = _parse(text)
        if data is not None:
            return data
        if attempt:
            raise ValueError(f"invalid JSON from model: {text[:200]}")
    raise ValueError("unreachable")


def _list(value) -> list:
    return value if isinstance(value, list) else []


def group_batch(city: str, posts: list[PostInput], client, model: str,
                with_lane: bool = True) -> list[dict]:
    """city: what the posts are about (a city or a view title such as 「立法院 法案」).
    with_lane=False leaves out the lane field (the view files events by the 政治 tree)."""
    fields = (LANE_FIELD if with_lane else "") + EVENT_FIELDS
    prompt = (f"以下是關於「{city}」的貼文(每行:[id] 發文日期 標題|摘要|內文)。"
              f"請整理成事件。{RULES}\n只回傳 JSON(不要圍欄):"
              f'{{"events": [{{{fields}}}]}}\n\n'
              + "\n".join(_post_line(p) for p in posts))
    return _list(_call(client, model, prompt).get("events"))


def merge_candidates(events: list[Event], client, model: str) -> list[list[str]]:
    lines = "\n".join(f"{e.id}|{e.lane}|{e.date}|{e.title}|{e.location}|{e.summary[:60]}"
                      for e in events)
    prompt = ("以下事件來自不同批次(id|欄位|日期|標題|地點|摘要)。找出是同一件事、應合併的事件:"
              "包括標題用詞不同但講同一件事,以及日期相近、針對同一人物同一件事的不同角度批評。"
              '只回傳 JSON:{"merge": [["id1","id2"], ...]};沒有就回 {"merge": []}\n\n' + lines)
    groups = _list(_call(client, model, prompt).get("merge"))
    return [[i for i in g if isinstance(i, str)] for g in groups if isinstance(g, list)]


def assign_new(city: str, posts: list[PostInput], events: list[Event], client,
               model: str) -> list[dict]:
    """Per new post: the id of the existing event it belongs to, or null."""
    existing = "\n".join(f"{e.id}|{e.lane}|{e.date}|{e.title}|{e.location}" for e in events)
    prompt = (f"「{city}」已有這些事件(id|欄位|日期|標題|地點):\n{existing}\n\n"
              "判斷下列每則新貼文是否講的是某個既有事件的同一件事:是就填該事件 id,"
              "不是(或不確定)就填 null。只回傳 JSON:"
              '{"assign": [{"post_id": "...", "event_id": "既有id 或 null"}]}'
              "\n\n" + "\n".join(_post_line(p) for p in posts))
    return _list(_call(client, model, prompt).get("assign"))
