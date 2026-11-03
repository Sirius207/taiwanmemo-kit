import pytest

import twmemokit.polite as o


@pytest.fixture
def fake(monkeypatch):
    calls = []
    script = {}

    def curl(url, out="-"):
        calls.append(url)
        return script.get(url, (0, 200, b"ok"))
    monkeypatch.setattr(o, "_curl", curl)
    monkeypatch.setattr(o.time, "sleep", lambda s: None)
    monkeypatch.setattr(o, "_ROBOTS", {})
    monkeypatch.setattr(o, "_BLOCKED", {})
    return calls, script


def test_unreachable_robots_means_nothing_is_fetched(fake):
    calls, script = fake
    script["https://a.gov.tw/robots.txt"] = (56, 0, b"")
    assert o._get("https://a.gov.tw/x") == ""
    assert o._get("https://a.gov.tw/y") == ""
    assert calls == ["https://a.gov.tw/robots.txt"]          # no page request, and robots.txt is not asked again


def test_missing_robots_allows(fake):
    calls, script = fake
    script["https://b.gov.tw/robots.txt"] = (0, 404, b"")
    assert o._get("https://b.gov.tw/x") == "ok"


def test_reset_stops_the_host_without_retrying(fake):
    calls, script = fake
    script["https://c.gov.tw/robots.txt"] = (0, 200, b"User-agent: *\nAllow: /")
    script["https://c.gov.tw/x"] = (56, 0, b"")
    assert o._get("https://c.gov.tw/x") == ""
    assert o._get("https://c.gov.tw/y") == ""
    assert calls == ["https://c.gov.tw/robots.txt", "https://c.gov.tw/x"]


def test_429_stops_the_host(fake):
    calls, script = fake
    script["https://d.gov.tw/x"] = (0, 429, b"")
    assert o._get("https://d.gov.tw/x") == ""
    assert "d.gov.tw" in o._BLOCKED


def test_timeout_is_retried_once(fake):
    calls, script = fake
    script["https://e.gov.tw/x"] = (28, 0, b"")
    assert o._get("https://e.gov.tw/x") == ""
    assert calls.count("https://e.gov.tw/x") == 2
