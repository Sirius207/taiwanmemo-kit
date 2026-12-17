"""Facts at sensitivity 5 (twmemokit/sensitivity.py) that no person has confirmed (principles §10: 人工確認).

  uv run python -m twmemokit.tools.sens_unconfirmed            # list them, most recent first
  uv run python -m twmemokit.tools.sens_unconfirmed --count    # only the number (deploy prepare prints it)

A fact counts as confirmed when any of its reports carries a human check (a 「人工確認」 revision, `human_checks`,
or `checked_by: human-confirmed`; facts_data._reviews) that no later 「撤回人工確認」 withdrew. Facts left out of the public page (public-hide.txt) are
not counted. Not blocking: the organizer decides whether to confirm, hide or publish them."""
from __future__ import annotations

import sys

from twmemokit import paths
from twmemokit.facts_data import HIDE_FILE, load_hide, public_key

LEVEL = 5


def unconfirmed(payload: dict, hidden: set[str] = frozenset(), level: int = LEVEL) -> list[dict]:
    """Facts of the internal payload at `level` or above with no human 確認 row in their reviews."""
    out = []
    for f in payload.get("facts") or []:
        if f.get("key") in hidden or public_key("f", f.get("key") or "") in hidden:
            continue
        if (f.get("sens") or {}).get("score", 0) < level:
            continue
        if any(r.get("by") == "人工" and r.get("kind") == "確認" for r in f.get("reviews") or []):
            continue
        out.append(f)
    return sorted(out, key=lambda f: f.get("last") or "", reverse=True)


def main(argv: list[str]) -> int:
    from twmemokit.facts_data import facts_payload
    from twmemokit.facts_export import EVENTS_DIR, load_config
    from twmemokit.posts import open_store
    store = open_store(load_config())

    def post_text(pid):
        r = store.get(pid)
        return " ".join(t for t in (r.caption, r.ocr_text) if t) if r else ""
    payload = facts_payload(paths.FACTCHECKS, EVENTS_DIR, post_text=post_text, mode="internal")
    rows = unconfirmed(payload, load_hide(HIDE_FILE))
    if "--count" in argv:
        print(len(rows))
        return 0
    for f in rows:
        why = "、".join(c["label"] for c in (f.get("sens") or {}).get("cats") or [])
        print(f"{f.get('last') or '':10}  {f.get('key')}  [{why}]  {(f.get('text') or '')[:60]}")
    print(f"{len(rows)} facts at sensitivity {LEVEL} without a human check")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
