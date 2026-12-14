"""Reproducible raid maps, including generated maps and published reference fixtures."""

import hashlib
import json
import random
from pathlib import Path

from .goofy_layout import to_raid_layout

SIZE = 25
DEFENSE_DAMAGE_FACTOR = 1.7
FAMILIES = {
    "reference": ["reference"],
    "published": ["central_cc_longshot"],
    "train": ["paired_rooms", "central_keep", "broken_lanes"],
    "dev": ["split_keep"],
    "test": ["staggered_courts", "crossroads"],
}
# Independent simulator tuning, in the simulator's scaled hit points/second.
# Keep the same unit definitions for source and generated bases.
PROFILES = {
    "town_hall": (1000, 0, 0, "none"),
    "clan_castle": (535, 0, 0, "none"),
    "storage": (430, 0, 0, "none"),
    "tower": (390, 34, 4.0, "both"),
    "cannon": (505, 50, 4.0, "ground"),
    "air_defense": (325, 67, 5.0, "air"),
    "inferno_tower": (450, 61, 4.5, "both"),
    "firecracker_tower": (640, 54, 4.5, "both"),
}


def _building(kind, point, index):
    hp, dps, reach, targets = PROFILES[kind]
    return {
        "id": f"{kind}_{index}",
        "kind": kind,
        "x": point[0],
        "y": point[1],
        "hp": hp,
        "dps": dps,
        "range": reach,
        "targets": targets,
    }


def _line(a, b):
    x, y = a
    ex, ey = b
    if x != ex and y != ey:
        raise ValueError(f"non-orthogonal wall from {a} to {b}")
    return {
        (i, j)
        for i in range(min(x, ex), max(x, ex) + 1)
        for j in range(min(y, ey), max(y, ey) + 1)
    }


def _box(x, y, w, h):
    return (
        _line((x, y), (x + w, y))
        | _line((x, y), (x, y + h))
        | _line((x + w, y), (x + w, y + h))
        | _line((x, y + h), (x + w, y + h))
    )


# Each split has disjoint wall topologies. Boxes and line segments are authored
# independently of the reference. Each family sets its own Hall and Castle.
_SHAPES = {
    "paired_rooms": (
        [(3, 5, 8, 12), (13, 5, 8, 12)],
        [],
        [(11, 10), (13, 13)],
        (7, 13),
        (17, 8),
    ),
    "central_keep": (
        [(4, 4, 16, 16), (8, 8, 8, 8)],
        [],
        [(4, 9), (20, 16), (13, 8)],
        (12, 12),
        (6, 16),
    ),
    "broken_lanes": (
        [],
        [
            ((3, 5), (18, 5)),
            ((7, 9), (21, 9)),
            ((4, 14), (17, 14)),
            ((8, 19), (22, 19)),
            ((3, 5), (3, 8)),
            ((21, 9), (21, 12)),
            ((4, 11), (4, 14)),
        ],
        [],
        (17, 17),
        (6, 7),
    ),
    "split_keep": (
        [(3, 3, 7, 7), (14, 14, 7, 7)],
        [((7, 11), (7, 17)), ((7, 17), (13, 17))],
        [(10, 6), (17, 14)],
        (6, 6),
        (18, 17),
    ),
    "staggered_courts": (
        [(3, 3, 6, 6), (10, 7, 6, 6), (4, 14, 7, 6), (17, 13, 5, 6)],
        [],
        [(9, 7), (13, 13), (8, 14), (17, 15)],
        (19, 16),
        (7, 17),
    ),
    "crossroads": (
        [(3, 3, 7, 7), (14, 3, 7, 7), (3, 14, 7, 7), (14, 14, 7, 7)],
        [((10, 12), (14, 12))],
        [(10, 8), (14, 8), (10, 16), (14, 16)],
        (12, 7),
        (12, 18),
    ),
}


def _orient(p, n):
    x, y = p
    if n >= 4:
        x = SIZE - 1 - x
    for _ in range(n % 4):
        x, y = SIZE - 1 - y, x
    return (x, y)


def _rng(family, seed):
    token = f"raid-layout-v1:{family}:{seed}".encode()
    return random.Random(int.from_bytes(hashlib.sha256(token).digest(), "big"))


