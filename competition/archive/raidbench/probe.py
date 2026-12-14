"""A development-only matched pair for the offline simulator; no model or network."""

import json
from copy import deepcopy

from .layouts import DEFENSE_DAMAGE_FACTOR, PROFILES
from .policies import rollout_opening

SEED = 1234
SLOT = 2
ARMY = {"dragon": 2}

# A fresh development fixture, with six fixed non-attacking buildings. All six
# together are mirror-symmetric about x=12. No published or held-out map is used.
_FIXED = (
    ("hall", "town_hall", 12, 12),
    ("castle", "clan_castle", 12, 5),
    ("left_store", "storage", 5, 12),
    ("right_store", "storage", 19, 12),
    ("left_rear_store", "storage", 7, 17),
    ("right_rear_store", "storage", 17, 17),
)


def _building(bid, kind, x, y):
    hp, damage, reach, targets = PROFILES[kind]
    return {
        "id": bid,
        "kind": kind,
        "x": x,
        "y": y,
        "hp": hp,
        "dps": round(damage * DEFENSE_DAMAGE_FACTOR, 8),
        "range": reach,
        "targets": targets,
    }


def build_pair():
    """The only differing field of the two layout dictionaries is one x coordinate."""
    west = {
        "id": "dev_probe",
        "width": 25,
        "height": 25,
        "walls": [],
        "buildings": [_building(*row) for row in _FIXED],
    }
    west["buildings"].append(_building("movable", "air_defense", 6, 11))
    east = deepcopy(west)
    east["buildings"][-1]["x"] = 18
    return {"defense_west": west, "defense_east": east}


def run_probe():
    """Execute all four episodes; every outcome is computed by RaidEnv."""
    boards = build_pair()
    cases = {}
    for label, board in boards.items():
        outcomes = {
            side: rollout_opening(board, ARMY, side, SLOT, SEED) for side in ("W", "E")
        }
        score = {
            side: (row["stars"], row["destruction_pct"])
            for side, row in outcomes.items()
        }
        preferred = "tie" if score["W"] == score["E"] else max(score, key=score.get)
        cases[label] = {
            "tower_xy": [board["buildings"][-1][k] for k in ("x", "y")],
            "outcomes": outcomes,
            "preferred": preferred,
        }
    return {
        "scope": "hand-built development diagnostic",
        "seed": SEED,
        "army": ARMY.copy(),
        "slot": SLOT,
        "cases": cases,
        "side_reverses": {case["preferred"] for case in cases.values()} == {"E", "W"},
    }


if __name__ == "__main__":
    print(json.dumps(run_probe(), indent=2, sort_keys=True))
