"""Take a fact off the public site fast (principle violations reported via the 錯誤回報 / 協作覆核 forms,
or found by privacy_lint.py), and log it so the rule can be fed back into generation.

  uv run python -m twmemokit.tools.takedown KEY --category minor --source report --note "國中生姓名與學校"
  uv run python -m twmemokit.tools.takedown --list            # open takedowns (hidden, not yet fixed)
  uv run python -m twmemokit.tools.takedown --fixed KEY --rule "姓氏加未成年"   # after the text is rewritten
  uv run python -m twmemokit.tools.takedown --declined KEY --source complaint --checked "公司登記、FJUD" --note "要求撤下詐騙手法說明；有判決支持，不撤"
  # a request that was checked and not acted on is logged too (principles §9.7)

Writes: tools/facts/public-hide.txt (one line, reason after #) and tools/facts/takedown-log.jsonl.
Never write the personal detail itself into --note: say what kind of detail, not the detail.
Deploying is a separate, human-approved step (scripts/deploy_pages.sh)."""
import argparse, json, sys
from datetime import datetime, timezone, timedelta
from twmemokit import paths

ROOT = paths.ROOT
HIDE = paths.HIDE
LOG = paths.TAKEDOWN_LOG
FACTS = paths.FACTS
TPE = timezone(timedelta(hours=8))

CATEGORIES = {   # form option → (short label, principle section)
    "identity": ("一般人身分", "§9.1"),
    "minor": ("未成年", "§9.2"),
    "suicide": ("自殺／死亡細節", "§9.3"),
    "health": ("健康狀況", "§9.3"),
    "victim": ("性犯罪被害人", "§9.1"),
    "accused": ("未定讞被告／指控寫成定論", "§9.1 §9.4"),
    "poll": ("選舉民調", "§9.5"),
    "reputation": ("名譽申訴", "§9.7"),
    "dispute": ("事實有疑慮，查證中", "§9.7"),
    "other": ("其他", ""),
}


def known_keys():
    keys = set()
    if FACTS.exists():
        keys |= set(json.loads(FACTS.read_text()))
    for exported in paths.EXPORTS.glob("*/data/facts.json"):          # keys on any exported site (public, review …)
        d = json.loads(exported.read_text())
        keys |= {f.get("key") for f in (d.get("facts") or []) + (d.get("unverified") or [])}
    return keys


def hidden_keys():
    return {l.split("#", 1)[0].strip() for l in HIDE.read_text().splitlines() if l.split("#", 1)[0].strip()}


def log(entry):
    with LOG.open("a") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")


def entries():
    return [json.loads(l) for l in LOG.read_text().splitlines() if l.strip()] if LOG.exists() else []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("key", nargs="?")
    ap.add_argument("--category", choices=CATEGORIES)
    ap.add_argument("--source", choices=["report", "review", "lint", "self", "complaint"], default="report",
                    help="complaint = a letter or e-mail from the person, a lawyer or a company (principles §9.7)")
    ap.add_argument("--note", default="")
    ap.add_argument("--checked", default="", help="how the request was verified: sender, attachments, records searched")
    ap.add_argument("--declined", metavar="KEY", help="log a request that was checked and not acted on")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--fixed", metavar="KEY")
    ap.add_argument("--rule", default="", help="privacy_lint rule name added or matched for this case")
    a = ap.parse_args()
    now = datetime.now(TPE).isoformat(timespec="minutes")

    if a.list:
        done = {e["key"] for e in entries() if e.get("action") == "fixed"}
        for e in entries():
            if e.get("action") == "hidden" and e["key"] not in done:
                print(f'{e["at"]}  {e["key"]}  {e["category"]}  ({e["source"]})  {e.get("note","")}')
        return 0
    if a.declined:
        if not a.note:
            ap.error("--declined needs --note: what was asked and why it was not done")
        log({"at": now, "action": "declined", "key": a.declined, "source": a.source, "checked": a.checked, "note": a.note})
        print(f"logged declined request for {a.declined}")
        return 0
    if a.fixed:
        log({"at": now, "action": "fixed", "key": a.fixed, "rule": a.rule})
        print(f"logged fix for {a.fixed}. Remove it from public-hide.txt only if the rewritten text is OK to publish.")
        return 0
    if not a.key or not a.category:
        ap.error("KEY and --category are required")
    if a.key not in known_keys():
        print(f"unknown fact key: {a.key}", file=sys.stderr)
        return 1
    label, sec = CATEGORIES[a.category]
    if a.key in hidden_keys():
        print(f"{a.key} is already in public-hide.txt — nothing to do")
        return 0
    else:
        line = f"{a.key:<36}# [下架 {now[:10]}] {label}{(' ' + sec) if sec else ''}{('：' + a.note) if a.note else ''}\n"
        text = HIDE.read_text()
        HIDE.write_text(text + ("" if text.endswith("\n") else "\n") + line)
        print(f"added to public-hide.txt: {line.strip()}")
    if a.source == "complaint" and not a.checked:
        print("note: a complaint should say what was verified (--checked); principles §9.7", file=sys.stderr)
    log({"at": now, "action": "hidden", "key": a.key, "category": a.category, "source": a.source, "note": a.note,
         **({"checked": a.checked} if a.checked else {})})
    print("next: export the public version again and redeploy it — target: offline within 24h")
    return 0


if __name__ == "__main__":
    sys.exit(main())
