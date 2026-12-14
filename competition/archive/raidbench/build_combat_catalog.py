"""Rebuild the pinned English Fandom TH19 tables. Offline play does not import this module.

With requests and beautifulsoup4 installed, run:
python3 -m competition.raidbench.build_combat_catalog --out /tmp/troop_combat.json
"""

import argparse
import json
import re
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).parent
BASE = "https://clashofclans.fandom.com"
MIRROR = (
    "https://raw.githubusercontent.com/GoblinsFarm/clash-of-clans-data/25ebfb777bf7aab497fc23873bc3fc2298f4cc39/data/"
)
REV = "25ebfb777bf7aab497fc23873bc3fc2298f4cc39"
IMMUNITY = "https://support.supercell.com/clash-of-clans/en/articles/siege-machines-3.html"

AIR = {
    "balloon",
    "battle_blimp",
    "stone_slammer",
    "sky_wagon",
    "dragon",
    "healer",
    "baby_dragon",
    "electro_dragon",
    "dragon_rider",
    "minion",
    "lava_hound",
    "rocket_balloon",
    "super_dragon",
    "inferno_dragon",
    "super_minion",
    "ice_hound",
    "lava_pup",
    "ice_pup",
}
GROUND_SUB = {
    "big_boy",
    "firemite",
    "electromite",
    "yetimite",
    "ruin_knight",
    "golemite",
    "skeleton",
    "bear",
    "super_hog",
    "super_rider",
    "meteormite",
}
# Only used when the attack type in the article table omits the domains.
SUB_TARGETS = {
    "ruin_knight": ["ground"],
    "big_boy": ["ground"],
    "lava_pup": ["ground", "air"],
    "ice_pup": ["ground", "air"],
    "skeleton": ["ground"],
}
MODES = {
    "ruin_witch": "summoner_on_offense",
    "furnace": "stationary_summoner",
    "troop_launcher": "stationary_troop_launcher",
    "siege_barracks": "stationary_summoner",
    "sky_wagon": "barrel_carrier",
    "wall_breaker": "suicide",
    "super_wall_breaker": "suicide",
    "super_dragon": "burst",
    "flame_flinger": "burst_and_fire",
    "super_miner": "ramp",
    "inferno_dragon": "ramp",
    "druid": "heal_then_transform",
    "healer": "heal",
    "unicorn": "heal",
    "firemite": "suicide_and_fire",
    "yetimite": "suicide",
    "electromite": "suicide_and_chain",
    "electro_dragon": "chain",
    "super_wizard": "chain",
    "electro_titan": "direct_plus_aura",
    "meteor_golem": "split_and_merge",
}
MECHANICS = {
    "super_witch": "Summons Big Boy as a separate unit.",
    "witch": "Summons Skeletons; direct attack and summoned damage are separate.",
    "super_yeti": "Releases Electromites as it takes damage.",
    "yeti": "Releases Yetimites as it takes damage.",
    "ruin_witch": "No offensive vacuum attack; direct attack values in the table apply only while defending. Raises Ruin Knights from rubble.",
    "furnace": "Stationary producer of Firemites; has no direct attack.",
    "siege_barracks": "Spawns P.E.K.K.As and Wizards before releasing the Clan Castle payload.",
    "sky_wagon": "Drops preset troop barrels and later releases the Clan Castle payload; small hidden damage is not the payload DPS.",
    "troop_launcher": "Fires barrels containing troops. Its hidden healing stat is separate from troop damage.",
    "super_miner": "Remaining on one target increases damage in stages; bomb damage is separate.",
    "inferno_dragon": "Remaining on one target increases beam damage in stages.",
    "stone_slammer": "Primary and secondary hitboxes have different damage; the wiki marks the secondary values uncertain.",
    "super_dragon": "Individual shots form a burst; time between bursts is not the per-shot interval.",
    "flame_flinger": "Individual shots form a burst and leave damaging fire. Direct hit and fire damage are separate.",
    "super_hog_rider": "On offense the rider and hog separate on death. Defending Super Hog Riders do not split.",
    "meteor_golem": "Splits into two Meteormites that can rejoin; the health of the original determines their starting health.",
}
DROP = ("cost", "research time", "upgrade time", "level required", "recovery", "boost duration")


def clean(k):
    return re.sub(r"\s+", " ", k.replace("\xa0", " ").replace("*", "")).strip()


def num(x):
    s = str(x).strip().replace(",", "")
    if not re.fullmatch(r"-?\d+(?:\.\d+)?", s):
        return None
    return float(s) if "." in s else int(s)


def first_num(x):
    m = re.match(r"([\d,.]+)", str(x))
    return num(m.group(1)) if m else None


def key_match(d, *keys):
    return next((d[k] for k in keys if k in d), None)


