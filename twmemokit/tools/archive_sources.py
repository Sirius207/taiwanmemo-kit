"""Internet Archive copies of the sources (D25): find an existing archive.org snapshot for every source URL and,
when archive.submit is on (or an archive.org key is in .env), ask Save Page Now for the missing ones; the links go
into the reports as archive_url, shown beside each source as 「存檔」.

    uv run python -m twmemokit.tools.archive_sources --all --out <results.json>          # look up (and submit)
    uv run python -m twmemokit.tools.archive_sources --sample 50 --out <results.json>
    uv run python -m twmemokit.tools.archive_sources --apply <results.json>              # write archive_url into reports

    uv run python -m twmemokit.tools.archive_sources --status <results.json>           # how a run is going (or went)

Lookups and captures are rate-limited and resumable (<results>.pending.json); 429s back off. While it runs, the tool
keeps <results>.status.json up to date: counts so far, and every archive.org error by kind (HTTP 500, 502, 503, 504,
520, 429, timeouts…) with the last ones — so a run in the background can be checked for server errors at any time,
and each 5xx is also printed as it happens.
"""
from __future__ import annotations
import argparse, json, random, re, sys, threading, time
import urllib.error, urllib.parse, urllib.request
from collections import defaultdict
from pathlib import Path

from twmemokit import paths, settings

ROOT = paths.ROOT
ARCH = paths.TIMELINE / "archive"
SOCIAL = re.compile(r"threads\.(com|net)/|instagram\.com/|facebook\.com/|//(www\.)?(x|twitter)\.com/")   # posts are what gets checked, not sources: never sent to archive.org
FRAGILE = ("yahoo.com", "today.line.me", "mirrormedia.mg", "udn.com", "storm.mg", "nextapple.com", "setn.com")


def public_source_urls() -> list[str]:
    from twmemokit import factcheck
    from twmemokit.facts_data import facts_payload
    from twmemokit.timeline_build import EVENTS_DIR
    d = facts_payload(factcheck.FACTCHECK_DIR, EVENTS_DIR, mode="public")
    return sorted({s["url"] for f in d["facts"] for s in f["sources"] if s.get("url", "").startswith("http")})


