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