def table_records(rows):
    """Expand multirow headers and spans. Keep offensive/defensive and primary/secondary columns distinct."""
    grid = {}
    for r, row in enumerate(rows):
        c = 0
        for value, rs, cs, tag in row:
            while (r, c) in grid:
                c += 1
            for i in range(int(rs)):
                for j in range(int(cs)):
                    grid[r + i, c + j] = (clean(value) if tag == "th" else re.sub(r"\s+", " ", value).strip(), tag)
            c += int(cs)
    start = next((r for r in range(1, len(rows)) if any(x[3] == "td" for x in rows[r])), None)
    if not start:
        return []
    n = max(c for _, c in grid) + 1
    keys = [" / ".join(dict.fromkeys(v for r in range(start) if (v := grid.get((r, c), ("",))[0]))) for c in range(n)]
    return [{k: grid[r, c][0] for c, k in enumerate(keys) if k and (r, c) in grid} for r in range(start, len(rows))]


def compact(row):
    return {k: (num(v) if num(v) is not None else v) for k, v in row.items() if not any(p in k.lower() for p in DROP)}


def target_domains(text):
    t = str(text).lower()
    return [s for s in ("ground", "air") if s in t]


def profile(slug, group, doc, reference=None, requested_level=None):
    tables = doc["tables"]
    series = next(
        (
            table_records(t)
            for t in tables
            if t
            and t[0]
            and (t[0][0][0] in ("Level", "Damage per Second", "Damage per Attack"))
            and any(clean(c[0]) == "Hitpoints" for c in t[0])
        ),
        None,
    )
    if not series:
        raise ValueError(f"{slug}: missing hitpoint table")
    eligible = [
        r
        for r in series
        if "Town Hall Level Required" not in r or (first_num(r["Town Hall Level Required"]) or 0) <= 19
    ]
    if requested_level is not None:
        eligible = [r for r in eligible if num(r.get("Level")) == requested_level]
        if not eligible:
            raise KeyError(requested_level)
    row = compact(eligible[-1])
    constants = {}
    for t in tables:
        if (
            t
            and t[0]
            and any(
                clean(c[0])
                in ("Attack Speed", "Movement Speed", "Heal Speed", "Healing Speed", "Range", "Healing Range")
                for c in t[0]
            )
        ):
            r = table_records(t)
            if r:
                constants = compact(r[0])
                break
    ref = reference or {}
    facts = ref.get("facts", {})
    wiki = f"{BASE}/wiki/{quote(doc['title'].replace(' ', '_'), safe='/().')}"
    flags = {}
    domains = target_domains(key_match(constants, "Targets", "Healing Targets", "Attack Type", "Effect Type"))
    if not domains and facts.get("Targets"):
        domains = target_domains(facts["Targets"])
        flags["target_domains"] = "pinned_game_data"
    if not domains and slug in SUB_TARGETS:
        domains = SUB_TARGETS[slug]
        flags["target_domains"] = "wiki_description"
    hps = key_match(row, "Healing per Second")
    heal = key_match(row, "Healing per Pulse", "Healing per Hit")
    if slug == "troop_launcher":
        hps = constants.get("Healing per Second")
        heal = constants.get("Healing per Hit")
    dps = key_match(row, "Damage per Second", "Damage per Second (Primary Target)", "Damage per Second / Initial")
    hit = key_match(
        row,
        "Damage per Attack",
        "Damage per Hit",
        "Damage per Shot",
        "Damage per Hit (Primary Target)",
        "Damage per Hit (Primary)",
        "Damage",
        "Damage per Hit / Hitbox 1",
        "Damage / On Offense",
    )
    interval = first_num(key_match(constants, "Attack Speed", "Heal Speed", "Healing Speed"))
    reach = first_num(key_match(constants, "Range", "Healing Range", "Attack Range"))
    travel = first_num(constants.get("Movement Speed"))
    if reach is None and facts.get("Range") and slug not in ("furnace", "siege_barracks", "troop_launcher"):
        reach = first_num(facts["Range"])
        if reach is not None:
            flags["range_tiles"] = "pinned_game_data"
    if slug == "ruin_witch":
        dps = 0
        hit = None
        flags["dps"] = "wiki_offense_footnote"
    if slug in ("furnace", "siege_barracks", "troop_launcher", "healer", "druid", "unicorn"):
        dps = 0
        hit = None
        flags["dps"] = "non_attacking_role"
    if slug == "super_dragon":
        interval = None
    if slug == "mighty_yak" and dps and hit and not interval:
        interval = round(hit / dps, 6)
        flags["attack_interval_s"] = "derived_effective_from_hit_and_dps"

    if slug == "meteor_golem" and hit is not None and interval:
        dps = hit / interval
        flags["dps"] = "derived_hit_divided_by_interval"
    if slug in ("inferno_dragon", "super_miner") and hit is None and interval and dps is not None:
        hit = round(dps * interval, 6)
        flags["damage_per_attack"] = "derived_from_rounded_initial_dps"
    hp = num(row.get("Hitpoints"))
    if not hp:
        raise ValueError(f"{slug}: invalid hitpoints {row}")
    domain = (
        ("air" if slug in AIR else "ground") if group in {"troops", "sieges"} or slug in AIR | GROUND_SUB else None
    )
    if group == "heroes":
        domain = "air" if slug in ("minion_prince", "dragon_duke") else "ground"
    if group == "pets":
        domain = facts.get("Moves", "").lower() or None
    # All 49 camp units' movement layers were classified when the game roster was added.
    if domain is not None:
        flags["domain"] = "pinned_game_data" if group == "pets" else "movement_classification"
    housing = first_num(constants.get("Housing Space"))
    if group in ("troops", "sieges") and housing is None and facts.get("Housing space"):
        housing = first_num(facts["Housing space"])
        flags["housing"] = "pinned_game_data"
    extras = {}
    if slug == "sky_wagon":
        for t in tables:
            rr = table_records(t)
            if rr and any(k.startswith("Troop Levels /") for k in rr[-1]):
                level_payload = [r for r in rr if first_num(r.get("Level")) == first_num(row.get("Level"))]
                if level_payload:
                    extras["barrel_payload"] = compact(level_payload[-1])
    return {
        "level": first_num(row.get("Level")),
        "housing": housing,
        "hp": hp,
        "dps": dps,
        "damage_per_attack": hit,
        "attack_interval_s": interval,
        "hps": hps,
        "heal_per_attack": heal,
        "range_tiles": reach,
        "movement_speed": travel,
        "domain": domain,
        "target_domains": domains,
        "targets": ", ".join(domains),
        "attack_type": key_match(constants, "Attack Type", "Effect Type"),
        "preferred_target": key_match(constants, "Preferred Target", "Preferred Healing Target"),
        "immune_to_spells": group == "sieges",
        "domain_options": ["ground", "air"] if slug == "grand_warden" else ([domain] if domain else []),
        "damage_mode": MODES.get(slug, "direct"),
        "mechanics": MECHANICS.get(slug, constants.get("Special Ability", "")),
        "wiki_constants": constants,
        "wiki_level_stats": row,
        "additional_stats": extras,
        "wiki_url": wiki,
        "source_url": wiki + "?oldid=" + str(doc["revid"]),
        "data_sources": flags,
        "source_title": doc["title"],
        "revision": doc["revid"],
        "reference_slug": ref.get("slug"),
        "group": group,
    }


