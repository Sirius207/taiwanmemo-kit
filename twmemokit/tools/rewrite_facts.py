"""Fact statements resting only on general media (C tier, or one outlet) say so in the sentence (principles §8.3
point 6): 「據聯合報報導，……」. Old wording is kept for a before/after review.

    uv run python -m twmemokit.tools.rewrite_facts list OUT.json     # the facts lint --warn flags, highest 敏感度 first
    uv run python -m twmemokit.tools.rewrite_facts apply FILE.json   # [{"key", "after"}, …]
    uv run python -m twmemokit.tools.rewrite_facts html [OUT.html]   # before/after page from the log

A rewrite is wording only (§6.0): every number in the old text must still be there, the new text must say 「據…報導」
(or another form facts_lint.MEDIA_SAID accepts) and name at least one of the fact's attached non-D sources; otherwise
it is refused. Canonical facts (timeline/facts.json) are edited there, report statements in their report. The revision
「寫法：事實寫明出處（只改用字）」 is not a correction and withdraws no human confirmation. Log:
timeline/rewrites/fact-sources.jsonl.
"""
from __future__ import annotations

import datetime
import html
import json
import re
import sys
from pathlib import Path

from twmemokit import paths
from twmemokit.locks import save_lock  # noqa: E402
from twmemokit.facts_lint import MEDIA_SAID, media_only_unattributed  # noqa: E402
from twmemokit.report_io import LintRefused, gate, gate_fact  # noqa: E402
ROOT = paths.ROOT

FC = paths.FACTCHECKS
CANON = paths.FACTS
LOG = paths.REWRITES / "fact-sources.jsonl"
NUM = re.compile(r"\d+(?:[.,]\d+)*")
NOTE = "寫法：事實寫明出處（§8.3 第 6 點，只改用字）"


def _short(publisher: str) -> str:
    return re.sub(r"^(?:臺灣|台灣)", "", publisher or "")[:2]


def _payload():
    from twmemokit.facts_export import EVENTS_DIR, load_config
    from twmemokit.posts import open_store
    from twmemokit.facts_data import facts_payload
    store = open_store(load_config())

    def post_text(pid):
        rec = store.get(pid)
        return " ".join(t for t in (rec.caption, rec.ocr_text) if t) if rec else ""
    return facts_payload(FC, EVENTS_DIR, post_text=post_text, mode="internal")


def flagged() -> list[dict]:
    out = []
    for f in _payload()["facts"]:
        if media_only_unattributed(f):
            out.append({"key": f["key"], "score": (f.get("sens") or {}).get("score", 0), "text": f.get("text", ""),
                        "sources": [{"publisher": s.get("publisher"), "tier": s.get("tier"), "title": s.get("title")}
                                    for s in f.get("sources") or []]})
    return sorted(out, key=lambda x: -x["score"])


def _problems(before: str, after: str, publishers: list[str]) -> list[str]:
    out = []
    if lost := sorted(set(NUM.findall(before)) - set(NUM.findall(after))):
        out.append(f"少了數字 {lost}")
    if not MEDIA_SAID.search(after):
        out.append("沒寫「據…報導」")
    if publishers and not any(_short(p) in after for p in publishers if p):
        out.append("沒寫出任何所附來源")
    return out


