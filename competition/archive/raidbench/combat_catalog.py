"""Revision-pinned raw game statistics for the strategic raid environment.

No network requests or optional modules are needed. DPS and HPS represent
one second; a damage-per-attack value may describe a projectile, not a burst.
A missing value stays None rather than silently becoming guessed damage.
"""

import gzip
import json
from functools import lru_cache
from pathlib import Path

SOURCE = Path(__file__).parent / "data" / "troop_combat.json"
CATALOG = json.loads(SOURCE.read_text(encoding="utf-8"))
PROFILES = CATALOG["profiles"]


def _group(name):
    return {slug: record for slug, record in PROFILES.items() if record["group"] == name}


TROOP_COMBAT = _group("troops")
SIEGE_COMBAT = _group("sieges")
SUMMON_COMBAT = _group("summons")
HERO_COMBAT = _group("heroes")
PET_COMBAT = _group("pets")


def combat_at_level(slug, level):
    """Get a rated level for an explicitly levelled camp, summon, or siege payload.

    Fixed-stat summons use level=None. Event-only levels raise ValueError.
    Lower-level hero and pet progression are outside the TH19 attack preset.
    """
    record = PROFILES[slug]
    if level == record["level"]:
        return record
    if type(level) is not int or level < 1:
        raise ValueError(f"{slug} has no supported combat profile at level {level!r}")
    adjustment = _lower_levels().get(slug, {}).get(str(level))
    if adjustment is None:
        raise ValueError(f"{slug} has no supported combat profile at level {level}")
    return {**record, **adjustment, "level": level}


@lru_cache(maxsize=1)
def _lower_levels():
    with gzip.open(SOURCE.with_name("combat_levels.json.gz"), "rt", encoding="utf-8") as stream:
        return json.load(stream)
