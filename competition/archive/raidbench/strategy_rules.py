"""Versioned, offline Home Village army draft. All combat values are in game units."""

import json
import math
import re
from pathlib import Path

from . import combat_catalog as catalog
from .roster import ARMY_CAPACITY, SUPER_TROOPS, SUPER_TYPE_LIMIT
from .spell_combat import CC_SPELL_CAPACITY, SPELL_CAPACITY, validate_spell_stock
from .squad_combat import validate_mixed_camp

RULESET = "home-village-strategy-v4"
BUILDINGS = json.loads((Path(__file__).with_name("data") / "building_combat.json").read_text())
# Keep the pinned wiki extraction intact. Runtime modes and launch corrections.
BUILDINGS["x_bow_air"] = dict(BUILDINGS["x_bow"], range=11.5, targets="both")
BUILDINGS["inferno_single"] = dict(BUILDINGS["inferno_tower"], range=9)
BUILDINGS["multi_gear_long"] = dict(BUILDINGS["multi_gear_tower"], range=12, hit=430, dps=430, interval=1)
BUILDINGS["firecracker_tower"].update(hit=501.76, splash=1)
# Fractional tile ranges from build 19.32.5, separate from wiki UI labels.
RUNTIME_TROOPS = dict(catalog.TROOP_COMBAT)
for slug, reach in {
    "dragon": 2.5,
    "electro_dragon": 2.5,
    "baby_dragon": 2.25,
    "minion": 2.25,
    "dragon_rider": 3.5,
    "inferno_dragon": 3.5,
}.items():
    RUNTIME_TROOPS[slug] = dict(RUNTIME_TROOPS[slug], range_tiles=reach)
CC_CAPACITY = int(BUILDINGS["clan_castle"]["counts"]["Troop Capacity"])
HERO_SLOTS = 4
CC_IDS = json.loads((Path(__file__).with_name("data") / "cc_troop_ids.json").read_text())["ids"]


def decode_garrison(text):
    counts = {}
    for component in text.split("-") if text else ():
        m = re.fullmatch(r"([1-9][0-9]*)x([0-9]+)", component)
        if m is None or m[2] not in CC_IDS:
            raise ValueError("unknown published garrison component: " + component)
        k = CC_IDS[m[2]]
        counts[k] = counts.get(k, 0) + int(m[1])
    stock(counts, troops(), CC_CAPACITY, "defensive Clan Castle")
    return counts


ARMY_FIELDS = {"army", "squads", "cc_troops", "siege", "spells", "cc_spells", "heroes"}
RESOURCE = {
    "town_hall",
    "clan_castle",
    "storage",
    "elixir_storage",
    "gold_storage",
    "gold_mine",
    "dark_elixir_storage",
    "dark_elixir_drill",
    "elixir_collector",
}


def troops():
    return catalog.TROOP_COMBAT


def heroes():
    return getattr(catalog, "HERO_COMBAT", {})


def pets():
    return getattr(catalog, "PET_COMBAT", {})


def stock(value, options, budget, label):
    if not isinstance(value, dict):
        raise ValueError(label + " must be a count object")
    total = 0
    for name, n in value.items():
        if name not in options or type(n) is not int or n <= 0:
            raise ValueError("illegal " + label + " entry: " + str(name))
        total += options[name]["housing"] * n
    if total > budget:
        raise ValueError(f"{label} uses {total} of {budget} spaces")
    return total


def validate_loadout(raw):
    """Return detached, normalized reserves. There is one fieldable siege machine."""
    if not isinstance(raw, dict) or raw.keys() - ARMY_FIELDS:
        raise ValueError("unknown loadout fields")
    out = {k: raw.get(k, None if k == "siege" else {}) for k in ARMY_FIELDS}
    validate_mixed_camp(out["army"], out["squads"])
    stock(out["cc_troops"], troops(), CC_CAPACITY, "Clan Castle")
    if len(SUPER_TROOPS.intersection(out["army"])) > SUPER_TYPE_LIMIT:
        raise ValueError("at most two trained Super Troop types")
    if out["siege"] is not None and (not isinstance(out["siege"], str) or out["siege"] not in catalog.SIEGE_COMBAT):
        raise ValueError("select one fieldable siege machine or null")
    party = out["heroes"]
    if not isinstance(party, dict) or len(party) > HERO_SLOTS or party.keys() - heroes().keys():
        raise ValueError("select up to four distinct heroes")
    companions = [p for p in party.values() if p is not None]
    if any(not isinstance(p, str) or p not in pets() for p in companions) or len(set(companions)) != len(companions):
        raise ValueError("each hero can equip one distinct pet or null")
    for source in ("spells", "cc_spells"):
        validate_spell_stock(out[source], donated=source == "cc_spells", heroes_available=bool(party))
    if not any(out[k] for k in ("army", "squads", "heroes", "siege", "cc_troops", "spells", "cc_spells")):
        raise ValueError("select a nonempty loadout")
    return {k: dict(sorted(v.items())) if isinstance(v, dict) else v for k, v in sorted(out.items())}


def strategic_layout(layout):
    """Discard v1 tuning. Map synthetic archetypes explicitly; no calibrated multipliers."""
    mapped = []
    for b in layout["buildings"]:
        kind = b["kind"]
        lookup = {
            "storage": "gold_storage",
            "tower": "archer_tower",
            "guardian_shrine_longshot": "guardian_shrine",
            "guardian_shrine_logger": "guardian_shrine",
            "guardian_shrine_smasher": "guardian_shrine",
        }.get(kind, kind)
        lookup = {
            ("x_bow", "ground-air"): "x_bow_air",
            ("inferno_tower", "single"): "inferno_single",
            ("multi_gear_tower", "long-range"): "multi_gear_long",
        }.get((kind, b.get("mode")), lookup)
        if lookup not in BUILDINGS:
            raise ValueError("unknown strategic building: " + kind)
        f = BUILDINGS[lookup]
        mapped.append(
            dict(b, hp=f["hp"], dps=f["dps"], range=f["range"], targets=f["targets"], combat_profile="wiki/" + lookup)
        )
    return dict(layout, buildings=mapped)


def visible_capacities():
    return {
        "camp_housing": ARMY_CAPACITY,
        "home_super_types": SUPER_TYPE_LIMIT,
        "cc_housing": CC_CAPACITY,
        "home_spell_housing": SPELL_CAPACITY,
        "cc_spell_housing": CC_SPELL_CAPACITY,
        "siege_usable": 1,
        "hero_slots": HERO_SLOTS,
        "pets_per_hero": 1,
    }


def dist_to_building(u, b):
    # Grid coordinates denote cell centers. Distance to the surface of a footprint.
    left, t, w, h = b.get("footprint", [b["x"], b["y"], 1, 1])
    return math.hypot(max(left - 0.5 - u.x, 0, u.x - (left + w - 0.5)), max(t - 0.5 - u.y, 0, u.y - (t + h - 0.5)))
