"""Judgment links from FJUD (司法院裁判書查詢系統, https://judgment.judicial.gov.tw/FJUD/default.aspx).

FJUD's search is a form: the address bar never changes, so a search can't be shared. The 裁判字號 and 裁判日期 at the top
of a judgment are enough to rebuild its permanent page (data.aspx), which this tool fetches politely and checks.

    uv run python -m twmemokit.tools.fjud "臺灣臺北地方法院 114 年度重訴字第 999 號民事判決" 2026-07-08
    uv run python -m twmemokit.tools.fjud "臺灣新竹地方法院114年度選訴字第999號刑事判決" 民國115年03月17日

Prints the link, the 裁判字號 and 主文 as the page shows them. Summary courts (簡易庭) and some special courts use other
codes: if the page doesn't load, take the link from the result list (right-click the title → copy link) instead.
"""
from __future__ import annotations

import html
import re
import sys
import urllib.parse

from twmemokit import paths
from twmemokit.polite import get as _get
ROOT = paths.ROOT

COURTS = {  # FJUD court codes; the last letter (M 刑事, V 民事, A 行政) is added from the judgment type
    "臺灣臺北地方法院": "TPD", "臺灣新北地方法院": "PCD", "臺灣士林地方法院": "SLD", "臺灣桃園地方法院": "TYD",
    "臺灣新竹地方法院": "SCD", "臺灣苗栗地方法院": "MLD", "臺灣臺中地方法院": "TCD", "臺灣彰化地方法院": "CHD",
    "臺灣南投地方法院": "NTD", "臺灣雲林地方法院": "ULD", "臺灣嘉義地方法院": "CYD", "臺灣臺南地方法院": "TND",
    "臺灣高雄地方法院": "KSD", "臺灣橋頭地方法院": "CTD", "臺灣屏東地方法院": "PTD", "臺灣臺東地方法院": "TTD",
    "臺灣花蓮地方法院": "HLD", "臺灣宜蘭地方法院": "ILD", "臺灣基隆地方法院": "KLD", "臺灣澎湖地方法院": "PHD",
    "福建金門地方法院": "KMD", "福建連江地方法院": "LCD",
    "臺灣高等法院": "TPH", "臺灣高等法院臺中分院": "TCH", "臺灣高等法院臺南分院": "TNH", "臺灣高等法院高雄分院": "KSH",
    "臺灣高等法院花蓮分院": "HLH", "福建高等法院金門分院": "KMH", "最高法院": "TPS",
}
KIND = {"刑事": "M", "民事": "V", "行政": "A"}
CASE = re.compile(r"^(.+?(?:法院|分院))\s*(\d+)\s*年度\s*(\S+?)\s*字第\s*(\d+)\s*號\s*(刑事|民事|行政)")


def parse_date(text: str) -> str:
    """YYYYMMDD from 2026-07-08, 2026/7/8 or 民國115年07月08日."""
    nums = [int(n) for n in re.findall(r"\d+", text)]
    if len(nums) < 3:
        raise ValueError(f"no date in {text!r}")
    y, m, d = nums[:3]
    y = y + 1911 if y < 1911 else y
    return f"{y:04d}{m:02d}{d:02d}"


def url(case: str, date: str) -> str:
    m = CASE.match(re.sub(r"\s+", " ", case.replace("台灣", "臺灣").replace("台北", "臺北").replace("台中", "臺中").replace("台南", "臺南").replace("台東", "臺東").strip()))
    if not m:
        raise ValueError(f"not a 裁判字號: {case!r}")
    court, year, word, no, kind = m.groups()
    code = COURTS.get(court.replace(" ", ""))
    if not code:
        raise ValueError(f"unknown court {court!r}: copy the link from FJUD's result list instead")
    jid = ",".join([code + KIND[kind], year, word, no, parse_date(date), "1"])
    return "https://judgment.judicial.gov.tw/FJUD/data.aspx?ty=JD&id=" + urllib.parse.quote(jid, safe="").lower() + "&ot=in"


def check(case: str, date: str) -> None:
    u = url(case, date)
    t = re.sub(r"\s+", "", html.unescape(re.sub(r"<[^>]+>", " ", _get(u))))
    no = re.search(r"裁判字號：(.+?)裁判日期", t)
    main = re.search(r"主文(.{0,120})", t)
    print(u)
    print("裁判字號：", no.group(1) if no else "（頁面沒有，連結可能不對）")
    print("主文：", main.group(1) if main else "")


if __name__ == "__main__":
    if len(sys.argv) == 3:
        check(sys.argv[1], sys.argv[2])
    else:
        print(__doc__)
