"""Headlines of sources, so a source added to a fact never shows on the page as a bare URL (the public export blocks
「來源沒有標題」). A headline is known when a report claim cites the URL with a title, or it is in source_meta.json
(beside the factchecks folder, read by facts_data.facts_payload).

    missing(urls, provided)   URLs with no known headline and none given in `provided` ({url: title})
    remember(provided)        save given headlines to source_meta.json (call under the save lock)
"""
from __future__ import annotations

import json
from pathlib import Path

from twmemokit import paths


def meta_file(fc_dir: Path | None = None) -> Path:
    return Path(fc_dir or paths.FACTCHECKS).parent / "source_meta.json"


def known(fc_dir: Path | None = None) -> dict[str, str]:
    fc = Path(fc_dir or paths.FACTCHECKS)
    mf = meta_file(fc)
    out = json.loads(mf.read_text(encoding="utf-8")) if mf.exists() else {}
    for p in fc.glob("*.json"):
        try:
            r = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(r, dict):
            continue
        for c in r.get("claims") or []:
            for e in c.get("evidence") or []:
                if isinstance(e, dict) and e.get("url") and (e.get("title") or "").strip():
                    out.setdefault(e["url"], e["title"])
    return out


def missing(urls, provided: dict | None = None, fc_dir: Path | None = None, titles: dict | None = None) -> list[str]:
    titles = known(fc_dir) if titles is None else titles
    provided = {u: t for u, t in (provided or {}).items() if (t or "").strip()}
    return sorted({u for u in urls if u and u not in titles and u not in provided})


def remember(provided: dict, fc_dir: Path | None = None) -> None:
    provided = {u: t.strip() for u, t in (provided or {}).items() if (t or "").strip()}
    if not provided:
        return
    mf = meta_file(fc_dir)
    meta = json.loads(mf.read_text(encoding="utf-8")) if mf.exists() else {}
    new = {u: t for u, t in provided.items() if u not in meta}
    if new:
        meta.update(new)
        mf.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
