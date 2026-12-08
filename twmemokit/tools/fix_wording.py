"""Wording-only fixes to report text (principles §6.0), logged with the old text.

    uv run python -m twmemokit.tools.fix_wording punct [--apply]   # half-width , ; : ( ) → full-width; outer 『』 → 「」
    uv run python -m twmemokit.tools.fix_wording apply FILE.json  # [{"rid", "i", "after", "why"}, …] claim explanations
    uv run python -m twmemokit.tools.fix_wording lines FILE.json  # [{"rid", "field", "old", "new", "why"}, …] 貼文稱 lines

`lines` edits a claim's text (field "claims[2].text") or a post's 網傳 line ("post ID.said"): `old` is replaced by
`new` once. Every 「…」 the edit adds must appear word for word in the report's posts (caption or image text): quote
marks there mean the post's own words (principles §6.3), so a paraphrase is never put in them.

`punct` only lists what it would change unless --apply. Both refuse a change that drops a number, keep a human
confirmation (no verdict or meaning changes) and add the revision 「寫法：…（只改用字）」, which is not a correction.
Every change goes to timeline/rewrites/wording.jsonl with the before and after.
"""
from __future__ import annotations

import datetime
import glob
import json
import re
import sys

from twmemokit import paths
from twmemokit.locks import save_lock  # noqa: E402
from twmemokit.tools.edit_cap import CapReached, check  # noqa: E402
from twmemokit.report_io import LintRefused, write  # noqa: E402
ROOT = paths.ROOT

FC = paths.FACTCHECKS
LOG = paths.REWRITES / "wording.jsonl"
NUM = re.compile(r"\d+(?:[.,]\d+)*")
CJK = "一-鿿"
FULL = {",": "，", ";": "；", ":": "："}


def punct(t: str) -> str:
    """Full-width , ; : next to Chinese (not 1,800 or 17:58), （） around Chinese, 「」 for 『』 used as outer quotes."""
    t = re.sub(rf"(?<=[{CJK}」』）])([,;:]) ?|([,;:]) ?(?=[{CJK}「『（])", lambda m: FULL[m[1] or m[2]], t)
    t = re.sub(rf"\(([^()]*[{CJK}][^()]*)\)", r"（\1）", t)
    out, depth, outer = [], 0, False
    for ch in t:
        if ch == "「":
            depth += 1
        elif ch == "」":
            depth = max(0, depth - 1)
        elif ch == "『" and depth == 0:
            ch, outer = "「", True
        elif ch == "』" and outer and depth == 0:
            ch, outer = "」", False
        out.append(ch)
    return "".join(out)


def _fields(r: dict):
    """(label, getter, setter) for the reader-facing text of a report."""
    yield "summary", lambda: r.get("summary"), lambda v: r.__setitem__("summary", v)
    for i, c in enumerate(r.get("claims") or []):
        yield f"claims[{i}].explanation", (lambda c=c: c.get("explanation")), (lambda v, c=c: c.__setitem__("explanation", v))
        yield f"claims[{i}].text", (lambda c=c: c.get("text")), (lambda v, c=c: c.__setitem__("text", v))
    for pid, v in (r.get("post_verdicts") or {}).items():
        yield f"post {pid}.note", (lambda v=v: v.get("note")), (lambda x, v=v: v.__setitem__("note", x))


def _save(f: str, r: dict, now: str, why: str, log, lines: list[str]) -> bool:
    """Write the report and its log lines, unless the rewrite adds a blocking lint problem (report_io)."""
    r["revisions"] = (r.get("revisions") or []) + [{"date": now, "change": f"寫法：{why}（只改用字）"}]
    try:
        write(f, r)
    except LintRefused as err:
        print("REFUSED", err)
        return False
    log.writelines(lines)
    return True


def _lost(before: str, after: str) -> list[str]:
    return sorted(set(NUM.findall(before.replace("，", ","))) - set(NUM.findall(after.replace("，", ","))))


def run_punct(apply: bool) -> None:
    now = datetime.datetime.now().isoformat(timespec="seconds")
    n = 0
    with save_lock(), LOG.open("a", encoding="utf-8") as log:
        for f in sorted(glob.glob(str(FC / "*.json"))):
            r = json.load(open(f, encoding="utf-8"))
            if not isinstance(r, dict) or "claims" not in r:      # policies.json and other non-report files
                continue
            changed, lines = False, []
            for label, get, put in _fields(r):
                before = get()
                if not isinstance(before, str) or (after := punct(before)) == before:
                    continue
                n += 1
                print(f"{r.get('report_id')} {label}\n  - {before[:120]}\n  + {after[:120]}")
                if apply:
                    put(after)
                    changed = True
                    lines.append(json.dumps({"date": now, "rid": r.get("report_id"), "field": label, "why": "標點改全形",
                                             "before": before, "after": after}, ensure_ascii=False) + "\n")
            if changed:
                _save(f, r, now, "標點改全形", log, lines)
    print(f"{n} fields {'changed' if apply else 'would change (--apply to write)'}")


