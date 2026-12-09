"""Check reader-facing text in reports and facts.json against twmemokit/facts_lint.py (principles §6.0):
references to other reports or posts, internal ids, placeholder post notes, 陸配, and personal
@handles (the page shows those as 「作者」, but the source should not carry them either).

  uv run python -m twmemokit.tools.lint_text            # all reports and facts
  uv run python -m twmemokit.tools.lint_text g-xxxx ... # only these reports
  uv run python -m twmemokit.tools.lint_text --warn      # also list reminders for a person to judge: privacy (surname +
                                                     # role, named kindergartens, how someone died), sourcing, and
                                                     # claims taken from someone else's comment in a screenshot;
                                                     # facts in public-hide.txt are skipped (--all lists them)
  uv run python -m twmemokit.tools.lint_text --style     # also list style reminders (principles §6.0): sentences
                                                     # over 90 characters, two or more semicolons, vague words
  uv run python -m twmemokit.tools.lint_text --baseline  # write the baseline of promoted reminders (organizer only;
                                                     # --baseline --prune only drops what has been fixed)

Promoted reminders (twmemokit/lint_baseline.py: 正確沒有 A／B 級來源, 點名了沒附上的來源 …) count as issues when they
are not in the baseline; the ones in it are listed as 待辦 in the summary line.

Exit code 1 when anything is flagged. The public export (twmemokit/facts_export.py) runs the same rules on
the built payload and stops."""
import json, sys

from twmemokit import paths
from twmemokit.people import PEOPLE_PATH, load_people
from twmemokit.facts_data import FACTS_FILE, HANDLE, HIDE_FILE, load_hide, public_accounts, public_key  # noqa: E402
from twmemokit.facts_lint import lint_fact, lint_report, style_report, warn_fact, warn_report  # noqa: E402
ROOT = paths.ROOT

FC = paths.FACTCHECKS


def handles(rows, public):
    """Personal @handles in the flagged-field texts' fields (same fields lint_report reads)."""
    return [(f, "個人帳號", t) for f, t in rows if any(m.group(1).rstrip(".") not in public for m in HANDLE.finditer(t))]


def report_texts(r):
    """(field, text) of the free-text fields where a handle could be written."""
    yield "summary", r.get("summary") or ""
    for i, c in enumerate(r.get("claims") or []):
        yield f"claims[{i}].explanation", c.get("explanation") or ""
    for pid, v in (r.get("post_verdicts") or {}).items():
        yield f"post {pid}.note", v.get("note") or ""


def screenshot_reminders(paths):
    from twmemokit.facts_export import load_config
    from twmemokit.posts import open_store
    from twmemokit.facts_data import claim_posts
    from twmemokit.facts_lint import from_others_comment
    store = open_store(load_config())
    out = []
    for p in paths:
        r = json.loads(p.read_text())
        if not isinstance(r, dict) or "claims" not in r:
            continue
        recs = {pid: rec for pid in r.get("post_ids") or [] if (rec := store.get(pid))}
        posts = [{"post_id": pid, "text": " ".join(t for t in (rec.caption, rec.ocr_text) if t)} for pid, rec in recs.items()]
        # each line is checked against the posts it is shown under on the page (claim_posts), as the page matches them
        lines = [(f"claims[{i}].text", c.get("text") or "", [x["post_id"] for x in claim_posts(c.get("text") or "", posts)])
                 for i, c in enumerate(r["claims"]) if c.get("verdict") != "屬於意見"]
        lines += [(f"post {pid}.said", v["said"], [pid]) for pid, v in (r.get("post_verdicts") or {}).items() if v.get("said")]
        for field, t, pids in lines:
            shown = [recs[pid] for pid in pids if pid in recs]
            if shown and all(rec.ocr_text and from_others_comment(t, rec.caption or "", rec.ocr_text, rec.username or "")
                             for rec in shown):
                out.append((p.stem, field, "寫法：主張可能出自截圖裡別人的留言（寫明是誰說的）", t))
    return out


def by_kind(reminders):
    """「（寫法 40、判定 20、隱私 4）」: reminders counted by the part of the rule name before 「：」."""
    from collections import Counter
    c = Counter(w.split("：", 1)[0] if "：" in w else "其他" for *_, w, _ in reminders)
    return "（" + "、".join(f"{k} {n}" for k, n in c.most_common()) + "）" if c else ""


def hidden_keys() -> set[str]:
    """Fact keys left out of the public page (public-hide.txt lists raw keys or their public ids)."""
    return load_hide(HIDE_FILE)


def is_hidden(key: str, hide: set[str]) -> bool:
    return key in hide or public_key("f", key) in hide


def report_hidden(r: dict, rid: str, hide: set[str]) -> bool:
    """Every fact of the report is hidden, so the report does not show on the public page."""
    keys = [s.get("key") or f"{rid}#{s.get('id')}" for s in r.get("statements") or []]
    return bool(keys) and all(is_hidden(k, hide) for k in keys)


def off_list_topics(rt) -> list:
    """[地區, 子分類] pairs not on the fixed list in twmemokit/topics.py (principles §8.6)."""
    from twmemokit.topics import is_fixed
    return [x for x in rt or [] if not (isinstance(x, list) and len(x) == 2 and is_fixed(*x))]


def payload_reminders(hide: set[str]) -> tuple[list, int]:
    """(where, "", rule, text) of the page-level reminders (warn_payload, on the internal page), and how many were on
    hidden facts."""
    from twmemokit.facts_export import EVENTS_DIR, load_config
    from twmemokit.posts import open_store
    from twmemokit.facts_data import facts_payload
    from twmemokit.facts_lint import warn_payload
    store = open_store(load_config())

    def post_text(pid):
        r = store.get(pid)
        return " ".join(t for t in (r.caption, r.ocr_text) if t) if r else ""
    payload = facts_payload(FC, EVENTS_DIR, post_text=post_text, mode="internal")
    rows, skipped = [], 0
    from twmemokit import paths
    from twmemokit.facts_data import load_redact
    for where, w, text in warn_payload(payload, load_redact(paths.REDACT)):
        if is_hidden(where, hide):
            skipped += 1
        else:
            rows.append((where, "", w, text))
    return rows, skipped


