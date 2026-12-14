"""Full-size synthetic TH19 scouts with independently generated base coordinates.

Families use different compartment layouts. Defenses cluster in different sectors across
seeds. Published and reference fixtures never enter the training generator.
"""

import hashlib
import random

from .goofy_layout import FOOTPRINTS
from .layouts import FAMILIES, get_layout
from .strategy_traps import generated_traps

# A synthetic inventory, shared between generated families; no published coordinates.
_STOCK = {
    "town_hall": 1,
    "clan_castle": 1,
    "air_defense": 4,
    "air_sweeper": 2,
    "x_bow": 4,
    "inferno_tower": 3,
    "ricochet_cannon": 3,
    "multi_archer_tower": 3,
    "mortar": 4,
    "wizard_tower": 3,
    "super_wizard_tower": 2,
    "bomb_tower": 2,
    "hidden_tesla": 5,
    "firespitter": 2,
    "multi_gear_tower": 1,
    "monolith": 1,
    "revenge_tower": 1,
    "spiky_tower": 2,
    "firecracker_tower": 2,
    "builder_s_hut": 5,
    "guardian_shrine_longshot": 1,
    "gold_storage": 4,
    "elixir_storage": 4,
    "dark_elixir_storage": 1,
    "army_camp": 4,
    "gold_mine": 7,
    "elixir_collector": 7,
    "dark_elixir_drill": 3,
    "laboratory": 1,
    "spell_factory": 1,
    "dark_spell_factory": 1,
    "barracks": 1,
    "dark_barracks": 1,
    "hero_hall": 1,
    "pet_house": 1,
    "workshop": 1,
    "blacksmith": 1,
}
_BANDS = {
    "paired_rooms": ([8, 20, 32], [12, 28]),
    "central_keep": ([12, 28], [12, 20, 28]),
    "broken_lanes": ([8, 16, 28], [8, 24, 36]),
    "split_keep": ([12, 24, 32], [16, 28]),
    "staggered_courts": ([8, 24, 36], [8, 20, 32]),
    "crossroads": ([8, 20, 32], [8, 20, 32]),
}


def strategy_map(family, seed=0):
    if family not in _BANDS:
        return get_layout(family, seed)
    rng = random.Random(
        int.from_bytes(hashlib.sha256(f"strategy-map-v2/{family}/{seed}".encode()).digest()[:8], "big")
    )
    positions = [(2 + 4 * i, 2 + 4 * j) for i in range(10) for j in range(10)]
    rng.shuffle(positions)
    # Bias anti-air and anti-ground toward opposite flanks, varying by family/seed.
    cx, cy = rng.choice([(7, 9), (36, 11), (7, 33), (34, 34), (21, 20)])

    def take(kind):
        if kind in {"air_defense", "air_sweeper"}:
            dest = (cx, cy)
        elif kind in {"ricochet_cannon", "bomb_tower", "mortar"}:
            dest = (43 - cx, 43 - cy)
        elif kind == "town_hall":
            dest = rng.choice([(13, 17), (22, 22), (30, 26)])
        else:
            return positions.pop()
        pt = min(positions, key=lambda p: (p[0] - dest[0]) ** 2 + (p[1] - dest[1]) ** 2 + rng.uniform(0, 50))
        positions.remove(pt)
        return pt

    buildings = []
    occupied = set()
    for kind, count in _STOCK.items():
        for i in range(count):
            k = "guardian-shrine" if kind == "guardian_shrine_longshot" else kind.replace("_", "-")
            size = FOOTPRINTS.get(k, 3)
            x, y = take(kind)
            w = [x, y, size, size]
            occupied.update((x + dx, y + dy) for dx in range(size) for dy in range(size))
            buildings.append(
                {"id": f"{kind}_{i}", "kind": kind, "x": x + (size - 1) // 2, "y": y + (size - 1) // 2, "footprint": w}
            )
    xs, ys = _BANDS[family]
    # Each 4-tile plot starts at 2 modulo 4. Place partitions in its one-tile corridors.
    walls = set()
    for vertical, bands in [(True, xs), (False, ys)]:
        for band in bands:
            gates = {rng.randrange(4, 39) for _ in range(2)}
            for i in range(2, 42):
                p = (band + 1, i) if vertical else (i, band + 1)
                if p not in occupied and i not in gates:
                    walls.add(p)
    placements = generated_traps(44, 44, occupied | walls, rng)
    # Standard public army-link IDs; choose without consulting an episode outcome.
    local_guard = rng.choice(["3x8", "2x13", "3x58-1x63", "2x59"])
    placements.append({"source_type": "clan-castle", "category": "target", "source": {"troops": local_guard}})
    return {
        "placements": placements,
        "id": "synthetic_th19_" + family,
        "width": 44,
        "height": 44,
        "buildings": buildings,
        "walls": [list(p) for p in sorted(walls)],
    }


assert set(_BANDS) == set(FAMILIES["train"] + FAMILIES["dev"] + FAMILIES["test"])
