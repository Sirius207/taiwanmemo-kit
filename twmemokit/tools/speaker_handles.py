"""Speakers named by a personal account's @handle (principles §9: 不寫個人帳號的 @帳號名稱).

    uv run python -m twmemokit.tools.speaker_handles            # list what would change, change nothing
    uv run python -m twmemokit.tools.speaker_handles --apply    # clear the names listed as 「清除」
    uv run python -m twmemokit.tools.speaker_handles set RID "新名稱" [類型]   # one report by hand (人工), name and type

A report's `speaker.name` sometimes holds the post author's @handle. Handles of public figures (`threads` in
people.yaml) and media (the sources file) are public and stay. For every other handle:

  清除   the speaker type is 一般民眾 or 匿名 and the name is only handles (and 、，；/ between them): the name becomes
         empty, so the page shows the type alone. `--apply` changes these.
  人工   anything else (a public figure or media type, or a name with other words in it, such as 「某議員（@x 轉貼）」):
         listed with a suggested name that writes 「個人帳號」 for each personal handle, never applied. Add the
         account to people.yaml when it is a public figure's, or fix the name with report_edit.

`--apply` keeps the verdicts and any human confirmation (only the speaker's name changes), adds the revision
「寫法：發言者不寫個人帳號（依 §9 去識別，只改用字）」, which the public 更正紀錄 leaves out (facts_data.PRIVATE_NOTE),
counts toward the edit cap (edit_cap.py), and logs the before and after to timeline/rewrites/speaker_handles.jsonl.
A report whose write adds a blocking lint problem is skipped (report_io).
"""
from __future__ import annotations

import datetime
import json
import re
import sys

from twmemokit import paths
from twmemokit.facts_data import HANDLE, public_accounts
from twmemokit.locks import save_lock
from twmemokit.people import PEOPLE_PATH, load_people
from twmemokit.report_io import LintRefused, write
from twmemokit.tools.edit_cap import CapReached, check

FC = paths.FACTCHECKS
LOG = paths.REWRITES / "speaker_handles.jsonl"
PRIVATE_TYPES = {"一般民眾", "匿名"}
TYPES = {"一般民眾", "公眾人物", "機構", "媒體", "匿名"}
SEPARATORS = re.compile(r"[\s、，,；;/／和及]+")
WHY = "寫法：發言者不寫個人帳號（依 §9 去識別，只改用字）"


def private_handles(name: str, public: set[str]) -> list[str]:
    """The @handles in `name` that are not public accounts."""
    return [m.group(1) for m in HANDLE.finditer(name or "") if m.group(1).rstrip(".") not in public]


def propose(speaker: dict, public: set[str]) -> tuple[str, str] | None:
    """(action, new name) for a speaker whose name has a personal @handle, else None. action is 清除 or 人工."""
    name = (speaker or {}).get("name") or ""
    if not private_handles(name, public):
        return None
    rest = SEPARATORS.sub("", HANDLE.sub("", name))
    if not rest and speaker.get("type") in PRIVATE_TYPES:
        return "清除", ""
    new = HANDLE.sub(lambda m: m.group(0) if m.group(1).rstrip(".") in public else "個人帳號", name)
    new = re.sub(r"個人帳號(?:\s*[、，,；;]\s*個人帳號)+", "個人帳號", new)
    return "人工", new


def scan(public: set[str]) -> list[dict]:
    """Every report whose speaker names a personal account: {rid, type, before, action, after}."""
    out = []
    for p in sorted(FC.glob("*.json")):
        try:
            r = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(r, dict) or not isinstance(r.get("speaker"), dict):
            continue
        if (hit := propose(r["speaker"], public)):
            out.append({"rid": p.stem, "type": r["speaker"].get("type") or "", "before": r["speaker"].get("name") or "",
                        "action": hit[0], "after": hit[1]})
    return out


def apply(rows: list[dict], now: str | None = None) -> dict[str, list[str]]:
    """Clear the 清除 rows. Returns {"changed": [...], "skipped": ["rid: reason", ...]}."""
    now = now or datetime.datetime.now().isoformat(timespec="seconds")
    done: dict[str, list[str]] = {"changed": [], "skipped": []}
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with save_lock(), LOG.open("a", encoding="utf-8") as log:
        for row in rows:
            if row["action"] != "清除":
                continue
            f = FC / f"{row['rid']}.json"
            r = json.loads(f.read_text(encoding="utf-8"))
            if (r.get("speaker") or {}).get("name") != row["before"]:
                done["skipped"].append(f"{row['rid']}: 發言者在列出後改過")
                continue
            try:
                check(row["rid"], r, now)
            except CapReached as err:
                done["skipped"].append(f"{row['rid']}: {err}")
                continue
            r["speaker"]["name"] = row["after"]
            if row.get("type_after"):
                r["speaker"]["type"] = row["type_after"]
            r["revisions"] = (r.get("revisions") or []) + [{"date": now, "change": WHY}]
            try:
                write(str(f), r)
            except LintRefused as err:
                done["skipped"].append(f"{row['rid']}: {err}")
                continue
            entry = {"date": now, "rid": row["rid"], "field": "speaker.name", "before": row["before"], "after": row["after"]}
            if row.get("type_after"):
                entry |= {"type_before": row.get("type") or "", "type_after": row["type_after"]}
            log.write(json.dumps(entry, ensure_ascii=False) + "\n")
            done["changed"].append(row["rid"])
    return done


def set_row(rid: str, name: str, kind: str | None, public: set[str]) -> dict:
    """A row for apply() that sets one report's speaker by hand. Refuses a name with a personal handle or an
    unknown type."""
    if (bad := private_handles(name, public)):
        raise ValueError(f"{rid}: 新名稱還有個人帳號 {bad}")
    if kind and kind not in TYPES:
        raise ValueError(f"{rid}: 類型要是 {sorted(TYPES)} 之一")
    sp = json.loads((FC / f"{rid}.json").read_text(encoding="utf-8")).get("speaker") or {}
    return {"rid": rid, "type": sp.get("type") or "", "before": sp.get("name") or "", "action": "清除",
            "after": name, "type_after": kind or None}


def main(argv: list[str]) -> int:
    public = public_accounts(load_people(PEOPLE_PATH)[0])
    if argv[:1] == ["set"]:
        if len(argv) not in (3, 4):
            print('用法：speaker_handles set RID "新名稱" [類型]')
            return 2
        done = apply([set_row(argv[1], argv[2], argv[3] if len(argv) == 4 else None, public)])
        print(done)
        return 0 if done["changed"] else 1
    rows = scan(public)
    for row in rows:
        print(f"{row['action']}  {row['rid']}  [{row['type']}]  {row['before']}  →  {row['after'] or '（空白）'}")
    clear = sum(r["action"] == "清除" for r in rows)
    print(f"\n清除 {clear}，人工 {len(rows) - clear}")
    if "--apply" in argv:
        done = apply(rows)
        print(f"已清除 {len(done['changed'])}，略過 {len(done['skipped'])}")
        for s in done["skipped"]:
            print("  略過", s)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