def report_urls(skip_archived: bool = True) -> list[str]:
    """Every evidence URL in every report (what the 存檔 links can attach to)."""
    urls, done = set(), set()
    for f in (paths.FACTCHECKS).glob("*.json"):
        try:
            r = json.loads(f.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        if not isinstance(r, dict):
            continue
        for c in r.get("claims") or []:
            for e in c.get("evidence") or []:
                u = e.get("url") or ""
                if u.startswith("http"):
                    (done if e.get("archive_url") else urls).add(u)
        for st in r.get("statements") or []:                 # sources cited by a fact statement only
            urls.update(u for u in st.get("evidence") or [] if isinstance(u, str) and u.startswith("http"))
    try:                                                     # and by the fact ledger (timeline/facts.json)
        ledger = json.loads((paths.FACTS).read_text(encoding="utf-8")) if paths.FACTS.exists() else {}
        urls.update(u for f in (ledger.values() if isinstance(ledger, dict) else ledger) if isinstance(f, dict)
                    for u in f.get("evidence") or [] if isinstance(u, str) and u.startswith("http"))
    except (OSError, ValueError):
        pass
    return sorted(urls - done) if skip_archived else sorted(urls | done)


def apply(results_file: Path) -> None:
    """Write each found archive_url into every report evidence entry with that URL."""
    from twmemokit.locks import save_lock
    found = {r["url"]: r["archive_url"] for r in json.loads(results_file.read_text(encoding="utf-8")) if r.get("archive_url")}
    now, n_rep, n_ev = time.strftime("%Y-%m-%dT%H:%M:%S"), 0, 0
    with save_lock():
        for f in (paths.FACTCHECKS).glob("*.json"):
            try:
                r = json.loads(f.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                continue
            if not isinstance(r, dict):
                continue
            hit = 0
            for c in r.get("claims") or []:
                for e in c.get("evidence") or []:
                    if e.get("url") in found and not e.get("archive_url"):
                        e["archive_url"] = found[e["url"]]; hit += 1
            if hit:
                r["revisions"] = (r.get("revisions") or []) + [{"date": now, "change": f"來源補上 Internet Archive 存檔連結（{hit} 筆）", "record": True}]
                f.write_text(json.dumps(r, ensure_ascii=False, indent=2), encoding="utf-8")
                n_rep += 1; n_ev += hit
    print(f"applied {len(found)} archive urls: {n_ev} evidence entries in {n_rep} reports")


def sample(urls: list[str], n: int, seed: int = 7) -> list[str]:
    """Spread over outlets, fragile ones first: one per host in turn until n."""
    by = defaultdict(list)
    for u in urls:
        by[urllib.parse.urlparse(u).netloc.replace("www.", "")].append(u)
    rnd = random.Random(seed)
    for v in by.values():
        rnd.shuffle(v)
    hosts = sorted(by, key=lambda h: (not any(f in h for f in FRAGILE), -len(by[h])))
    out = []
    while len(out) < n and any(by.values()):
        for h in hosts:
            if by[h] and len(out) < n:
                out.append(by[h].pop())
    return out


def _bot_ua() -> str:
    """archive.org asks tools to say who they are: the site's address and contact (config.yaml site:), when set."""
    s = settings.site()
    who = "; ".join(x for x in (f"+{s['url']}" if s["url"] else "", s["contact"]) if x)
    return "twmemokit-archiver/1.0" + (f" ({who})" if who else "")


BOT_UA = _bot_ua()


def _get(url: str, timeout: int = 60):
    req = urllib.request.Request(url, headers={"User-Agent": BOT_UA})
    return urllib.request.urlopen(req, timeout=timeout)


class RateLimited(Exception):
    """archive.org kept answering 429: stop the run (results so far are saved) instead of risking a longer block."""


_limited = {"n": 0, "total": 0}                             # 429s in a row, and in all, across all requests

# the run's progress for --status (<results>.status.json): written after every outcome, read by another process
STATUS: dict = {}
_status_file: Path | None = None
_status_lock = threading.Lock()


def _kind(how: str) -> str:
    """An error's kind for the counts: 「HTTP 503」 for any status code, else a short name."""
    m = re.search(r"HTTP (\d{3})", how)
    if m:
        return f"HTTP {m.group(1)}"
    for word, kind in (("service-unavailable", "HTTP 503"), ("bad-gateway", "HTTP 502"), ("gateway-timeout", "HTTP 504"),
                       ("Timeout", "timeout"), ("timed out", "timeout"), ("rate limited", "429"), ("URLError", "network")):
        if word in how:
            return kind
    return "other"


def _status_save() -> None:
    if _status_file is None:
        return
    STATUS["updated"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    tmp = _status_file.with_suffix(".tmp")
    tmp.write_text(json.dumps(STATUS, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(_status_file)


def status_start(out: Path, todo: int) -> None:
    global _status_file
    _status_file = out.with_suffix(".status.json")
    STATUS.clear()
    STATUS.update({"pid": __import__("os").getpid(), "started": time.strftime("%Y-%m-%dT%H:%M:%S"), "state": "running",
                   "phase": "lookup", "todo": todo, "checked": 0, "existing": 0, "saved": 0, "save_failed": 0,
                   "errors": {}, "last_errors": [], "stopped": ""})
    _status_save()


def note(**counts) -> None:
    """Add to the run's counters (checked=1, saved=1…) or set fields (phase=…, state=…, stopped=…)."""
    with _status_lock:
        for k, v in counts.items():
            STATUS[k] = STATUS.get(k, 0) + v if isinstance(v, int) and not isinstance(v, bool) and k != "todo" else v
        _status_save()


def note_error(how: str, url: str = "", stage: str = "") -> None:
    """Count one archive.org error by kind and keep the last 20; a 5xx is also printed at once."""
    kind = _kind(how)
    with _status_lock:
        STATUS.setdefault("errors", {})[kind] = STATUS.get("errors", {}).get(kind, 0) + 1
        STATUS.setdefault("last_errors", []).append({"time": time.strftime("%H:%M:%S"), "stage": stage, "kind": kind,
                                                    "how": how[:80], "url": url[:120]})
        STATUS["last_errors"] = STATUS["last_errors"][-20:]
        _status_save()
    if kind.startswith("HTTP 5"):
        print(f"  archive.org {kind} ({stage}): {url[:70]}", flush=True)


def show_status(results_file: Path) -> str:
    """A few lines on the run that writes results_file: running or not, counts, and the server errors."""
    f = Path(results_file).with_suffix(".status.json")
    if not f.exists():
        return f"no status file ({f.name}): the run started before status files existed, or never ran"
    st = json.loads(f.read_text(encoding="utf-8"))
    alive = st.get("state") == "running"
    if alive:
        try:
            __import__("os").kill(int(st.get("pid") or 0), 0)
        except (OSError, ValueError):
            alive = False
    state = "running" if alive else ("ended without finishing (killed?)" if st.get("state") == "running" else st.get("state"))
    errs = st.get("errors") or {}
    five = sum(n for k, n in errs.items() if k.startswith("HTTP 5"))
    lines = [f"{state} · started {st.get('started')} · updated {st.get('updated')} · phase {st.get('phase')}",
             f"checked {st.get('checked')}/{st.get('todo')} · existing {st.get('existing')} · saved {st.get('saved')} · "
             f"save failed {st.get('save_failed')}",
             f"server errors (5xx): {five}" + (f" — {', '.join(f'{k} ×{n}' for k, n in sorted(errs.items()))}" if errs else " — none")]
    if st.get("stopped"):
        lines.append(f"stopped: {st['stopped']}")
    for e in (st.get("last_errors") or [])[-5:]:
        lines.append(f"  {e['time']} {e['kind']} ({e['stage']}) {e['how'][:40]} {e['url'][:60]}")
    return "\n".join(lines)


def _backoff(e: urllib.error.HTTPError, what: str) -> None:
    """Wait after a 429. Lookups: Retry-After, else 1, 2, 3, 4 minutes; the fifth in a row stops the run.
    Saves (Save Page Now limits anonymous captures much harder): 5 minutes; the second in a row stops the run."""
    _limited["n"] += 1
    _limited["total"] += 1
    note_error("HTTP 429", "", what)
    if _limited["n"] > (1 if what == "save" else 4):
        raise RateLimited(what)
    wait = int(e.headers.get("Retry-After") or 0) or (300 if what == "save" else 60) * _limited["n"]
    print(f"  429 from archive.org ({what}); waiting {wait}s", flush=True)
    time.sleep(wait)


def existing(url: str) -> str | None:
    """The newest snapshot URL, "" when there is none, None when archive.org could not be asked (rate limit,
    network). The availability API answers 429 when queried fast, so back off and retry."""
    # CDX: the newest capture that returned 200 (the wayback/available endpoint rate-limits much sooner)
    q = ("https://web.archive.org/cdx/search/cdx?output=json&limit=-1&filter=statuscode:200&fl=timestamp,original&url="
         + urllib.parse.quote(url, safe=""))
    for attempt in range(6):
        try:
            with _get(q, 30) as r:
                rows = json.load(r)
            _limited["n"] = 0
            if len(rows) < 2:
                return ""
            ts, orig = rows[-1]
            return f"https://web.archive.org/web/{ts}/{orig}"
        except urllib.error.HTTPError as e:
            if e.code == 429:
                _backoff(e, "lookup")
                continue
            note_error(f"lookup failed: HTTP {e.code}", url, "lookup")
            if e.code in (502, 503, 504):
                time.sleep(15 * (attempt + 1))
                continue
            return None
        except Exception as e:                              # noqa: BLE001 - network hiccup: retry
            note_error(f"lookup failed: {type(e).__name__}: {str(e)[:60]}", url, "lookup")
            time.sleep(5 * (attempt + 1))
    return None


SAVE_TIMEOUT = 120                                          # seconds to wait for one Save Page Now capture
SPN2_WORKERS = 3                                            # captures at once with an archive.org account
# failures on archive.org's side or the network's, not the site's: not counted toward SKIP_AFTER
TRANSIENT = ("URLError", "TimeoutError", "gateway-timeout", "service-unavailable", "bad-gateway", "no-request",
             "error:unknown", "job still pending", "rate limited", "HTTP 5")


def transient(how: str) -> bool:
    return any(t in how for t in TRANSIENT)


def _ia_auth() -> str:
    """'LOW access:secret' from IA_ACCESS_KEY / IA_SECRET_KEY in the git-ignored .env (an archive.org account's API
    keys, https://archive.org/account/s3.php), or "" — then saving falls back to anonymous Save Page Now."""
    import os
    keys = {k: os.environ[k] for k in ("IA_ACCESS_KEY", "IA_SECRET_KEY") if os.environ.get(k)}
    dot = paths.ENV_FILE
    if len(keys) < 2 and dot.exists():
        for line in dot.read_text().splitlines():
            k, sep, v = line.strip().removeprefix("export ").partition("=")
            if sep and k in ("IA_ACCESS_KEY", "IA_SECRET_KEY"):
                keys[k] = v.strip().strip('"').strip("'")
    return f"LOW {keys['IA_ACCESS_KEY']}:{keys['IA_SECRET_KEY']}" if len(keys) == 2 else ""


_slot_lock = threading.Lock()                               # one submission at a time, each after a free slot


def _wait_for_slot(head: dict, limit: float = 600) -> None:
    """Block until the account has a free capture slot (/save/status/user 'available' > 0). archive.org frees a slot
    some seconds after a job finishes, and a submission without one is answered with 429."""
    end = time.time() + limit
    while time.time() < end:
        req = urllib.request.Request(f"https://web.archive.org/save/status/user?_t={time.time():.0f}", headers=head)
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                if int(json.load(r).get("available", 0)) > 0:
                    return
        except Exception:                                   # noqa: BLE001 - cannot ask: wait and try again
            pass
        time.sleep(10)


def spn2(url: str, auth: str) -> tuple[str, str]:
    """Save Page Now 2 with an account: submit a capture job, then poll its status. (archive url, how)."""
    head = {"User-Agent": BOT_UA, "Accept": "application/json", "Authorization": auth}
    last = "save failed: rate limited"
    for _ in range(4):
        _slot_lock.acquire()
        _wait_for_slot(head)
        req = urllib.request.Request("https://web.archive.org/save", headers=head, method="POST",
                                     data=urllib.parse.urlencode({"url": url}).encode())
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                job = json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 429:
                _slot_lock.release()
                _backoff(e, "save")
                continue
            _slot_lock.release()
            return "", f"save failed: HTTP {e.code}"
        except Exception as e:                              # noqa: BLE001 - connection reset etc.: try again
            _slot_lock.release()
            last = f"save failed: {type(e).__name__}: {str(e)[:60]}"
            time.sleep(20)
            continue
        time.sleep(3)                                       # let the new job take its slot before the next check
        _slot_lock.release()
        if job.get("job_id"):
            break
        msg = str(job.get("message") or job.get("status_ext") or job)[:80]
        if "session" in msg.lower() or "concurrent" in msg.lower():   # too many jobs at once: wait for a slot
            time.sleep(30)
            continue
        if "daily" in msg.lower():
            raise RateLimited("save: daily capture limit")
        return "", f"save failed: {msg}"
    else:
        return "", last
    end = time.time() + max(SAVE_TIMEOUT, 180)
    while time.time() < end:                                # captures take seconds to a few minutes
        time.sleep(6)
        req = urllib.request.Request(f"https://web.archive.org/save/status/{job['job_id']}", headers=head)
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                st = json.load(r)
        except Exception:                                   # noqa: BLE001 - status check hiccup: ask again
            continue
        if st.get("status") == "success":
            _limited["n"] = 0
            return f"https://web.archive.org/web/{st['timestamp']}/{st.get('original_url') or url}", "saved"
        if st.get("status") == "error":
            ext = str(st.get("status_ext") or st.get("message") or "error")
            if "daily" in ext:
                raise RateLimited("save: daily capture limit")
            return "", f"save failed: {ext[:60]}"
    return "", "save failed: job still pending"


def wayback(url: str, check: bool = True) -> tuple[str, str]:
    """(archive url, how): an existing snapshot if there is one, else a new Save Page Now capture.
    check=False skips the existing-snapshot question (the caller already knows there is none)."""
    if check:
        try:
            with _get("https://archive.org/wayback/available?url=" + urllib.parse.quote(url, safe=""), 30) as r:
                snap = json.load(r).get("archived_snapshots", {}).get("closest") or {}
            if snap.get("available") and snap.get("url"):
                return snap["url"].replace("http://", "https://", 1), "existing"
        except urllib.error.HTTPError as e:
            if e.code == 429:
                _backoff(e, "availability")
        except Exception:                                   # noqa: BLE001 - fall through to saving
            pass
    for _ in range(3):
        try:
            with _get("https://web.archive.org/save/" + url, SAVE_TIMEOUT) as r:
                final = r.geturl()
                loc = r.headers.get("Content-Location") or ""
            _limited["n"] = 0
            if loc.startswith("/web/"):
                return "https://web.archive.org" + loc, "saved"
            if "/web/" in final:
                return final, "saved"
            return "", "save: no snapshot url"
        except urllib.error.HTTPError as e:
            if e.code == 429:
                _backoff(e, "save")
                continue
            return "", f"save failed: HTTP {e.code}"
        except Exception as e:                              # noqa: BLE001
            return "", f"save failed: {type(e).__name__}: {str(e)[:80]}"
    return "", "save failed: rate limited"


SKIP_AFTER = 2                                              # failed saves before a URL is left alone
BLOCKED_AFTER = 8                                           # HTTP 520s in a row, on different sites: saving is blocked


def lookup_and_save(urls: list[str], results: list, seen: set, out: Path, delay: float, save_delay: float = 30,
                    minutes: float = 0) -> None:
    """--no-local: pass 1 asks CDX for an existing snapshot, pass 2 saves the ones without (Save Page Now).
    <out>.pending.json remembers the URLs pass 1 found without a snapshot, so a resumed run goes straight to saving
    them, and how often each save failed: a URL archive.org could not capture SKIP_AFTER times is skipped."""
    pend_file = out.with_suffix(".pending.json")
    pend = json.loads(pend_file.read_text(encoding="utf-8")) if pend_file.exists() else {}
    def save_pend():
        pend_file.write_text(json.dumps(pend, ensure_ascii=False, indent=1), encoding="utf-8")
    missing, unknown = [u for u in urls if u in pend], []
    todo = [u for u in urls if u not in pend]
    if missing:
        print(f"  {len(missing)} known to have no snapshot (from {pend_file.name}): not looked up again", flush=True)
    for i, u in enumerate(todo, 1):                          # pass 1: existing snapshots, one at a time
        arch = existing(u)
        note(checked=1, **({"existing": 1} if arch else {}))
        if arch:
            results.append({"url": u, "archive_url": arch, "wayback": "existing"})
        elif arch == "":
            missing.append(u)
            pend[u] = {"failed": 0}
        else:
            unknown.append(u)                                # could not ask: left for the next run
        time.sleep(delay)
        if i % 10 == 0:
            out.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
            save_pend()
            print(f"  checked {i}/{len(todo)}, existing {len(results) - len(seen)}, no snapshot {len(missing)}, unknown {len(unknown)}", flush=True)
    out.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    save_pend()
    skipped = [u for u in missing if pend.get(u, {}).get("failed", 0) >= SKIP_AFTER]
    missing = [u for u in missing if u not in skipped]
    note(phase="save", todo_save=len(missing))
    print(f"pass 1 done: {len(missing)} to save, {len(skipped)} skipped (failed {SKIP_AFTER}+ times), "
          f"{len(unknown)} unknown (rerun later); saving one every {save_delay:.0f}s", flush=True)
    if missing and not submit_allowed():
        print(f"archive.submit is off: {len(missing)} source(s) have no archive.org copy and were not submitted "
              "(set archive.submit: true in config.yaml, or add IA_ACCESS_KEY / IA_SECRET_KEY to .env)", flush=True)
        return
    end = time.time() + minutes * 60 if minutes else 0
    if (auth := _ia_auth()):
        return _save_with_account(missing, results, pend, out, save_pend, end, minutes, auth)
    streak: list[str] = []                                   # URLs of the current run of HTTP 520s
    for i, u in enumerate(missing, 1):                       # pass 2: Save Page Now, rate-limited
        if end and time.time() > end:
            print(f"time limit ({minutes:.0f} min) reached after {i - 1} saves; rerun to continue", flush=True)
            break
        before = _limited["total"]
        try:
            arch, how = wayback(u, check=False)
        finally:
            if _limited["total"] > before:                       # hit a 429 on the way: slower from now on
                save_delay += 15
        if arch:
            results.append({"url": u, "archive_url": arch, "wayback": how})
            pend.pop(u, None)
            streak = []
            note(saved=1)
        else:
            note(save_failed=1)
            note_error(how, u, "save")
        if not arch and how != "save failed: rate limited":
            pend.setdefault(u, {"failed": 0})["failed"] += 1
            streak = streak + [u] if how == "save failed: HTTP 520" else []
            if len(streak) >= BLOCKED_AFTER and len({urllib.parse.urlsplit(x).hostname for x in streak}) >= 4:
                # Save Page Now answers 520 ("Job failed") for every site once it stops taking our captures (an
                # anonymous daily limit, it seems): not these sites' fault, so do not count these as failures
                for x in streak:
                    pend[x]["failed"] -= 1
                out.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
                save_pend()
                note(state="stopped", stopped=f"{len(streak)} saves in a row failed with HTTP 520 on different sites")
                print(f"  stopped: {len(streak)} saves in a row failed with HTTP 520 on different sites — Save Page Now "
                      "is not taking captures right now (not counted as failures); try again later", flush=True)
                return
        out.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
        save_pend()
        print(f"  [{i}/{len(missing)}] {how[:40]} {u[:70]}", flush=True)
        time.sleep(save_delay)


def _save_with_account(missing, results, pend, out, save_pend, end, minutes, auth) -> None:
    """Pass 2 with an archive.org account: SPN2_WORKERS captures at once (the account's limit), no fixed gap."""
    from concurrent.futures import ThreadPoolExecutor, FIRST_COMPLETED, wait
    print(f"  saving with the archive.org account, {SPN2_WORKERS} at a time", flush=True)
    queue, running, n = list(missing), {}, 0
    with ThreadPoolExecutor(SPN2_WORKERS) as pool:
        while queue or running:
            while queue and len(running) < SPN2_WORKERS and not (end and time.time() > end):
                u = queue.pop(0)
                running[pool.submit(spn2, u, auth)] = u
                time.sleep(2)                                # do not submit in one burst
            if not running:
                print(f"time limit ({minutes:.0f} min) reached after {n} saves; rerun to continue", flush=True)
                break
            done, _ = wait(running, return_when=FIRST_COMPLETED)
            for f in done:
                u = running.pop(f)
                arch, how = f.result()                       # RateLimited propagates: main saves and stops
                n += 1
                if arch:
                    results.append({"url": u, "archive_url": arch, "wayback": how})
                    pend.pop(u, None)
                    note(saved=1)
                else:
                    note(save_failed=1)
                    note_error(how, u, "save")
                if not arch and not transient(how):
                    pend.setdefault(u, {"failed": 0})["failed"] += 1
                out.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
                save_pend()
                print(f"  [{n}/{len(missing)}] {how[:40]} {u[:70]}", flush=True)


def submit_allowed() -> bool:
    """New captures only when asked for (D25): archive.submit: true in config.yaml, or an archive.org account's key."""
    return bool(settings.archive()["submit"]) or bool(_ia_auth())


def main() -> None:
    ap = argparse.ArgumentParser(description="Find (and, when enabled, request) Internet Archive copies of the sources.")
    ap.add_argument("--sample", type=int, default=0)
    ap.add_argument("--urls")
    ap.add_argument("--all", action="store_true", help="every report evidence URL without an archive_url yet")
    ap.add_argument("--out")
    ap.add_argument("--no-local", action="store_true", help="kept for old commands; archive.org links are all this tool makes")
    ap.add_argument("--delay", type=float, default=3.0, help="seconds between archive.org lookups")
    ap.add_argument("--save-delay", type=float, default=30.0, help="seconds between Save Page Now captures (grows after a 429)")
    ap.add_argument("--save-timeout", type=float, default=120.0, help="seconds to wait for one capture before giving up")
    ap.add_argument("--minutes", type=float, default=0, help="stop saving after this many minutes (0: no limit)")
    ap.add_argument("--apply", help="write archive_url from this results file into the reports")
    ap.add_argument("--status", help="how the run writing this results file is going (counts, server errors)")
    a = ap.parse_args()
    if a.status:
        return print(show_status(Path(a.status)))
    if a.apply:
        return apply(Path(a.apply))
    urls = (Path(a.urls).read_text().split() if a.urls else report_urls() if a.all
            else sample(public_source_urls(), a.sample))
    if not a.out:
        sys.exit("--out is required")
    out = Path(a.out)
    results = json.loads(out.read_text(encoding="utf-8")) if out.exists() else []
    seen = {r["url"] for r in results}
    urls = [u for u in urls if u not in seen and not SOCIAL.search(u)]   # resumable; social posts are skipped
    print(f"{len(urls)} urls to do ({len(seen)} already in {out.name})", flush=True)
    status_start(out, len(urls))
    try:
        global SAVE_TIMEOUT
        SAVE_TIMEOUT = a.save_timeout
        lookup_and_save(urls, results, seen, out, a.delay, a.save_delay, a.minutes)
        if STATUS.get("state") == "running":
            note(state="finished")
    except RateLimited as e:
        note(state="stopped", stopped=f"archive.org kept answering 429 ({e})")
        out.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
        sys.exit(f"stopped: archive.org kept answering 429 ({e}); {len(results)} results saved in {out.name}. "
                 "Wait an hour or more, then rerun the same command; it resumes.")


if __name__ == "__main__":
    main()
