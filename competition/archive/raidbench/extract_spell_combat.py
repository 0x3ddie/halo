"""Rebuild max-TH19 spell stats from pinned public Fandom revisions.

Maintenance only: requires beautifulsoup4; simulation and training use stdlib.
Usage: python -m competition.raidbench.extract_spell_combat [--cache DIR]
"""

import argparse
import json
import re
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

REVISIONS = {
    "Angry Spell": 626757,
    "Bat Spell": 626888,
    "Clone Spell": 626423,
    "Earthquake Spell": 626760,
    "Freeze Spell": 626422,
    "Haste Spell": 626761,
    "Healing Spell": 588153,
    "Heroic Spell": 626882,
    "Ice Block Spell": 626763,
    "Invisibility Spell": 626507,
    "Jump Spell": 588156,
    "Lightning Spell": 588160,
    "Overgrowth Spell": 626765,
    "Poison Spell": 626766,
    "Rage Spell": 587899,
    "Recall Spell": 626424,
    "Revive Spell": 626425,
    "Skeleton Spell": 626767,
    "Totem Spell": 626323,
    "Clan Castle": 626623,
    "Spell Factory": 626592,
    "Dark Spell Factory": 626593,
    "Bat Spell/Bat": 626890,
    "Skeleton Spell/Skeleton": 626887,
}
ROOT = "https://clashofclans.fandom.com"
FIELDS = {
    "Radius": "radius_tiles",
    "Effect Radius": "radius_tiles",
    "Damage Radius": "radius_tiles",
    "Trigger Radius": "radius_tiles",
    "Housing Space": "housing",
    "Number of Pulses": "pulses",
    "Time Between Pulses": "pulse_interval_s",
    "Boost Time": "linger_s",
    "Damage": "damage_per_cast",
    "Stun Time": "stun_s",
    "Freeze Time": "duration_s",
    "Duration": "duration_s",
    "Spell Duration": "duration_s",
    "Total Healing": "total_healing",
    "Healing per Pulse": "healing_per_pulse",
    "Total Healing on Heroes": "total_hero_healing",
    "Damage Increase": "bonus_damage_pct",
    "Speed Increase": "speed_bonus_units",
    "Incoming Damage Reduction": "damage_reduction_pct",
    "Building Damage %": "building_max_hp_pct",
    "Troop Damage %": "defender_max_hp_pct",
    "Max damage per second": "max_dps",
    "Speed Decrease": "speed_reduction_pct",
    "Attack Rate Decrease": "attack_rate_reduction_pct",
    "Cloned Capacity": "clone_housing",
    "Cloned Lifespan": "clone_lifetime_s",
    "Recalled Capacity": "recall_housing",
    "Hero Heal %": "revive_hp_pct",
    "Anger Duration": "anger_s",
    "Skeletons generated": "summon_count",
    "Bats generated": "summon_count",
    "Bat Level": "summon_level",
    "Totem Hitpoints": "summon_hp",
    "Hitpoint Decay per Second": "health_decay_dps",
}
RULES = {
    "angry": "Redirect affected attackers to defenses without transferring any previous target-specific damage bonus.",
    "bat": "Summon flying bats targeting defenses. Resource structures receive reduced damage.",
    "clone": "Create full-health, short-lived copies up to a spell-specific housing limit. Heroes, pets and siege machines are ineligible.",
    "earthquake": "Damage buildings and ground defenders by their maximum HP. Quakes diminish per target. A fourth quake opens walls. Resource storages are immune.",
    "freeze": "Stop defenses and defending troops in range. The Spiky Tower is immune.",
    "haste": "Increase ground and air troop movement. Heroes and troops preferring a building type receive half the speed increase.",
    "healing": "Restore HP to friendly units over timed pulses. Siege machines are immune. Hero healing is reduced.",
    "heroic": "Reduce incoming damage, increase movement and allow wall crossing. Other boosts of the same kind do not stack.",
    "ice_block": "Immobilize friendly units in range at cast and reduce incoming damage. They cannot attack while frozen.",
    "invisibility": "Units and buildings in the area cannot be targeted. Walls and siege are exempt. Already-fired attacks and area damage can still land.",
    "jump": "Let ground attackers cross walls in the spell area. It does not damage or remove walls.",
    "lightning": "Strike a small area once, including walls and defending troops. Storages, Town Hall and Clan Castle are immune.",
    "overgrowth": "Make affected buildings inactive, untargetable and invulnerable. Does not affect walls or defending units.",
    "poison": "Damage and slow defending units. Damage builds toward the maximum DPS, and can linger after exit. No building damage.",
    "rage": "Increase per-hit damage and movement, without accelerating attack cadence. Healing output also increases.",
    "recall": "Return units to a redeployable group with existing HP. Hero priority, then largest housing and earliest deployment.",
    "revive": "Restore the nearest fallen hero within range. It has no target in hero-free raids.",
    "skeleton": "Summon armored ground skeletons. The shield can absorb the excess damage of one hit.",
    "totem": "Deploy a stationary decoy for ground and air defenses. Nearby defenses retarget; the Totem decays over time.",
}


