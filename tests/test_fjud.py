from twmemokit.tools.fjud import parse_date, url


def test_builds_judgment_links():
    assert url("臺灣臺北地方法院 114 年度重訴字第 999 號民事判決", "民國 115 年 07 月 08 日") == \
        "https://judgment.judicial.gov.tw/FJUD/data.aspx?ty=JD&id=tpdv%2c114%2c%e9%87%8d%e8%a8%b4%2c999%2c20260708%2c1&ot=in"
    assert url("臺灣桃園地方法院114年度選訴字第99號刑事判決", "2026-02-10").startswith(
        "https://judgment.judicial.gov.tw/FJUD/data.aspx?ty=JD&id=tydm%2c114%2c%e9%81%b8%e8%a8%b4%2c99%2c20260210")


def test_dates():
    assert parse_date("2026/7/8") == parse_date("民國115年07月08日") == "20260708"
