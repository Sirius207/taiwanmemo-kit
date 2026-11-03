from twmemokit.politics_index import PostEntry
from twmemokit.timeline_select import PostInput, batches, city_posts, lane_hint


def _e(pid, date="2026-10-01"):
    return PostEntry(post_id=pid, title=f"t{pid}", author="a", posted_at=date,
                     url=f"https://www.threads.com/@a/post/{pid}", summary=f"s{pid}")


def test_lane_hint_from_tree_paths():
    pre = "台灣/地方/台北"
    assert lane_hint([f"{pre}/近年市政/交通"], pre) == "交通"
    assert lane_hint([f"{pre}/近年市政/行道樹與綠地/個別地點回報"], pre) == "行道樹"
    assert lane_hint([f"{pre}/弊案"], pre) == "弊案"
    assert lane_hint([f"{pre}/2026選舉"], pre) == "選舉"
    assert lane_hint([pre], pre) == ""                      # city level: no hint


def test_city_posts_selects_by_prefix_dedupes_and_adds_text():
    entries = [_e("A"), _e("B"), _e("A"), _e("C")]
    asg = {"A": ["台灣/地方/台北/近年市政/交通"], "B": ["台灣/地方/台中"],
           "C": ["台灣/地方/台北", "兩岸"]}
    text = {"A": ("主文", "圖片文字" * 200)}
    posts = city_posts("台北", entries, asg, text)
    assert [p.post_id for p in posts] == ["A", "C"]
    a = posts[0]
    assert a.hint == "交通" and a.caption == "主文" and len(a.ocr) == 300
    assert posts[1].hint == "" and posts[1].caption == ""


def test_batches_group_by_hint_and_split_large_ones():
    posts = [PostInput(f"P{i}", f"2026-01-{i % 28 + 1:02d}", "t", "s", "", "", "交通")
             for i in range(5)] + [PostInput("Q", "2026-02-01", "t", "s", "", "", "")]
    out = batches(posts, max_size=2)
    assert [len(b) for b in out] == [2, 2, 1, 1]
    assert all(len({p.hint for p in b}) == 1 for b in out)
    assert out[0][0].posted_at <= out[0][1].posted_at           # date-sorted within a hint


def test_batches_default_max_size_is_80():
    posts = [PostInput(f"P{i}", "2026-01-01", "t", "s", "", "", "交通") for i in range(81)]
    assert [len(b) for b in batches(posts)] == [80, 1]
