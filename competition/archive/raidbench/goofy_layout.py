"""Convert published Goofy Goblins TH19 placements to a RaidBench board.

Positions use native builder tiles. A scored building is represented by a
single integer target at the lower-index central tile of its full footprint.
All source records, including inactive traps, remain available in placements.
The published placements specify no levels. We assume the editor's TH19-max
values, scale HP/DPS by 0.1, and use native tile ranges. The returned damage
has no global RaidBench calibration applied. Special attacks remain proxies.
This adapter rejects unfamiliar object types and unsupported weapon variants
so later layouts never silently inherit the wrong combat model.

Sources for the featured defenses and excluded markers
https://supercell.com/en/games/clashofclans/blog/release-notes/the-clash-of-titans-update-is-rolling-out/
https://supercell.com/en/games/clashofclans/blog/release-notes/town-hall-18-crash-lands-update/
https://goofygoblins.gg/_nuxt/ahRnpdv6.js
https://goofygoblins.gg/_nuxt/C4VJePMX.js
https://clashofclans.fandom.com/wiki/Multiplayer_Battles
"""

from collections import Counter
from copy import deepcopy

# width in tiles, raw HP, raw DPS, native range. Null catalog fields stay None.
# The five mode-sensitive IDs in this fixture use their explicit variants.
# Source catalog ahRnpdv6.js plus overlay definitions in C4VJePMX.js.
BOARD_SIZE = 44
_TH19 = {
    "air-bomb": (1, None, None, None),
    "air-defense": (3, 2150, 790, 10),
    "air-sweeper": (2, 1050, None, 15),
    "army-camp": (4, 950, 0, None),
    "b-o-b-s-hut": (2, 250, None, None),
    "barracks": (3, 1520, 0, None),
    "blacksmith": (3, 1600, 0, None),
    "bomb": (1, None, None, None),
    "bomb-tower": (3, 3050, 122, 6),
    "builder-s-hut": (2, 2200, 195, 7),
    "clan-castle": (3, 6200, 0, 13),
    "crafting-station": (3, None, 125, 12),
    "dark-barracks": (3, 1100, 0, None),
    "dark-elixir-drill": (3, 1650, 0, None),
    "dark-elixir-storage": (3, 4900, 0, None),
    "dark-spell-factory": (3, 1070, 0, None),
    "elixir-collector": (3, 1450, 0, None),
    "elixir-storage": (3, 4400, 0, None),
    "firecracker-tower": (3, 6700, 280, 10),
    "firespitter": (3, 5300, 456, 16),
    "giant-bomb": (2, None, None, None),
    "giga-bomb": (2, None, None, None),
    "gold-mine": (3, 1450, 0, None),
    "gold-storage": (3, 4400, 0, None),
    "guardian-shrine": (3, 2000, 450, 11),
    "helper-hut": (3, 500, None, None),
    "hero-banner": (2, None, None, None),
    "hero-hall": (4, 6200, 0, None),
    "hidden-tesla": (2, 1950, 210, 7),
    "inferno-tower": (2, 5100, 155, 10),
    "laboratory": (3, 1550, 0, None),
    "monolith": (3, 5959, 225, 11),
    "mortar": (3, 2550, 72, 11),
    "multi-archer-tower": (3, 5900, 137, 10),
    "multi-gear-tower": (3, 4700, 770, 8),
    "pet-house": (3, 1400, 0, None),
    "revenge-tower": (3, 6200, None, 11),
    "ricochet-cannon": (3, 6500, 440, 9),
    "seeking-air-mine": (1, None, None, None),
    "skeleton-trap": (1, None, None, None),
    "spell-factory": (3, 1220, 0, None),
    "spell-tower": (2, 3200, None, 9),
    "spiky-tower": (3, 6363, None, None),
    "spring-trap": (1, None, None, None),
    "squad-barracks": (3, 1160, 0, None),
    "super-wizard-tower": (3, 6300, 320, 8),
    "tornado-trap": (1, None, None, None),
    "town-hall": (4, 11200, 0, None),
    "wall": (1, 15000, 0, None),
    "wizard-tower": (3, 3300, 110, 7),
    "workshop": (4, 1800, 0, None),
    "x-bow": (3, 5450, 270, 14),
}
FOOTPRINTS = {kind: row[0] for kind, row in _TH19.items()}