LEVEL_KEYS = (
    "hp",
    "dps",
    "damage_per_attack",
    "hps",
    "heal_per_attack",
    "attack_interval_s",
    "wiki_level_stats",
    "additional_stats",
)


def levels_for(slug, record, doc, ref):
    if record["group"] not in ("troops", "summons", "sieges") or record["level"] is None:
        return {}
    levels = {}
    for level in range(1, record["level"]):
        try:
            other = profile(slug, record["group"], doc, ref, level)
        except KeyError:
            continue  # excludes starred event-only levels and gaps in the source
        levels[level] = {key: other[key] for key in LEVEL_KEYS}
    return levels


def write_levels(path, levels):
    import gzip  # noqa: PLC0415

    # A deterministic, indexed sidecar keeps all lower-level records out of model prompts.
    data = json.dumps(levels, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    path.write_bytes(gzip.compress(data, compresslevel=9, mtime=0))


def read_article(revision):
    import requests  # noqa: PLC0415
    from bs4 import BeautifulSoup  # noqa: PLC0415

    r = requests.get(
        BASE + "/api.php",
        params={"action": "parse", "oldid": revision, "prop": "text|revid", "format": "json"},
        timeout=30,
    )
    r.raise_for_status()
    data = r.json()["parse"]
    soup = BeautifulSoup(data["text"]["*"], "html.parser")
    tables = []
    for table in soup.select("table.wikitable"):
        rr = []
        for tr in table.select("tr"):
            if tr.find_parent("table") is not table:
                continue
            cells = [
                [x.get_text(" ", strip=True).replace("\xa0", " "), x.get("rowspan", 1), x.get("colspan", 1), x.name]
                for x in tr.find_all(["th", "td"], recursive=False)
            ]
            if cells:
                rr.append(cells)
        if rr:
            tables.append(rr)
    return {"title": data["title"], "revid": data["revid"], "tables": tables}


def main():
    import requests  # noqa: PLC0415

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    canon = json.loads((ROOT / "data/troop_combat.json").read_text())
    snapshots = {}
    for g in ("troops", "heroes", "pets"):
        r = requests.get(MIRROR + g + ".json", timeout=30)
        r.raise_for_status()
        snapshots.update({e["slug"]: e for e in r.json()["entries"]})
    levels = {}
    for slug, entry in canon["profiles"].items():
        doc = read_article(entry["revision"])
        ref = snapshots.get(entry["reference_slug"])
        rebuilt = profile(slug, entry["group"], doc, ref)
        lower = levels_for(slug, rebuilt, doc, ref)
        if lower:
            levels[slug] = lower
        canon["profiles"][slug] = rebuilt
    write_levels(args.out.with_name("combat_levels.json.gz"), levels)
    args.out.write_text(json.dumps(canon, ensure_ascii=False, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
