"""Evidence source tiers by outlet (principles §2.2): the tier follows the outlet,
not the story, and one outlet has one tier in every report. Applied when a report is saved and when
reports are shown, so a checker's per-report guess can't drift (e.g. 自由時報 written as B)."""
from __future__ import annotations
import re
from urllib.parse import urlparse

from twmemokit import profile

# the outlet lists come from the profile (twmemokit/profiles/<profile>/sources.yaml)
_S = profile.data("sources")
A_DOMAINS, B_DOMAINS, C_DOMAINS, D_DOMAINS = (set(_S.get(k) or ()) for k in ("a", "b", "c", "d"))
CHINA_OFFICIAL = set(_S.get("china_official") or ())
GOV = re.compile(_S.get("gov_pattern") or r"\.gov$")
# wire stories reposted on another outlet's site (profile `republished`): [(URL regex, name to show)]
REPUBLISHED = [(re.compile(x["pattern"]), x["name"]) for x in _S.get("republished") or [] if x.get("pattern") and x.get("name")]
D_ROLE = "參考"


def _host(url: str) -> str:
    try:
        return (urlparse(url).hostname or "").lower()
    except ValueError:
        return ""


def _match(host: str, domains: set[str]) -> bool:
    return any(host == d or host.endswith("." + d) for d in domains)


def republished_name(url: str) -> str:
    """The name to show for a wire story reposted on another outlet's site (「華視（中央社稿）」), or ""."""
    return next((name for pat, name in REPUBLISHED if pat.search(url or "")), "")


def tier_for(url: str, current: str | None = None) -> str | None:
    """The outlet's tier when the outlet is known; otherwise the tier the checker wrote (party
    pages, Wikipedia, personal posts, etc. are judged case by case)."""
    h = _host(url)
    if not h:
        return current
    if _match(h, CHINA_OFFICIAL):
        return "中國官方"
    if _match(h, D_DOMAINS):
        return "D"
    if _match(h, A_DOMAINS):
        return "A"
    if _match(h, B_DOMAINS):
        return "B"
    if _match(h, C_DOMAINS):
        return "C"
    if GOV.search(h) and not h.endswith(".gov.cn"):
        return "A"
    return current


def normalize_report(report: dict) -> int:
    """Rewrite evidence tiers in place; returns how many changed."""
    n = 0
    for c in report.get("claims") or []:
        for e in c.get("evidence") or []:
            t = tier_for(e.get("url", ""), e.get("tier"))
            if t != e.get("tier"):
                e["tier"] = t
                n += 1
            if (t == "D" and e.get("role") not in (D_ROLE, "被查核對象")   # the source being checked stays so
                    and _match(_host(e.get("url", "")), D_DOMAINS)):
                e["role"] = D_ROLE                     # a D outlet is reference, not support or rebuttal
                n += 1
    return n