def _jitter(occupied, p, rng, radius=1):
    x, y = p
    # Distinct legal tiles; a blocked starting center never overwrites a wall.
    candidates = [
        (i, j)
        for i in range(max(2, x - radius), min(SIZE - 3, x + radius) + 1)
        for j in range(max(2, y - radius), min(SIZE - 3, y + radius) + 1)
        if (i, j) not in occupied
    ]
    return rng.choice(candidates) if candidates else None


def get_layout(family="reference", seed=0):
    """Return a fresh, JSON-compatible map.

    Rotations/reflections of the reference stay in its own split; never use
    reference-family seeds to train or select policies. The native published map
    is immutable across seeds. Train, dev and test families are original designs.
    """
    raw = _raw_layout(family, seed)
    calibrated = [
        dict(b, dps=round(b["dps"] * DEFENSE_DAMAGE_FACTOR, 8))
        for b in raw["buildings"]
    ]
    return dict(raw, buildings=calibrated)


def _raw_layout(family, seed):
    if type(seed) is not int or seed < 0:
        raise ValueError("layout seed must be a nonnegative integer")
    if family == "central_cc_longshot":
        # Published layouts never rotate or jitter. The seed controls combat ties only.
        src = Path(__file__).parent / "data" / "central_cc_longshot.json"
        layout = to_raid_layout(json.loads(src.read_text(encoding="utf-8")), PROFILES)
        return dict(layout, id="central_cc_longshot")
    rng = _rng(family, seed)
    if family == "reference":
        src = json.loads(
            (Path(__file__).resolve().parent / "data" / "base_th19.json").read_text()
        )
        src["id"] = f"reference:{seed}"
        if seed:
            occupied = {tuple(w) for w in src["walls"]} | {
                (b["x"], b["y"]) for b in src["buildings"]
            }
            # Gently alter two perimeter buildings. Never move the Hall, Castle,
            # or signature inner defenses; these remixes are diagnostic only.
            for kind in ("storage", "tower"):
                b = rng.choice([b for b in src["buildings"] if b["kind"] == kind])
                origin = b["x"], b["y"]
                pos = _jitter(occupied, origin, rng)
                if pos:
                    occupied.remove(origin)
                    occupied.add(pos)
                    b["x"], b["y"] = pos
            orient = rng.randrange(8)
            for b in src["buildings"]:
                b["x"], b["y"] = _orient((b["x"], b["y"]), orient)
            src["walls"] = [
                list(w) for w in sorted(_orient(w, orient) for w in src["walls"])
            ]
        return src
    if family not in _SHAPES:
        raise ValueError(f"unknown layout family {family!r}")
    boxes, segments, gates, hall, castle = _SHAPES[family]
    walls = set()
    for box in boxes:
        walls.update(_box(*box))
    for a, b in segments:
        walls.update(_line(a, b))
    walls.difference_update(gates)
    occupied = walls | {hall, castle}
    placements = [("town_hall", hall), ("clan_castle", castle)]
    kinds = (
        ["firecracker_tower"] * 2
        + ["inferno_tower"] * 3
        + ["air_defense"] * 4
        + ["cannon"] * 3
        + ["tower"] * 7
        + ["storage"] * 9
    )
    # Keep a moat around the perimeter for deployment. Distribute defenses
    # across 16 sectors instead of piling them all on the first sampled tile.
    anchors = [(x, y) for x in (4, 9, 15, 20) for y in (4, 9, 15, 20)]
    while len(anchors) < len(kinds):
        anchors += anchors[:]
    rng.shuffle(kinds)
    for i, kind in enumerate(kinds):
        if i % 16 == 0:
            group = anchors[i : i + 16]
            rng.shuffle(group)
            anchors[i : i + 16] = group
        pos = _jitter(occupied, anchors[i], rng, 2)
        if pos is None:
            valid = [
                (x, y)
                for x in range(2, SIZE - 2)
                for y in range(2, SIZE - 2)
                if (x, y) not in occupied
            ]
            pos = rng.choice(valid)
        occupied.add(pos)
        placements.append((kind, pos))
    orient = rng.randrange(8)
    return {
        "id": f"{family}:{seed}",
        "width": SIZE,
        "height": SIZE,
        "buildings": [
            _building(k, _orient(p, orient), i) for i, (k, p) in enumerate(placements)
        ],
        "walls": [list(w) for w in sorted(_orient(w, orient) for w in walls)],
    }
