"""TH19 camp population and simulator profiles. See ROSTER.md for provenance."""

ARMY_CAPACITY = 352
SUPER_TYPE_LIMIT = 2
DATA_BUILD = "19.32.5"
DATA_REVISION = "25ebfb777bf7aab497fc23873bc3fc2298f4cc39"

# slug, housing, HP, damage or healing rate, range, movement, domain, preference.
# HP and base rates are from the named snapshot. Rates for summons are proxies.
# Range is measured in tiles, with melee rounded up to one cell. Movement is
# a simulation parameter. No external file or network service is used at run time.
_ELIXIR = (
    ("barbarian", 1, 330, 54, 1, 1, "ground", "any"),
    ("archer", 1, 80, 49, 3.5, 1.25, "ground", "any"),
    ("giant", 5, 3600, 124, 1, 0.75, "ground", "defense"),
    ("goblin", 1, 186, 92, 1, 2, "ground", "resource"),
    ("wall_breaker", 2, 180, 134, 1, 1.5, "ground", "wall"),
    ("balloon", 5, 1600, 350, 1, 0.65, "air", "defense"),
    ("wizard", 4, 350, 330, 3, 1, "ground", "any"),
    ("healer", 14, 2200, 84, 4.5, 1, "air", "healer"),
    ("dragon", 20, 6300, 450, 2.5, 1, "air", "any"),
    ("pekka", 25, 10000, 1100, 1, 1, "ground", "any"),
    ("baby_dragon", 10, 2500, 195, 2.25, 1.25, "air", "any"),
    ("miner", 6, 2350, 215, 1, 1.5, "ground", "any"),
    ("electro_dragon", 30, 8000, 545, 2.5, 0.75, "air", "any"),
    ("yeti", 18, 5300, 410, 1, 0.75, "ground", "any"),
    ("dragon_rider", 25, 6200, 510, 3.5, 1.25, "air", "defense"),
    ("electro_titan", 32, 10000, 300, 1.25, 1, "ground", "any"),
    ("root_rider", 20, 6900, 135, 1, 0.75, "ground", "defense"),
    ("thrower", 16, 2800, 240, 6, 1, "ground", "any"),
    ("meteor_golem", 40, 20000, 630, 5, 0.75, "ground", "any"),
)
_DARK = (
    ("minion", 2, 150, 100, 2.25, 2, "air", "any"),
    ("hog_rider", 5, 2150, 275, 1, 1.5, "ground", "defense"),
    ("valkyrie", 8, 3400, 272, 1, 1.5, "ground", "any"),
    ("golem", 30, 11800, 140, 1, 0.65, "ground", "defense"),
    ("witch", 12, 750, 300, 4, 0.75, "ground", "any"),
    ("lava_hound", 30, 11000, 26, 1, 1.25, "air", "defense"),
    ("bowler", 6, 1050, 180, 3, 1, "ground", "any"),
    ("ice_golem", 15, 4350, 56, 1, 0.75, "ground", "defense"),
    ("headhunter", 6, 560, 145, 3, 1.5, "ground", "any"),
    ("apprentice_warden", 20, 1950, 215, 5, 1.25, "ground", "support"),
    ("druid", 16, 2000, 125, 5, 1.25, "ground", "healer"),
    ("furnace", 18, 1800, 240, 4, 0.65, "ground", "any"),
    ("ruin_witch", 26, 3300, 340, 3, 0.75, "ground", "any"),
)
_SUPER = (
    ("super_barbarian", 5, 1550, 290, 1, 1.25, "ground", "any"),
    ("super_archer", 12, 765, 174, 6, 1.25, "ground", "any"),
    ("super_giant", 10, 6300, 235, 1, 0.75, "ground", "defense"),
    ("sneaky_goblin", 3, 410, 200, 1, 2, "ground", "resource"),
    ("super_wall_breaker", 8, 600, 180, 1, 1.5, "ground", "wall"),
    ("rocket_balloon", 8, 1500, 350, 1, 1.25, "air", "defense"),
    ("super_wizard", 10, 980, 365, 3.5, 1, "ground", "any"),
    ("super_dragon", 40, 8800, 557, 3, 1, "air", "any"),
    ("inferno_dragon", 15, 2900, 93, 3.5, 1.25, "air", "any"),
    ("super_miner", 24, 5600, 285, 1, 1.5, "ground", "any"),
    ("super_yeti", 35, 7600, 560, 1, 0.75, "ground", "any"),
    ("super_minion", 12, 2500, 415, 3.5, 1.25, "air", "any"),
    ("super_hog_rider", 12, 2750, 330, 1, 1.5, "ground", "defense"),
    ("super_valkyrie", 20, 5100, 435, 1, 1.5, "ground", "any"),
    ("super_witch", 40, 4450, 510, 4, 0.75, "ground", "any"),
    ("ice_hound", 40, 12500, 30, 1, 1.25, "air", "defense"),
    ("super_bowler", 30, 4000, 330, 3, 1, "ground", "any"),
)

