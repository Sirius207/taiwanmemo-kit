from twmemokit.urls import normalize_url, post_id_from_url


def test_strips_query_and_unifies_domain():
    u = "https://www.threads.net/@example_user/post/ABC123?xmt=abc&foo=1"
    assert normalize_url(u) == "https://www.threads.com/@example_user/post/ABC123"


def test_threads_com_passthrough():
    u = "https://www.threads.com/@example_user/post/XYZ/"
    assert normalize_url(u) == "https://www.threads.com/@example_user/post/XYZ"


def test_bare_host_and_fragment():
    u = "https://threads.net/@a/post/Z9#comment"
    assert normalize_url(u) == "https://www.threads.com/@a/post/Z9"


def test_post_id():
    assert post_id_from_url("https://www.threads.com/@a/post/Z9") == "Z9"



def test_social_posts_keep_the_platforms_own_id():
    for url, pid in [("https://www.threads.com/@a/post/DAbc123", "DAbc123"),
                     ("https://www.threads.net/@a/post/DAbc123?xmt=AQGz", "DAbc123"),     # tracking query ignored
                     ("https://www.threads.com/@a/post/DAbc123/media", "DAbc123"),
                     ("https://www.threads.com/share/BAexample1", "BAexample1"),               # unresolved share link
                     ("https://www.instagram.com/p/Cxyz789/?igsh=abc", "Cxyz789"),
                     ("https://www.instagram.com/reel/Cxyz790/", "Cxyz790"),
                     ("https://www.facebook.com/someone/posts/pfbid02AbC", "pfbid02AbC"),
                     ("https://m.facebook.com/someone/posts/pfbid02AbC?mibextid=x", "pfbid02AbC"),
                     ("https://www.facebook.com/share/p/1AbCdE/", "1AbCdE"),
                     ("https://x.com/someone/status/1850000000000000000", "1850000000000000000"),
                     ("https://twitter.com/someone/status/1850000000000000000/photo/1", "1850000000000000000")]:
        assert post_id_from_url(url) == pid, url


def test_other_pages_get_an_id_from_the_whole_url():
    def ids(*urls):
        return [post_id_from_url(u) for u in urls]
    pairs = [("https://www.facebook.com/permalink.php?story_fbid=111&id=222", "https://www.facebook.com/permalink.php?story_fbid=333&id=444"),
             ("https://news.example.com/article/2026/10/01", "https://news.example.com/article/2026/10/02"),
             ("https://www.example.gov.tw/News_Content.aspx?n=1&s=2", "https://www.example.gov.tw/News_Content.aspx?n=1&s=3"),
             ("https://radio.example.com/news?uid=3&pid=1", "https://radio.example.com/news?uid=3&pid=2"),
             ("https://www.example.cn/2026-10/01/c_1.html", "https://www.example.cn/2026-10/02/c_1.html"),
             ("https://news.example.com/news/politics/5234567", "https://other.example.com/news/politics/5234567")]
    for a, b in pairs:
        x, y = ids(a, b)
        assert x != y and x.startswith("u") and len(x) == 12, (a, b)
    same = ids("https://www.facebook.com/permalink.php?story_fbid=111&id=222",
               "https://m.facebook.com/permalink.php?id=222&story_fbid=111&mibextid=x&utm_source=y",   # order, host, tracking
               "https://facebook.com/permalink.php?story_fbid=111&id=222#comments")
    assert len(set(same)) == 1
    assert len(set(ids("https://law.example.gov.tw/%E6%B3%95/1", "https://law.example.gov.tw/%e6%b3%95/1"))) == 1   # encoding case
    assert len(post_id_from_url("https://zh.example.org/wiki/" + "%E6%9E%97" * 80)) == 12           # long slugs stay short
