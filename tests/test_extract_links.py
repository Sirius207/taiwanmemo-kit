from twmemokit.notes_reader import extract_threads_links, discover_links

HTML = '''
<div>看看這則 <a href="https://www.threads.net/@a/post/EXPOSTDDDDD?xmt=1">貼文</a></div>
<div>還有 https://www.threads.com/@b/post/EXPOSTBBBBB 這個</div>
<div><a href="https://example.com/x">無關連結</a></div>
<div><a href="https://www.threads.net/@a/post/EXPOSTDDDDD?xmt=1">重複</a></div>
'''


def test_extracts_only_threads_posts():
    links = extract_threads_links(HTML)
    assert links == [
        "https://www.threads.net/@a/post/EXPOSTDDDDD",   # tracking query dropped at match boundary
        "https://www.threads.com/@b/post/EXPOSTBBBBB",
    ]


def test_repairs_double_domain_paste():
    # A double-paste leaves a garbage prefix; we take the clean trailing URL.
    html = '看 https://www.threads.https://www.threads.com/@example_user/post/EXPOSTAAAAA?xmt=1 這則'
    assert extract_threads_links(html) == [
        "https://www.threads.com/@example_user/post/EXPOSTAAAAA"
    ]


def test_drops_malformed_short_id_and_double_post():
    from twmemokit.notes_reader import find_malformed_threads_refs
    html = (
        '<div>a https://www.threads.com/@k/post/Dpost b</div>'
        '<div>c https://www.threads.com/@f/post/EXPOSTEE/post/EXPOSTCCCCC d</div>'
    )
    assert extract_threads_links(html) == []          # neither yields a valid post
    assert len(find_malformed_threads_refs(html)) == 2


def test_discover_links_dedups_across_notes():
    notes = [
        ("政治7", '<a href="https://www.threads.net/@a/post/EXPOSTDDDDD?xmt=1">x</a>'),
        ("娛樂", '<a href="https://www.threads.com/@a/post/EXPOSTDDDDD">dup</a>'),
        ("休閒:旅遊", '<a href="https://www.threads.com/@b/post/EXPOSTBBBBB">y</a>'),
    ]
    links = discover_links(notes, ["⭐", "重要:"])
    assert [l.url_normalized for l in links] == [
        "https://www.threads.com/@a/post/EXPOSTDDDDD",
        "https://www.threads.com/@b/post/EXPOSTBBBBB",
    ]
    assert links[0].category.main == "政治"   # first-seen category wins
    assert links[1].category.filename_stem == "休閒-旅遊"


def test_discover_links_skips_configured_titles():
    notes = [
        ("政治7", '<a href="https://www.threads.com/@a/post/EXPOSTDDDDD">x</a>'),
        ("Éxâmplé (@example.creator) on Threads",
         '<a href="https://www.threads.com/@b/post/EXPOSTBBBBB">skip me</a>'),
    ]
    links = discover_links(notes, [], skip_titles={"Éxâmplé (@example.creator) on Threads"})
    assert [l.url_normalized for l in links] == [
        "https://www.threads.com/@a/post/EXPOSTDDDDD"
    ]
