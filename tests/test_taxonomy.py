from twmemokit import taxonomy
from twmemokit.timeline_model import CityTimeline, Event
from twmemokit.timeline_serve import region_timelines
from twmemokit.timeline_views import View, city_view


def test_region_ids_and_sidebar():
    assert [taxonomy.region_id(r) for r in ("中央", "台北", "兩岸")] == ["台灣/中央", "台灣/地方/台北", "兩岸"]
    side = taxonomy.sidebar()
    assert side[:4] == ["台灣", "台灣/中央", "台灣/全國", "台灣/地方"] and side[-3:] == ["兩岸", "中國", "國際"]
    assert taxonomy.lanes("台北")[-1] == taxonomy.OTHER_LANE and "環境與綠地" in taxonomy.lanes("台北")


def ev(i, lane):
    return Event(i, lane, "2026-10-01", "event", i, "", "", [i])


def test_place_reads_region_paths():
    assert taxonomy.place("台灣/地方/台北/交通與建設") == ("台北", "交通與建設")
    assert taxonomy.place("台灣/中央/預算與財政") == ("中央", "預算與財政")
    assert taxonomy.place("兩岸/軍事威脅") == ("兩岸", "軍事威脅")
    assert taxonomy.place("台灣/地方/台中") == ("台中", None)


def test_region_views_pass_through_unchanged():
    from twmemokit.timeline_views import region_views
    view = next(v for v in region_views() if v.title == "台北")
    tl = CityTimeline("台北", "2026-10-01", [], [ev("a", "環境與綠地"), ev("b", "其他")])
    [(v, out)] = region_timelines([(view, tl)], [])
    assert v.id == "台灣/地方/台北" and [e.lane for e in out.events] == ["環境與綠地", "其他"]


def test_region_shows_an_event_once_when_two_views_grouped_the_same_posts():
    """A city's own timeline and its sub-timeline can each hold an event for the same posts; the
    region column shows it once. Events that only share some posts both stay."""
    from twmemokit.timeline_views import region_views
    view = next(v for v in region_views() if v.title == "台北")
    city = CityTimeline("台北", "2026-10-01", [], [ev("city-1", "環境與綠地"),
                                                    Event("city-2", "環境與綠地", "2026-10-02", "event",
                                                          "t", "", "", ["p", "q"])])
    sub = CityTimeline("台北", "2026-10-01", [], [Event("sub-1", "環境與綠地", "2026-10-01", "event",
                                                        "t", "", "", ["city-1"]),
                                                  Event("sub-2", "環境與綠地", "2026-10-02", "event",
                                                        "t", "", "", ["p"])])
    [(_, out)] = region_timelines([(view, city), (view, sub)], [])
    assert [e.id for e in out.events] == ["city-1", "city-2", "sub-2"]