ELIXIR_TROOPS = frozenset(row[0] for row in _ELIXIR)
DARK_TROOPS = frozenset(row[0] for row in _DARK)
SUPER_TROOPS = frozenset(row[0] for row in _SUPER)

ROSTER = {
    slug: dict(
        housing=housing,
        hp=hp / 10,
        dps=rate / 10,
        range=reach,
        speed=speed,
        domain=domain,
        role=role,
    )
    for slug, housing, hp, rate, reach, speed, domain, role in (
        *_ELIXIR,
        *_DARK,
        *_SUPER,
    )
}

DEFAULT_ARMY = dict(
    golem=2,
    healer=3,
    hog_rider=8,
    balloon=6,
    dragon=3,
    wall_breaker=2,
    wizard=5,
    archer=8,
    giant=4,
    witch=3,
    thrower=2,
)

# TH19 max-level squad definitions. Housing includes the level-three discount.
# Reference metadata; a squad is not a single troop or a normal camp profile.
SQUADS = {
    "barch_squad": (15, {"barbarian": 15, "archer": 15}),
    "giant_wizard_squad": (25, {"giant": 3, "wizard": 5}),
    "wall_breaker_squad": (8, {"wall_breaker": 5}),
    "minion_squad": (12, {"minion": 8}),
    "balloon_squad": (16, {"balloon": 4}),
    "golem_witch_squad": (55, {"golem": 1, "witch": 4}),
    "hog_rider_squad": (48, {"hog_rider": 12}),
    "miner_squad": (48, {"miner": 10}),
    "healer_squad": (70, {"balloon": 1, "healer": 5}),
    "pekka_titan_squad": (44, {"pekka": 1, "electro_titan": 1}),
    "dragon_squad": (85, {"dragon": 2, "dragon_rider": 2}),
    "baby_dragon_squad": (24, {"baby_dragon": 3}),
}


def validate_army(army):
    """Validate a nonempty permanent-troop army and return housing used."""
    if not isinstance(army, dict) or not army:
        raise ValueError(
            "army must be a nonempty mapping of troop IDs to positive counts"
        )
    used = 0
    supers = 0
    for slug, count in army.items():
        if slug not in ROSTER:
            raise ValueError(f"unknown camp troop {slug!r}")
        if type(count) is not int or count < 1:
            raise ValueError(f"{slug} count must be a positive integer")
        used += ROSTER[slug]["housing"] * count
        supers += slug in SUPER_TROOPS
    if used > ARMY_CAPACITY:
        raise ValueError(f"army uses {used} of {ARMY_CAPACITY} housing")
    if supers > SUPER_TYPE_LIMIT:
        raise ValueError(
            f"army may use at most {SUPER_TYPE_LIMIT} distinct super troops"
        )
    return used