def run_apply(path: str) -> None:
    edits = {(e["rid"], e["i"]): e for e in json.load(open(path, encoding="utf-8"))}
    now = datetime.datetime.now().isoformat(timespec="seconds")
    done = refused = 0
    with save_lock(), LOG.open("a", encoding="utf-8") as log:
        for f in glob.glob(str(FC / "*.json")):
            r = json.load(open(f, encoding="utf-8"))
            if not isinstance(r, dict) or "claims" not in r:      # policies.json and other non-report files
                continue
            whys, lines = [], []
            if any(k[0] == r.get("report_id") for k in edits):
                try:
                    check(r["report_id"], r, now)
                except CapReached as err:
                    refused += 1
                    print("REFUSED", err)
                    continue
            for i, c in enumerate(r.get("claims") or []):
                e = edits.get((r.get("report_id"), i))
                if not e or e["after"] == c.get("explanation"):
                    continue
                before = c.get("explanation") or ""
                if lost := _lost(before, e["after"]):
                    refused += 1
                    print("REFUSED", f"{e['rid']}#{i}", "少了數字", lost)
                    continue
                c["explanation"] = e["after"]
                whys.append(e["why"])
                done += 1
                lines.append(json.dumps({"date": now, "rid": e["rid"], "field": f"claims[{i}].explanation", "why": e["why"],
                                         "before": before, "after": e["after"]}, ensure_ascii=False) + "\n")
            if whys and not _save(f, r, now, "、".join(dict.fromkeys(whys)), log, lines):
                done -= len(whys)
                refused += len(whys)
    print(f"{done} rewritten, {refused} refused")


def _posts_text(r: dict) -> str:
    from twmemokit.config import load_config
    from twmemokit.posts import open_store
    store = open_store(load_config())
    recs = [store.get(pid) for pid in r.get("post_ids") or []]
    return re.sub(r"\s+", "", " ".join(t for rec in recs if rec for t in (rec.caption, rec.ocr_text) if t))


def run_lines(path: str) -> None:
    edits: dict[str, list[dict]] = {}
    for e in json.load(open(path, encoding="utf-8")):
        edits.setdefault(e["rid"], []).append(e)
    now = datetime.datetime.now().isoformat(timespec="seconds")
    done = refused = 0
    with save_lock(), LOG.open("a", encoding="utf-8") as log:
        for f in glob.glob(str(FC / "*.json")):
            r = json.load(open(f, encoding="utf-8"))
            if not isinstance(r, dict) or r.get("report_id") not in edits:
                continue
            try:
                check(r["report_id"], r, now)
            except CapReached as err:
                refused += 1
                print("REFUSED", err)
                continue
            text, whys, lines = _posts_text(r), [], []
            for e in edits[r["report_id"]]:
                if m := re.fullmatch(r"claims\[(\d+)\]\.text", e["field"]):
                    obj, key = r["claims"][int(m[1])], "text"
                else:
                    obj, key = r["post_verdicts"][e["field"].split()[1].removesuffix(".said")], "said"
                before = obj.get(key) or ""
                after = before.replace(e["old"], e["new"], 1)
                added = [q for q in re.findall(r"「([^「」]+)」", after) if q not in re.findall(r"「([^「」]+)」", before)]
                bad = ([f"找不到「{e['old']}」"] if e["old"] not in before else []) + \
                      [f"「{q}」不是貼文原文" for q in added if re.sub(r"\s+", "", q) not in text] + \
                      ([f"少了數字 {lost}"] if (lost := _lost(before, after)) else [])
                if bad:
                    refused += 1
                    print("REFUSED", r["report_id"], e["field"], "；".join(bad))
                    continue
                obj[key] = after
                whys.append(e["why"])
                done += 1
                lines.append(json.dumps({"date": now, "rid": r["report_id"], "field": e["field"], "why": e["why"],
                                         "before": before, "after": after}, ensure_ascii=False) + "\n")
            if whys and not _save(f, r, now, "、".join(dict.fromkeys(whys)), log, lines):
                done -= len(whys)
                refused += len(whys)
    print(f"{done} rewritten, {refused} refused")


if __name__ == "__main__":
    LOG.parent.mkdir(parents=True, exist_ok=True)
    if sys.argv[1:2] == ["punct"]:
        run_punct("--apply" in sys.argv)
    elif sys.argv[1:2] == ["apply"]:
        run_apply(sys.argv[2])
    elif sys.argv[1:2] == ["lines"]:
        run_lines(sys.argv[2])
    else:
        print(__doc__)