def apply(path: str) -> None:
    edits = {e["key"]: e for e in json.load(open(path, encoding="utf-8"))}
    info = {x["key"]: x for x in flagged() if x["key"] in edits}
    now = datetime.datetime.now().isoformat(timespec="seconds")
    done = refused = 0
    with save_lock(), LOG.open("a", encoding="utf-8") as log:
        canon = json.load(open(CANON, encoding="utf-8")) if CANON.exists() else {}
        canon_changed = False
        by_report: dict[str, list[tuple[str, dict]]] = {}
        for key, e in edits.items():
            x = info.get(key)
            if not x:
                print("SKIP (no longer flagged)", key)
                continue
            pubs = [s["publisher"] for s in x["sources"] if s["tier"] != "D"]
            if bad := _problems(x["text"], e["after"], pubs):
                refused += 1
                print("REFUSED", key, "；".join(bad))
                continue
            try:                                         # report_io: the new wording adds no blocking lint problem
                if key in canon:
                    gate_fact(key, canon[key], {**canon[key], "text": e["after"]})
                else:
                    rid, _, sid = key.partition("#")
                    r = json.load(open(FC / f"{rid}.json", encoding="utf-8"))
                    s = next(s for s in r["statements"] if str(s.get("id")) == sid)
                    gate(rid, {"statements": [s]}, {"statements": [{**s, "text": e["after"]}]})
            except LintRefused as err:
                refused += 1
                print("REFUSED", err)
                continue
            if key in canon:
                canon[key]["text"] = e["after"]
                canon[key]["revisions"] = (canon[key].get("revisions") or []) + [{"date": now[:10], "note": NOTE}]
                canon_changed = True
            else:
                by_report.setdefault(key.split("#")[0], []).append((key, e))
            done += 1
            log.write(json.dumps({"date": now, "key": key, "score": x["score"], "before": x["text"], "after": e["after"],
                                  "sources": [s["publisher"] for s in x["sources"]]}, ensure_ascii=False) + "\n")
        if canon_changed:
            json.dump(canon, open(CANON, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        for rid, items in by_report.items():
            f = FC / f"{rid}.json"
            r = json.load(open(f, encoding="utf-8"))
            for key, e in items:
                sid = key.split("#", 1)[1]
                next(s for s in r["statements"] if str(s.get("id")) == sid)["text"] = e["after"]
            r["revisions"] = (r.get("revisions") or []) + [{"date": now, "change": NOTE}]
            json.dump(r, open(f, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"{done} rewritten, {refused} refused")


def page(out: str) -> None:
    rows = [json.loads(l) for l in LOG.open(encoding="utf-8")]
    latest: dict[str, dict] = {}
    for x in rows:
        latest[x["key"]] = {**x, "before": latest[x["key"]]["before"]} if x["key"] in latest else x
    items = sorted(latest.values(), key=lambda x: (-(x.get("score") or 0), x["key"]))
    esc = html.escape
    body = "".join(
        f'<article><h3><span class="s">敏感度 {x["score"] if x.get("score") is not None else "–"}</span> <code>{esc(x["key"])}</code></h3>'
        f'<div class="row"><div class="b"><b>修改前</b><p>{esc(x["before"])}</p></div>'
        f'<div class="a"><b>修改後</b><p>{esc(x["after"])}</p></div></div>'
        f'<p class="src">所附來源：{esc("、".join(p for p in x["sources"] if p))}</p></article>' for x in items)
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text(f"""<!doctype html><html lang="zh-Hant"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>事實寫明出處</title><style>
:root{{--bg:#f6f5f2;--fg:#1c1d20;--muted:#8a8d94;--line:#e6e3dc;--b:#fbecec;--a:#e8f5ec;--s:#b4232a}}
@media (prefers-color-scheme:dark){{:root{{--bg:#121317;--fg:#e8e8ea;--muted:#80848d;--line:#2a2d34;--b:#3a2222;--a:#1d3326;--s:#f06a6a}}}}
body{{background:var(--bg);color:var(--fg);font:15px/1.7 system-ui,"PingFang TC","Noto Sans TC",sans-serif;margin:0 auto;max-width:1100px;padding:24px 16px}}
h1{{font-size:22px}} .lead{{color:var(--muted)}} article{{border-top:1px solid var(--line);padding:14px 0}}
h3{{font-size:15px;margin:0 0 8px;font-weight:600}} .s{{color:var(--s);font-size:12px}}
code{{font-size:12px;color:var(--muted)}} .row{{display:grid;grid-template-columns:1fr 1fr;gap:10px}}
.b,.a{{border-radius:8px;padding:8px 12px}} .b{{background:var(--b)}} .a{{background:var(--a)}} .b p,.a p{{margin:4px 0 0}}
.src{{font-size:12.5px;color:var(--muted);margin:6px 0 0}} @media (max-width:700px){{.row{{grid-template-columns:1fr}}}}
</style><h1>事實寫明出處：修改前後對照</h1>
<p class="lead">依查核原則 §8.3 第 6 點，只有一般媒體來源的事實，句子寫成「據〇〇報導，……」。只改用字：數字、人名、限定詞不變。共 {len(items)} 則，依敏感度由高到低。</p>
{body}</html>""", encoding="utf-8")
    print(out, len(items))


if __name__ == "__main__":
    LOG.parent.mkdir(parents=True, exist_ok=True)
    if sys.argv[1:2] == ["list"]:
        xs = flagged()
        json.dump(xs, open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print(len(xs), "facts")
    elif sys.argv[1:2] == ["apply"]:
        apply(sys.argv[2])
    elif sys.argv[1:2] == ["html"]:
        page(sys.argv[2] if len(sys.argv) > 2 else str(paths.EXPORTS / "review" / "fact-sources.html"))
    else:
        print(__doc__)
