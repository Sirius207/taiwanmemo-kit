"""Polite fetching for official sites (CLAUDE.md 有禮貌的爬蟲; principles §2.4): an honest user agent that names
the site and its contact (config.yaml site.url / site.contact), robots.txt checked per host before any page, one page
every DELAY seconds (or the site's Crawl-delay if longer), and a host that resets, refuses or answers 403/429/503 is
left alone for the rest of the run. Every tool that reads a government site goes through get() / download().
"""
from __future__ import annotations

import subprocess
import time

from twmemokit import settings


def ua() -> str:
    s = settings.site()
    who = "; ".join(x for x in (f"+{s['url']}" if s["url"] else "", s["contact"]) if x)
    return "twmemokit-research/1.0" + (f" ({who})" if who else "")


DELAY = 3.0
_ROBOTS: dict = {}
_BLOCKED: dict = {}          # host -> why: a reset, refused connection or 403/429/503 stops all requests to it this run
RESET = {7: "連線被拒", 35: "TLS 連線失敗", 52: "伺服器沒有回應", 56: "連線被重設"}   # curl exit codes
STOP_STATUS = {403, 429, 503}


def _curl(url: str, out: str = "-") -> tuple[int, int, bytes]:
    """One request: (curl exit code, HTTP status, body)."""
    r = subprocess.run(["curl", "-s", "-L", "-A", ua(), "--max-time", "40", "-o", out, "-w", "\n%{http_code}", url],
                       capture_output=True)
    body, _, code = r.stdout.rpartition(b"\n")
    return r.returncode, int(code or 0), body


def _block(host: str, why: str) -> None:
    _BLOCKED[host] = why
    print(f"停止連線 {host}：{why}（不換工具或身分再試，改找其他官方出處，§2.4）", flush=True)


def _allowed(url: str) -> tuple[bool, float]:
    """robots.txt per RFC 9309: 2xx is parsed; 4xx means no rules; an unreachable file (network error, 5xx) means
    nothing may be fetched."""
    from urllib.parse import urlparse
    from urllib.robotparser import RobotFileParser
    host = urlparse(url).netloc
    if host in _BLOCKED:
        return False, 0.0
    if host not in _ROBOTS:
        rp = RobotFileParser()
        rc, status, raw = _curl(f"https://{host}/robots.txt")
        if rc or status >= 500:
            _block(host, f"robots.txt 無法讀取（{RESET.get(rc, f'curl {rc}') if rc else status}）")
            return False, 0.0
        text = raw.decode("utf-8", "ignore") if 200 <= status < 300 else ""   # judicial.gov.tw's has a Big5 line
        rp.parse((text if "<html" not in text[:200].lower() else "").splitlines())
        _ROBOTS[host] = rp
    rp = _ROBOTS[host]
    return rp.can_fetch(ua(), url), float(rp.crawl_delay(ua()) or 0)


def _fetch(url: str, out: str = "-") -> bytes | None:
    from urllib.parse import urlparse
    host = urlparse(url).netloc
    ok, delay = _allowed(url)
    if not ok:
        if host not in _BLOCKED:
            print("robots.txt disallows", url, flush=True)
        return None
    for attempt in range(2):                      # one retry, and only for a timeout
        time.sleep(max(DELAY, delay) if attempt == 0 else 10)
        rc, status, body = _curl(url, out)
        if rc in RESET:
            _block(host, RESET[rc])
            return None
        if status in STOP_STATUS:
            _block(host, f"HTTP {status}")
            return None
        if rc == 0 and 200 <= status < 300:
            return body
        if rc != 28:                              # 28 = timeout
            return None
    return None


def _get(url: str) -> str:
    body = _fetch(url)
    return body.decode("utf-8", "replace") if body else ""


def download(url: str, path: str) -> bool:
    """Save one file (a statistics sheet, a PDF) with the same rules as _get."""
    return _fetch(url, path) is not None



get = _get
