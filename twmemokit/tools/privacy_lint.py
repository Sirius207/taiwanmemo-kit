"""Scan the built facts payload for wording that principles §9 forbids (general people's identities,
minors, suicide details, health, sexual-crime victims). These rules are coarse on purpose: a hit means
"a human should look", not "this is a violation". Reviewed false positives go in
tools/facts/privacy-ok.txt as `<fact key>  <rule>  # reason`.

  uv run python -m twmemokit.tools.privacy_lint                      # the public export
  uv run python -m twmemokit.tools.privacy_lint --facts path.json    # another payload

Source titles and publishers are skipped (principles §9.1 keep news headlines as published), except for the
rules in PRIVACY_IN_TITLES: a sexual-offence victim's age is not shown even in a headline.
Exit code 1 when an un-allowed hit is found; scripts/deploy_pages.sh prepare stops on it."""
import argparse, json, sys
from pathlib import Path

from twmemokit import paths
from twmemokit.facts_lint import PRIVACY as COMPILED, PRIVACY_IN_TITLES, PRIVACY_RULES as RULES  # one rule list, shared with lint_text.py --warn
from twmemokit.facts_lint import ELECTION_DAY, POLL, POLL_BLACKOUT_DAYS, poll_window

ROOT = paths.ROOT
DEFAULT = paths.EXPORTS / "my-memo-public" / "data" / "facts.json"   # facts_export --mode public writes here
ALLOW = paths.PRIVACY_OK
SKIP_KEYS = {"url", "archive_url", "source_url", "key", "title", "publisher", "date", "tags",
             "color", "verdict", "tier", "checked_at", "updated_at"}


def load_allow(path=ALLOW):
    ok = set()
    if path.exists():
        for line in path.read_text().splitlines():
            line = line.split("#", 1)[0].strip()
            if line:
                key, _, rule = line.partition(" ")
                ok.add((key.strip(), rule.strip()))
    return ok


def strings(x, skip=SKIP_KEYS):
    if isinstance(x, str):
        yield x
    elif isinstance(x, list):
        for v in x:
            yield from strings(v, skip)
    elif isinstance(x, dict):
        for k, v in x.items():
            if k not in skip:
                yield from strings(v, skip)


def scan(payload):
    """[(key, rule, snippet)] — one hit per (fact, rule)."""
    out = []
    for f in (payload.get("facts") or []) + (payload.get("unverified") or []):
        key = f.get("key", "?")
        for rule, pat in COMPILED.items():
            for t in strings(f, SKIP_KEYS - {"title"} if rule in PRIVACY_IN_TITLES else SKIP_KEYS):
                m = pat.search(t)
                if m:
                    out.append((key, rule, t[max(0, m.start() - 25):m.end() + 25].replace("\n", " ")))
                    break
    return out


def poll_scan(payload):
    """[(key, '選前民調', snippet)]: poll numbers about candidates or parties (選罷法 §53)."""
    out = []
    for f in payload.get("facts") or []:
        for t in strings(f):
            if m := POLL.search(t):
                out.append((f.get("key", "?"), "選前民調", t[max(0, m.start() - 25):m.end() + 25].replace("\n", " ")))
                break
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--facts", type=Path, default=DEFAULT)
    ap.add_argument("--today", type=lambda s: __import__("datetime").date.fromisoformat(s), default=None)
    a = ap.parse_args()
    from twmemokit.facts_export import unpack_reports       # an exported data/facts.json writes each report once
    return report(unpack_reports(json.loads(a.facts.read_text())), a.today)


def report(payload: dict, today=None) -> int:
    """Print the hits not in privacy-ok.txt and the §53 poll check; 1 when the export must not go out."""
    allow = load_allow()
    hits = [h for h in scan(payload) if (h[0], h[1]) not in allow]
    for key, rule, snip in hits:
        print(f"{key}  [{rule} {RULES[rule][0]}]  …{snip}…")
    print(f"{len(hits)} privacy hits to review" if hits else "privacy: clean")
    window = poll_window(today)
    polls = [h for h in poll_scan(payload) if (h[0], h[1]) not in allow] if window != "off" else []
    if polls:
        print(f"{'BLOCK' if window == 'block' else 'WARN'}: 選罷法 §53 — no polls about candidates or the election from "
              f"{POLL_BLACKOUT_DAYS} days before {ELECTION_DAY} until polls close. Hide these (tools/facts/public-hide.txt) "
              "or list a non-election poll in privacy-ok.txt as `<key>  選前民調`, then redeploy before the window opens:")
        for key, rule, snip in polls:
            print(f"{key}  [{rule}]  …{snip}…")
    return 1 if hits or (polls and window == "block") else 0


if __name__ == "__main__":
    sys.exit(main())