TRAPS = {
    "air-bomb",
    "bomb",
    "giant-bomb",
    "giga-bomb",
    "seeking-air-mine",
    "skeleton-trap",
    "spring-trap",
    "tornado-trap",
}
# Per-type combat mapping. An omitted range/domain inherits the named
# benchmark profile; a numeric radius here is described by the corresponding
# note. Absent building levels in the source are never guessed.
_RULES = {}


def _rule(ids, profile, note, domain=None, reach=None):
    for name in ids.split():
        _RULES[name] = (profile, domain, reach, note)


_rule(
    "town-hall", "town_hall", "Unarmed TH19. Destroying this scores the Town Hall star."
)
_rule(
    "clan-castle",
    "clan_castle",
    "Scored structure. Garrison composition is retained. Defender combat is omitted.",
)
_rule(
    "elixir-storage gold-storage dark-elixir-storage gold-mine elixir-collector dark-elixir-drill",
    "storage",
    "Resource target. Loot is omitted.",
)
_rule(
    "army-camp b-o-b-s-hut barracks blacksmith dark-barracks dark-spell-factory helper-hut "
    "pet-house spell-factory squad-barracks hero-hall workshop laboratory",
    "storage",
    "Scored non-firing structure.",
)
_rule("air-defense", "air_defense", "Air-only single-target defense.")
_rule(
    "inferno-tower",
    "inferno_tower",
    "Single target. Multi-beam behavior is omitted.",
)
_rule(
    "firecracker-tower",
    "firecracker_tower",
    "Simulator impact splash. Sparks and projectile timing are omitted.",
)
_rule("builder-s-hut", "tower", "Armed builder hut. Repairs are omitted.")
_rule(
    "hidden-tesla",
    "tower",
    "Always visible and active. Surprise activation is omitted.",
)
_rule(
    "wizard-tower super-wizard-tower",
    "tower",
    "Single target. Area damage and target chaining omitted.",
)
_rule("multi-archer-tower", "tower", "Single target. Multiple arrows omitted.")
_rule("multi-gear-tower", "tower", "Single target. Fast-attack cadence omitted.")
_rule("ricochet-cannon", "cannon", "Ground-only single target. Bounce omitted.")
_rule(
    "bomb-tower mortar",
    "cannon",
    "Ground-only single target. Splash, minimum range and death effects omitted.",
)
_rule(
    "monolith",
    "inferno_tower",
    "Single target with fixed damage. Target-HP-based bonus omitted.",
)
_rule(
    "revenge-tower",
    "tower",
    "Fixed generic tower damage. Destruction-dependent activation and stages omitted.",
)
_rule(
    "firespitter",
    "tower",
    "Omnidirectional single target. Firing direction, cone and burst omitted.",
)
_rule(
    "x-bow", "cannon", "Ground-mode single target. Simplified rate of fire.", "ground"
)
_rule(
    "crafting-station",
    "cannon",
    "Cake-A-Pult uses generic cannon HP. Direct hits only. Minimum range and delayed ground splash omitted.",
    "both",
)
_rule(
    "air-sweeper", "tower", "No damaging attack. Directional push omitted.", "none", 0
)
_rule("spell-tower", "tower", "No damaging attack. Spell casting omitted.", "none", 0)
_rule(
    "spiky-tower",
    "firecracker_tower",
    "No proactive attack. Retaliation omitted.",
    "none",
    0,
)
_rule(
    "guardian-shrine",
    "tower",
    "Longshot and shrine are one stationary, scored target.  "
    "single target, no roaming, splash, activation, death blast or separate defender health.",
    "both",
    11,
)

# This adapter has been audited for these weapon variants. A new mode
# requires an explicit model decision. Passive markers keep arbitrary metadata.
_MODES = {
    "guardian-shrine": {"longshot"},
    "x-bow": {"ground"},
    "crafting-station": {"cake-a-pult"},
    "multi-gear-tower": {"fast-attack"},
    "inferno-tower": {"multi"},
}


