from twmemokit.csv_source import read_csv_sources
from twmemokit.notes_reader import canonicalize_links, discover_links

CSV = (
    "Title,URL,Description,Note,Categories,Tags,SavedAt\n"
    "a,https://www.threads.com/@a/post/DAAAAAAAA1,,,主要： 政治,,2026-05-01 10:00\n"
    "b,https://www.threads.com/@b/post/DBBBBBBBB1,,,學習： 社交; 話題,,2026-05-01 10:00\n"
    "c,https://www.instagram.com/p/XYZ/,,,生活： 裝潢,,2026-05-01 10:00\n"
    "d,https://www.threads.com/@d/post/DDDDDDDDD1,,,,,2026-05-01 10:00\n"
    "e,https://www.threads.com/@e/post/DEEEEEEEE1,,,消遣： 旅遊伴手禮,,2026-05-01 10:00\n"
)


def test_read_csv_sources_groups_threads_links_by_first_category(tmp_path):
    (tmp_path / "threadpocket_1.csv").write_text(CSV, encoding="utf-8-sig")
    notes, skipped = read_csv_sources([str(tmp_path / "threadpocket_*.csv")])
    assert "https://www.threads.com/@a/post/DAAAAAAAA1" in dict(notes)["主要： 政治"]
    assert "學習： 社交" in dict(notes)                       # first of several categories
    assert "其他" in dict(notes)                              # no category -> catch-all
    assert skipped == ["https://www.instagram.com/p/XYZ/"]   # not a Threads post


def test_csv_links_flow_through_existing_category_mapping(tmp_path):
    (tmp_path / "x.csv").write_text(CSV, encoding="utf-8-sig")
    notes, _ = read_csv_sources([str(tmp_path / "x.csv")])
    links = discover_links(notes, prefixes=[])
    mapped, unmapped = canonicalize_links(
        links, {"政治", "社交", "旅遊", "其他"}, {"旅遊伴手禮": "旅遊"})
    cats = {l.url_normalized.rsplit("/", 1)[-1]: l.category.filename_stem for l in mapped}
    assert cats == {"DAAAAAAAA1": "政治", "DBBBBBBBB1": "社交", "DDDDDDDDD1": "其他",
                    "DEEEEEEEE1": "旅遊"}
    assert unmapped == []


def test_missing_csv_pattern_is_ignored(tmp_path):
    assert read_csv_sources([str(tmp_path / "none_*.csv")]) == ([], [])
