"""Fixed sub-topics (子分類) for facts and timeline lanes, one list per region group (principles §8.6; D27;
the profile's taxonomy.yaml).

Every [region, topic] pair a fact carries goes through normalize(): old names written before the list existed
(and timeline lanes, which are free text) map onto these names, so the filter shows one name per thing.
A topic that maps to nothing is dropped (the fact keeps its region). The 「資訊戰與網軍」 timeline region is not
a region: its facts move to 兩岸 or 全國 under 網路輿論與假訊息. Facts that a name can't place (old 「市政」,
themed 國際 topics) get an explicit region_topics written into the data (twmemokit/tools/retopic.py).
"""

from functools import lru_cache

from twmemokit import profile, settings

_TX = profile.data("taxonomy")       # the profile's taxonomy.yaml: regions × sub-topics, aliases (D27)
TOPICS: dict[str, dict[str, str]] = {g: dict(v.get("topics") or {}) for g, v in (_TX.get("groups") or {}).items()}

ABROAD = ("兩岸", "中國", "國際")


def group(region: str) -> str:
    """Region chip -> topic list: 兩岸, 中國, 國際 have their own lists; everything else is 台灣."""
    return region if region in ABROAD else "台灣"


def aliases() -> dict[str, dict[str, str]]:
    """old name -> fixed name, per group (names that are already fixed map to themselves via TOPICS); follows the
    current profile and the site's profile_overrides (e.g. its old category tree's node names)."""
    return _aliases(str(profile.folder()), str(settings.profile_overrides()))


@lru_cache(maxsize=8)
def _aliases(folder: str, overrides: str) -> dict[str, dict[str, str]]:
    return {g: dict(v) for g, v in (profile.data("taxonomy").get("aliases") or {}).items()}


ALIASES = aliases()     # as loaded at import; normalize() reads aliases() each time

# the 資訊戰與網軍 timelines: foreign accounts are 兩岸, domestic 網軍 and media literacy are 全國
_INFO = _TX.get("info") or {}
INFO_REGION = _INFO.get("region", "")
INFO_TOPIC = _INFO.get("topic", "")
INFO_FOREIGN = set(_INFO.get("foreign") or ())


def normalize(region: str, topic: str | None) -> tuple[str, str | None]:
    """[region, topic] -> the fixed names; topic None when it doesn't map to the region's list."""
    if region == INFO_REGION:
        return ("兩岸" if topic in INFO_FOREIGN else "全國"), INFO_TOPIC
    g = group(region)
    if not topic:
        return region, None
    if topic in TOPICS[g]:
        return region, topic
    return region, aliases().get(g, {}).get(topic)


def is_fixed(region: str, topic: str) -> bool:
    return region != INFO_REGION and topic in TOPICS[group(region)]