def to_raid_layout(source, profiles):
    """Return a fresh layout, source evidence and per-type mapping audit.

    Supplied profiles are RaidBench's UNCALIBRATED hp,dps,range,domain tuples.
    This function never applies the global damage multiplier or mutates inputs.
    """
    if not isinstance(source, dict) or source.get("thLevel") != 19:
        raise ValueError("expected a published TH19 layout")
    if not isinstance(source.get("slug"), str) or not source["slug"]:
        raise ValueError("missing published layout slug")
    records = source.get("buildings")
    if not isinstance(records, list) or not records:
        raise ValueError("expected a nonempty source placement list")

    occupied, placements, buildings, walls = {}, [], [], []
    categories, types, audit = Counter(), Counter(), {}
    for i, raw in enumerate(records):
        if not isinstance(raw, dict) or not isinstance(raw.get("defId"), str):
            raise ValueError(f"invalid placement at source index {i}")
        kind = raw["defId"]
        if kind not in FOOTPRINTS:
            raise ValueError(f"unknown source object {kind!r} at index {i}")
        n = FOOTPRINTS[kind]
        x, y = raw.get("x"), raw.get("y")
        if (
            type(x) is not int
            or type(y) is not int
            or min(x, y) < 0
            or max(x + n, y + n) > BOARD_SIZE
        ):
            raise ValueError(
                f"out-of-bounds or noninteger footprint for {kind} at {(x, y)}"
            )
        for yy in range(y, y + n):
            for xx in range(x, x + n):
                if (xx, yy) in occupied:
                    raise ValueError(
                        f"overlapping footprints at {(xx, yy)} from {kind} and {occupied[xx, yy]}"
                    )
                occupied[xx, yy] = kind
        footprint = [x, y, n, n]
        cat, profile, note, mode = "target", None, None, raw.get("mode")
        if kind == "wall":
            cat, note = (
                "wall",
                "Individual destructible wall tile. Generic wall health.",
            )
            walls.append([x, y])
        elif kind in TRAPS:
            cat, note = (
                "trap",
                "Source-only trap. No trigger, damage or destruction credit.",
            )
        elif kind == "hero-banner":
            cat, note = (
                "hero_banner",
                "Untargetable banner. Defending hero behavior omitted.",
            )
        else:
            if kind not in _RULES:
                raise ValueError(f"no combat mapping for {kind!r}")
            if (kind in _MODES and mode not in _MODES[kind]) or (
                kind not in _MODES and mode is not None
            ):
                raise ValueError(f"unsupported {kind} mode {mode!r}")
            profile, domain, reach, note = _RULES[kind]
            hp, dps, r, targets = profiles[profile]
            targets = targets if domain is None else domain
            _, editor_hp, editor_dps, editor_range = _TH19[kind]
            if editor_hp is not None:
                hp = editor_hp / 10
            if editor_dps is not None:
                dps = editor_dps / 10
            if editor_range is not None:
                r = editor_range
            if reach is not None:
                r = reach
            if targets == "none":
                dps, r = 0, 0
            b = {
                "id": f"{kind}_{i}",
                "kind": kind.replace("-", "_"),
                "source_type": kind,
                "source_index": i,
                "combat_profile": "th19_editor/" + kind + ("/" + mode if mode else ""),
                "footprint": footprint.copy(),
                "x": x + (n - 1) // 2,
                "y": y + (n - 1) // 2,
                "hp": hp,
                "dps": dps,
                "range": r,
                "targets": targets,
            }
            if kind == "guardian-shrine" and mode == "longshot":
                # Preserve the variant label in the actor's visible identity.
                b["kind"] = "guardian_shrine_longshot"
            buildings.append(b)
        placements.append(
            {
                "source_index": i,
                "source_type": kind,
                "category": cat,
                "source": deepcopy(raw),
                "footprint": footprint,
            }
        )
        categories[cat] += 1
        types[kind] += 1
        audit[kind] = {
            "category": cat,
            "fallback_profile": profile,
            "footprint_size": n,
            "limitation": note,
        }
    if types["town-hall"] != 1:
        raise ValueError("published layout must have exactly one Town Hall")
    return {
        "id": "published_" + source["slug"],
        "width": BOARD_SIZE,
        "height": BOARD_SIZE,
        "walls": walls,
        "buildings": buildings,
        "placements": placements,
        "source_metadata": deepcopy(
            {k: v for k, v in source.items() if k != "buildings"}
        ),
        "audit": {
            "source_records": len(records),
            "by_category": dict(categories),
            "by_source_type": dict(sorted(types.items())),
            "crosswalk": {k: dict(v, count=types[k]) for k, v in sorted(audit.items())},
            "stat_assumption": "TH19-max editor stats, HP/DPS divided by 10. Publication does not report levels.",
            "omitted_combat": "Buildings use point targets, walls use simulator HP, traps and heroes are inactive.",
            "fallback_stats": {
                "crafting-station": "generic cannon HP",
                "revenge-tower": "generic tower DPS",
            },
            "occupied_tiles": len(occupied),
            "translation": [0, 0],
            "coordinate_rule": "origin is top-left. Point targets use origin + floor((size - 1) / 2)",
        },
    }
