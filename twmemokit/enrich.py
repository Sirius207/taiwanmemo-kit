from __future__ import annotations
import json
import os
from dataclasses import dataclass, field

from twmemokit import keys
from twmemokit import llm_tasks
from twmemokit.terminology import TERMS


@dataclass
class EnrichResult:
    summary: str
    tags: list[str] = field(default_factory=list)
    people: list[str] = field(default_factory=list)   # 涉及人物
    orgs: list[str] = field(default_factory=list)      # 涉及組織
    topics: list[str] = field(default_factory=list)    # 主題


def build_enrich_prompt(caption: str, ocr_text: str, language: str) -> str:
    return (
        f"你是資料整理助手。以下是一則 Threads 貼文的文字與其圖片 OCR 內容,"
        f"請用{language}整理。只回傳 JSON(不要 markdown 圍欄),鍵為:\n"
        f"  summary(2-4 行重點)、tags(3-5 個 Obsidian 巢狀標籤陣列,如 \"#政治/貪污\")、"
        f"涉及人物(人名字串陣列)、涉及組織(政黨/公司/機關字串陣列)、主題(關鍵詞字串陣列)。\n"
        f"  找不到的欄位回傳空陣列 []。人物/組織請用全名,去除稱謂。{TERMS}\n\n"
        f"主文:\n{caption or '(無)'}\n\n圖片文字(OCR):\n{ocr_text or '(無)'}"
    )


def _strip_fence(raw: str) -> str:
    raw = raw.strip()
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[-1].rsplit("```", 1)[0]
    return raw.strip()


def _str_list(value) -> list[str]:
    """Coerce a model-provided field into a flat list of strings.

    Haiku occasionally nests a list inside an entity/tag array or returns a non-string
    item; flatten one level and stringify so downstream note-writing can't crash on it.
    """
    if not isinstance(value, list):
        value = [value]
    out: list[str] = []
    for item in value:
        if isinstance(item, list):
            out.extend(str(x) for x in item if x is not None)
        elif item is not None:
            out.append(str(item))
    return out


def enrich(caption: str, ocr_text: str, model: str, language: str, client=None) -> EnrichResult:
    prompt = build_enrich_prompt(caption, ocr_text, language)
    if llm_tasks.enabled():                     # answered in a Claude Code session, not the API
        text = llm_tasks.ask(prompt, "enrich")
    else:
        if client is None:
            client = keys.anthropic("OCR 文字整理", exit=False)
        resp = client.messages.create(
            model=model, max_tokens=2048,       # 1024 truncated long posts -> invalid JSON
            messages=[{"role": "user", "content": prompt}])
        text = resp.content[0].text
    data = json.loads(_strip_fence(text))
    return EnrichResult(
        summary=str(data["summary"]),
        tags=_str_list(data.get("tags", [])),
        people=_str_list(data.get("涉及人物", [])),
        orgs=_str_list(data.get("涉及組織", [])),
        topics=_str_list(data.get("主題", [])),
    )