def promoted_new() -> tuple[list, int]:
    """Promoted reminders across all reports, facts and the page that are not in the baseline (the public export
    stops on them), and how many are in it."""
    from twmemokit import lint_baseline
    hide = hidden_keys()
    rows = []
    for p in sorted(x for x in FC.glob("*.json") if x.stem != "policies"):
        r = json.loads(p.read_text())
        if isinstance(r, dict) and not report_hidden(r, p.stem, hide):
            rows += [(p.stem, *w) for w in warn_report(r)]
    rows += payload_reminders(hide)[0]
    rows = [x for x in rows if lint_baseline.promoted(x[2])]
    new = lint_baseline.over(rows, lint_baseline.load())
    return new, len(rows) - len(new)


def main(ids):
    from twmemokit import lint_baseline
    show_warn, show_style, show_all = "--warn" in ids, "--style" in ids, "--all" in ids
    write_base, prune = "--baseline" in ids, "--prune" in ids
    ids = [i for i in ids if i not in ("--warn", "--style", "--all", "--baseline", "--prune")]
    if write_base and (ids or show_all):
        print("--baseline covers everything: no report ids, no --all")
        return 2
    hide = set() if show_all else hidden_keys()     # reminders on what the public page leaves out are skipped
    skipped = 0
    style = []
    public = public_accounts(load_people(PEOPLE_PATH)[0])
    reminders = []
    files = [FC / f"{i}.json" for i in ids] if ids else sorted(p for p in FC.glob("*.json") if p.stem != "policies")
    n = 0
    for p in files:
        r = json.loads(p.read_text())
        if not isinstance(r, dict):
            continue
        for field, rule, text in lint_report(r) + handles(report_texts(r), public):
            n += 1
            print(f"{p.stem}  {field}  [{rule}]  {text[:120]}")
        for st in r.get("statements") or []:
            for x in off_list_topics(st.get("region_topics")):
                n += 1
                print(f"{p.stem}  statements[{st.get('id')}].region_topics  [子分類不在名單]  {x}")
        if report_hidden(r, p.stem, hide):
            skipped += len(warn_report(r)) + len(style_report(r))
            continue
        reminders += [(p.stem, *w) for w in warn_report(r)]
        style += [(p.stem, *w) for w in style_report(r)]
    if not ids:
        for key, f in (json.loads(FACTS_FILE.read_text()) if FACTS_FILE.exists() else {}).items():
            for field, rule, text in lint_fact(f):
                n += 1
                print(f"facts:{key}  {field}  [{rule}]  {text[:120]}")
            for x in off_list_topics(f.get("region_topics")):
                n += 1
                print(f"facts:{key}  region_topics  [子分類不在名單]  {x}")
            if is_hidden(key, hide):
                skipped += len(warn_fact(f))
                continue
            reminders += [(f"facts:{key}", *w) for w in warn_fact(f)]
    if not ids:                                 # page-level rules the public export blocks on (網傳列攻擊用語, 判定不一致…):
        from twmemokit.facts_export import EVENTS_DIR as EV, load_config   # they need the built page with posts
        from twmemokit.posts import open_store
        from twmemokit.facts_data import facts_payload as build                       # matched by their text, as the export does
        from twmemokit.facts_lint import lint_payload
        idx = open_store(load_config())

        def ptext(pid):
            rec = idx.get(pid)
            return " ".join(t for t in (rec.caption, rec.ocr_text) if t) if rec else ""
        for where, rule, text in lint_payload(build(FC, EV, post_text=ptext, mode="public")):
            n += 1
            print(f"page:{where}  [{rule}]  {text[:120]}")
    if show_warn:                               # claims taken from someone else's comment in a screenshot (§1)
        reminders += screenshot_reminders(files)
    if not ids:                                 # page-level checks need the built page (post matching, all reports)
        rows, k = payload_reminders(hide)
        reminders += rows
        skipped += k
    # promoted reminders (lint_baseline.py): beyond the baseline they are issues
    promoted = [x for x in reminders if lint_baseline.promoted(x[2])]
    if write_base:
        c = lint_baseline.counts(promoted)
        c = lint_baseline.prune(c, lint_baseline.load()) if prune else c
        lint_baseline.save(c)
        print(f"baseline: {sum(c.values())} promoted reminders written to {paths.LINT_BASELINE}"
              + (" (pruned: fixed ones dropped, none added)" if prune else ""))
        return 0
    new = lint_baseline.over(promoted, lint_baseline.load())
    for where, field, w, text in new:
        n += 1
        print(f"{where}  {field}  [{w}（基準線外）]  {text[:120]}")
    todo = len(promoted) - len(new)
    if show_warn:
        for where, field, w, text in reminders:
            print(f"{where}  {field}  [提醒 {w}]  {text[:120]}")
    if show_style:
        for where, field, w, text in style:
            print(f"{where}  {field}  [{w}]  {text[:120]}")
    print((f"{n} issues" if n else "no issues") + (f"; 基準線待辦 {todo}" if todo else "") + f"; {len(reminders)} reminders" + by_kind(reminders) + ("" if show_warn else " (--warn lists them)")
          + f"; {len(style)} style reminders" + ("" if show_style else " (--style lists them)")
          + (f"; {skipped} on hidden facts skipped (--all lists them)" if skipped else ""))
    return 1 if n else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