def rows(page, cache):
    from bs4 import BeautifulSoup  # noqa: PLC0415

    rev = REVISIONS[page]
    if cache:
        raw = json.loads((cache / ("fandom-" + page.replace("/", "+").replace(" ", "_") + ".json")).read_text())
    else:
        url = ROOT + "/api.php?" + urlencode({"action": "parse", "oldid": rev, "prop": "text|revid", "format": "json"})
        with urlopen(Request(url, headers={"User-Agent": "Raidbench-SpellCatalog/1.0"}), timeout=30) as r:
            raw = json.load(r)
    parsed = raw["parse"]
    if parsed["revid"] != rev or parsed["title"] != page:
        raise ValueError(f"Expected pinned revision {rev} for {page}")
    soup = BeautifulSoup(parsed["text"]["*"], "html.parser")
    return [
        [
            [" ".join(c.get_text(" ", strip=True).split()) for c in row.find_all(["th", "td"], recursive=False)]
            for row in t.find_all("tr")
        ]
        for t in soup.select("table.wikitable")
    ]


def num(s):
    match = re.search(r"\d[\d,]*(?:\.\d+)?", s)
    if not match:
        raise ValueError(f"Cannot parse numeric cell {s!r}")
    v = float(match[0].replace(",", ""))
    return int(v) if v.is_integer() else v


def generate(cache=None):
    source = {k: rows(k, cache) for k in REVISIONS}
    cc = next(t for t in source["Clan Castle"] if t[0][0] == "Unit")
    donated = {row[0] for row in cc[1:]}
    cards = {}
    for name in REVISIONS:
        if not name.endswith(" Spell"):
            continue
        slug = name[:-6].lower().replace(" ", "_")
        tables = source[name]
        fixed = next(t for t in tables if "Housing Space" in t[0])
        levels = next(t for t in tables if t[0][0] == "Level" and any(x in FIELDS for x in t[0][1:]))
        last = max((r for r in levels[1:] if r[0].isdigit()), key=lambda r: int(r[0]))
        stats = {
            FIELDS[k]: num(v)
            for t, r in ((fixed, fixed[1]), (levels, last))
            for k, v in zip(t[0], r, strict=False)
            if k in FIELDS
        }
        cards[slug] = {
            "name": name,
            "level": int(last[0]),
            "housing": stats.pop("housing"),
            "stats": stats,
            "rule": RULES[slug],
            "cc_donation": "listed" if name in donated else "unverified",
            "source": ROOT + "/wiki/" + name.replace(" ", "_") + "?oldid=" + str(REVISIONS[name]),
        }
    return {
        "hall": 19,
        "as_of": "2026-12-07",
        "cards": cards,
        "sources": {
            k: ROOT + "/wiki/" + k.replace(" ", "_") + "?oldid=" + str(v)
            for k, v in REVISIONS.items()
            if not k.endswith(" Spell")
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path)
    parser.add_argument("--out", type=Path, default=Path(__file__).with_name("data") / "spell_combat.json")
    a = parser.parse_args()
    a.out.write_text(json.dumps(generate(a.cache), indent=2, sort_keys=True) + "\n")
