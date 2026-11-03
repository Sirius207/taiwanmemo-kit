import json
from unittest.mock import MagicMock

from twmemokit.enrich import enrich, build_enrich_prompt, EnrichResult


def _client_returning(payload):
    fake = MagicMock()
    fake.content = [MagicMock(text=json.dumps(payload, ensure_ascii=False))]
    client = MagicMock()
    client.messages.create.return_value = fake
    return client


def test_enrich_parses_summary_and_entities():
    client = _client_returning({
        "summary": "重點摘要",
        "tags": ["#政治/貪污"],
        "涉及人物": ["王大明", "李小華"],
        "涉及組織": ["國民黨"],
        "主題": ["貪污", "選舉"],
    })
    r = enrich("主文", "圖片文字", model="m", language="繁體中文", client=client)
    assert isinstance(r, EnrichResult)
    assert r.summary == "重點摘要"
    assert r.tags == ["#政治/貪污"]
    assert r.people == ["王大明", "李小華"]
    assert r.orgs == ["國民黨"]
    assert r.topics == ["貪污", "選舉"]


def test_enrich_handles_missing_entity_keys():
    client = _client_returning({"summary": "s", "tags": []})
    r = enrich("c", "o", model="m", language="繁體中文", client=client)
    assert r.people == [] and r.orgs == [] and r.topics == []


def test_enrich_handles_code_fence():
    fake = MagicMock()
    fake.content = [MagicMock(text='```json\n{"summary":"s","tags":[],"涉及人物":[],"涉及組織":[],"主題":[]}\n```')]
    client = MagicMock()
    client.messages.create.return_value = fake
    r = enrich("c", "o", model="m", language="繁體中文", client=client)
    assert r.summary == "s"


def test_enrich_coerces_nested_and_nonstring_entities():
    client = _client_returning({
        "summary": "s",
        "tags": ["#a", ["#b", "#c"]],        # nested list from the model
        "涉及人物": ["王", ["李", "陳"]],
        "涉及組織": [123],                     # non-string item
        "主題": [],
    })
    r = enrich("c", "o", model="m", language="繁體中文", client=client)
    assert r.tags == ["#a", "#b", "#c"]
    assert r.people == ["王", "李", "陳"]
    assert r.orgs == ["123"]
    assert r.topics == []


def test_enrich_requests_enough_tokens():
    client = _client_returning({"summary": "s", "tags": []})
    enrich("c", "o", model="m", language="繁體中文", client=client)
    _, kwargs = client.messages.create.call_args
    assert kwargs["max_tokens"] >= 2048          # avoid truncated JSON on long posts


def test_build_enrich_prompt_includes_caption_and_ocr():
    p = build_enrich_prompt("主文內容", "圖片裡的字", "繁體中文")
    assert "主文內容" in p and "圖片裡的字" in p and "繁體中文" in p
    assert "涉及人物" in p and "涉及組織" in p and "主題" in p
