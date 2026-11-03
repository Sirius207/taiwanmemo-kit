from twmemokit.topics import ALIASES, TOPICS, group, is_fixed, normalize


def test_old_names_map_onto_the_fixed_list():
    assert normalize("台北", "選舉") == ("台北", "選舉與政黨")
    assert normalize("中央", "選舉罷免") == ("中央", "選舉與政黨")
    assert normalize("台中", "食安") == ("台中", "食安")
    assert normalize("中央", "醫療") == ("中央", "醫療與防疫")
    assert normalize("中央", "能源") == ("中央", "能源")
    assert normalize("台北", "托育") == ("台北", "兒少與托育")
    assert normalize("國際", "美台關係") == ("國際", "美國")
    assert normalize("中國", "香港") == ("中國", "人權迫害")


def test_info_war_is_not_a_region():
    assert normalize("資訊戰與網軍", "境外帳號") == ("兩岸", "網路輿論與假訊息")
    assert normalize("資訊戰與網軍", "不實訊息") == ("全國", "網路輿論與假訊息")
    assert not is_fixed("資訊戰與網軍", "網路輿論與假訊息")


def test_unknown_or_missing_topic_keeps_the_region():
    assert normalize("台北", "政治文化觀察") == ("台北", None)
    assert normalize("台北", None) == ("台北", None)
    assert normalize("國際", "台灣地位") == ("國際", None)      # themed 國際 topics are placed by hand


def test_every_alias_points_into_its_own_list():
    for g, table in ALIASES.items():
        for old, new in table.items():
            assert new in TOPICS[g], (g, old, new)
    assert group("台北") == group("中央") == group("全國") == "台灣"
