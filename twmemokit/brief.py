"""A report's 重點 (principles §6.3): the check told as short bullets, beside the full text (文章版) in the report dialog.

    report["brief"] = {"end": "小結", "ok": [point, …], "fix": […], "missing": […], "view": […], "basis": "…"}
    point = {"text": "…（示範通訊社）。", "cites": [{"name": "示範通訊社", "url": "https://…"}, …]}

`cites` follow the order of the names in the text's brackets; each url is one of the report's own sources. `basis` is a
fingerprint of the claims the bullets were written from: once a claim or verdict changes, current() returns None and the
page shows the full text only, until the bullets are written again (tools/brief.py).
"""
from __future__ import annotations

import hashlib
import json
import re

SECTIONS = ("ok", "fix", "missing", "view")          # 有依據／需要更正或補充／查不到或沒查／評論或推測
NUM = re.compile(r"\d+(?:[.,]\d+)*")
QUOTE = re.compile(r"「([^「」]+)」")


def basis(r: dict) -> str:
    parts = [r.get("verdict_tag"), [[c.get(k) for k in ("text", "verdict", "explanation")] for c in r.get("claims") or []]]
    return hashlib.sha1(json.dumps(parts, ensure_ascii=False).encode()).hexdigest()[:12]


def current(r: dict) -> dict | None:
    b = r.get("brief")
    return b if b and b.get("basis") == basis(r) else None


def cited(text: str, name: str, start: int = 0) -> int:
    """Where `name` stands as a whole item of a （…、…） list at or after `start`, or -1."""
    m = re.compile(rf"(?<=[（、]){re.escape(name)}(?=[、）])").search(text, start)
    return m.start() if m else -1


def problems(r: dict, brief: dict, post_text: str = "") -> list[str]:
    """What stops these bullets from being saved: a number, a quote or a source that the report does not have."""
    out = [f"沒有這一段：{k}" for k in brief if k not in (*SECTIONS, "end")]
    if not (brief.get("end") or "").strip():
        out.append("沒有小結")
    if not any(brief.get(k) for k in SECTIONS):
        out.append("沒有任何一點")
    known = {k: v for k, v in r.items() if k not in ("brief", "revisions")}
    have = re.sub(r"\s+", "", json.dumps(known, ensure_ascii=False).replace("\\n", "").replace('\\"', '"') + post_text)
    numbers = set(NUM.findall(json.dumps(known, ensure_ascii=False) + " " + post_text))
    urls = {e.get("url") for c in r.get("claims") or [] for e in c.get("evidence") or []}
    points = [p for k in SECTIONS for p in brief.get(k) or []]
    for text in [brief.get("end") or ""] + [p.get("text") or "" for p in points]:
        out += [f"數字不在報告或貼文裡：{n}" for n in NUM.findall(text) if n not in numbers and not _part_of_date(n, text, have)]
        out += [f"引號不是報告或貼文的原文：「{q}」" for q in QUOTE.findall(text) if re.sub(r"\s+", "", q) not in have]
    for p in points:
        at = 0
        for c in p.get("cites") or []:
            if c.get("url") not in urls:
                out.append(f"不是這份報告的來源：{c.get('url')}")
            if (i := cited(p.get("text") or "", c.get("name") or "", at)) < 0:
                out.append(f"文字裡沒有依序點名「{c.get('name')}」")
            else:
                at = i + len(c["name"])
    return list(dict.fromkeys(out))


def _part_of_date(n: str, text: str, have: str) -> bool:
    """「2026-07」「10-25」 written short for a full date that the report has."""
    dates = re.findall(rf"(?<![\d-])(?:{re.escape(n)}(?:-\d+)+|(?:\d+-)+{re.escape(n)}(?:-\d+)*)(?![\d-])", text)
    return bool(dates) and all(d in have for d in dates)
