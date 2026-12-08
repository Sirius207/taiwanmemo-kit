"""Rewrite claim explanations to name where each finding comes from (principles §6.2: 「據中央社報導」, not 「報導指」),
keeping the old wording for a before/after review.

    uv run python -m twmemokit.tools.rewrite_sources apply FILE.json   # [{"rid", "i", "after"}, …]
    uv run python -m twmemokit.tools.rewrite_sources html [OUT.html]   # before/after page from the log

A rewrite is wording only (§6.0): every number in the old explanation must still be there, and the new one must name
at least one of the claim's attached sources; otherwise it is refused and listed. Accepted rewrites are logged with the
old text in timeline/rewrites/explanation-sources.jsonl and as a revision on the report; a human confirmation stays.
"""
from __future__ import annotations

import datetime
import glob
import html
import json
import re
import sys
from pathlib import Path

from twmemokit import paths
from twmemokit.locks import save_lock  # noqa: E402
from twmemokit.report_io import LintRefused, write  # noqa: E402
ROOT = paths.ROOT

FC = paths.FACTCHECKS
LOG = paths.REWRITES / "explanation-sources.jsonl"
NUM = re.compile(r"\d+(?:[.,]\d+)*")


def _short(publisher: str) -> str:
    """The first two characters that name an outlet or agency: 「臺灣雲林地方法院」 is written 「雲林地院」."""
    return re.sub(r"^(?:臺灣|台灣)", "", publisher)[:2]


def _problems(before: str, after: str, publishers: list[str]) -> list[str]:
    out = []
    lost = sorted(set(NUM.findall(before)) - set(NUM.findall(after)))
    if lost:
        out.append(f"少了數字 {lost}")
    if publishers and not any(_short(p) in after for p in publishers if p):
        out.append("沒寫出任何所附來源")
    return out


def apply(path: str, score: dict | None = None) -> None:
    edits = json.load(open(path, encoding="utf-8"))
    by_rid: dict[str, list[dict]] = {}
    for e in edits:
        by_rid.setdefault(e["rid"], []).append(e)
    now = datetime.datetime.now().isoformat(timespec="seconds")
    LOG.parent.mkdir(parents=True, exist_ok=True)
    done = refused = 0
    with save_lock(), LOG.open("a", encoding="utf-8") as log:
        for f in glob.glob(str(FC / "*.json")):
            r = json.load(open(f, encoding="utf-8"))
            mine = by_rid.get(r.get("report_id"))
            if not mine:
                continue
            changed, lines = False, []
            for e in mine:
                c = r["claims"][e["i"]]
                before = c.get("explanation") or ""
                pubs = [(x.get("publisher") or "").strip() for x in c.get("evidence") or [] if x.get("url")]
                bad = _problems(before, e["after"], pubs)
                if bad:
                    refused += 1
                    print("REFUSED", f"{e['rid']}#{e['i']}", "；".join(bad))
                    continue
                if before == e["after"]:
                    continue
                c["explanation"] = e["after"]
                changed = True
                done += 1
                lines.append(json.dumps({"date": now, "rid": e["rid"], "i": e["i"], "claim": c.get("text", ""),
                                         "verdict": c.get("verdict", ""), "score": e.get("score"), "before": before,
                                         "after": e["after"], "sources": pubs}, ensure_ascii=False) + "\n")
            if changed:
                r["revisions"] = (r.get("revisions") or []) + [{"date": now, "change": "寫法：說明寫明出處（§6.2，只改用字）"}]
                try:
                    write(f, r)                          # report_io: no new blocking lint problem
                except LintRefused as err:
                    print("REFUSED", err)
                    done -= len(lines)
                    refused += len(lines)
                    continue
                log.writelines(lines)
    print(f"{done} rewritten, {refused} refused")


def page(out: str) -> None:
    rows = [json.loads(l) for l in LOG.open(encoding="utf-8")]
    latest = {}
    for x in rows:                                     # a claim rewritten twice: first before, last after
        k = (x["rid"], x["i"])
        latest[k] = {**x, "before": latest[k]["before"]} if k in latest else x
    items = sorted(latest.values(), key=lambda x: (-(x.get("score") or 0), x["rid"], x["i"]))
    esc = html.escape
    body = "".join(
        f'<article><h3><span class="s">敏感度 {x["score"] if x.get("score") is not None else "–"}</span> <code>{esc(x["rid"])}#{x["i"]}</code> '
        f'<span class="v">{esc(x["verdict"])}</span> {esc(x["claim"])}</h3>'
        f'<div class="row"><div class="b"><b>修改前</b><p>{esc(x["before"])}</p></div>'
        f'<div class="a"><b>修改後</b><p>{esc(x["after"])}</p></div></div>'
        f'<p class="src">所附來源：{esc("、".join(p for p in x["sources"] if p))}</p></article>' for x in items)
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text(f"""<!doctype html><html lang="zh-Hant"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>說明寫明出處</title><style>
:root{{--bg:#f6f5f2;--fg:#1c1d20;--muted:#8a8d94;--line:#e6e3dc;--b:#fbecec;--a:#e8f5ec;--s:#b4232a}}
@media (prefers-color-scheme:dark){{:root{{--bg:#121317;--fg:#e8e8ea;--muted:#80848d;--line:#2a2d34;--b:#3a2222;--a:#1d3326;--s:#f06a6a}}}}
body{{background:var(--bg);color:var(--fg);font:15px/1.7 system-ui,"PingFang TC","Noto Sans TC",sans-serif;margin:0 auto;max-width:1100px;padding:24px 16px}}
h1{{font-size:22px}} .lead{{color:var(--muted)}} article{{border-top:1px solid var(--line);padding:14px 0}}
h3{{font-size:15px;margin:0 0 8px;font-weight:600}} .s{{color:var(--s);font-size:12px}} .v{{font-size:12px;color:var(--muted)}}
code{{font-size:12px;color:var(--muted)}} .row{{display:grid;grid-template-columns:1fr 1fr;gap:10px}}
.b,.a{{border-radius:8px;padding:8px 12px}} .b{{background:var(--b)}} .a{{background:var(--a)}} .b p,.a p{{margin:4px 0 0}}
.src{{font-size:12.5px;color:var(--muted);margin:6px 0 0}} @media (max-width:700px){{.row{{grid-template-columns:1fr}}}}
</style><h1>說明寫明出處：修改前後對照</h1>
<p class="lead">依查核原則 §6.2，說明文字寫出查到的事是哪裡查到的（「據中央社報導」），不寫「報導指」。只改用字：數字、人名、限定詞不變。共 {len(items)} 則，依敏感度由高到低。</p>
{body}</html>""", encoding="utf-8")
    print(out, len(items))


if __name__ == "__main__":
    if sys.argv[1:2] == ["apply"]:
        apply(sys.argv[2])
    elif sys.argv[1:2] == ["html"]:
        page(sys.argv[2] if len(sys.argv) > 2 else str(paths.EXPORTS / "review" / "explanation-sources.html"))
    else:
        print(__doc__)
