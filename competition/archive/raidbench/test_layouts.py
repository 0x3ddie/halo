import copy
import json
import unittest
from pathlib import Path

from .goofy_layout import to_raid_layout
from .layouts import DEFENSE_DAMAGE_FACTOR, FAMILIES, PROFILES, get_layout


def canonical_walls(layout):
    """All 8 orientations for checking geographic leakage."""
    n = layout["width"] - 1
    wall = {tuple(w) for w in layout["walls"]}
    out = []
    for mirrored in (False, True):
        pts = {(n - x if mirrored else x, y) for x, y in wall}
        for _ in range(4):
            out.append(pts)
            pts = {(n - y, x) for x, y in pts}
    return out


class LayoutTests(unittest.TestCase):
    def test_families_hold_out_geographies(self):
        reference = get_layout()
        all_ids = [f for fs in FAMILIES.values() for f in fs]
        self.assertEqual(len(set(all_ids)), len(all_ids))
        expected = set(map(tuple, reference["walls"]))
        sigs = set()
        for f in all_ids:
            walls = canonical_walls(get_layout(f, 91))
            sign = min(tuple(sorted(s)) for s in walls)
            self.assertNotIn(sign, sigs)
            sigs.add(sign)
            if f != "reference":
                # Near-duplicate check invariant to rotations/reflections.
                self.assertLess(
                    max(len(expected & s) / len(expected | s) for s in walls), 0.25
                )
                self.assertEqual(
                    sign,
                    min(tuple(sorted(s)) for s in canonical_walls(get_layout(f, 0))),
                )

    def test_integrity_and_immutability(self):
        for family in sum(FAMILIES.values(), []):
            for seed in range(12):
                with self.subTest(family=family, seed=seed):
                    layout = get_layout(family, seed)
                    check = copy.deepcopy(layout)
                    layout["buildings"][0]["hp"] = 0
                    self.assertEqual(check, get_layout(family, seed))
                    bs = check["buildings"]
                    pts = [(b["x"], b["y"]) for b in bs] + [
                        tuple(w) for w in check["walls"]
                    ]
                    self.assertEqual(len(set(pts)), len(pts))
                    self.assertEqual(len({b["id"] for b in bs}), len(bs))
                    self.assertEqual(sum(b["kind"] == "town_hall" for b in bs), 1)
                    for b in bs:
                        if family not in FAMILIES["published"]:
                            self.assertIn(b["kind"], PROFILES)
                        self.assertGreater(b["hp"], 0)
                        self.assertIn(b["targets"], ("none", "ground", "air", "both"))
                    margin = 0 if family in FAMILIES["published"] else 1
                    self.assertTrue(
                        all(
                            margin <= x < check["width"] - margin
                            and margin <= y < check["height"] - margin
                            for x, y in pts
                        )
                    )

    def test_distinct_compositions(self):
        for family in sum(FAMILIES.values(), []):
            serialized = set()
            for s in range(12):
                data = get_layout(family, s)
                del data["id"]
                serialized.add(json.dumps(data, sort_keys=True))
            self.assertEqual(
                len(serialized), 1 if family in FAMILIES["published"] else 12
            )

    def test_human_checked_reference_landmarks(self):
        base = get_layout()
        raw = json.loads(
            (Path(__file__).parent / "data" / "base_th19.json").read_text()
        )
        self.assertEqual(base["walls"], raw["walls"])
        self.assertEqual(
            [(b["id"], b["x"], b["y"]) for b in base["buildings"]],
            [(b["id"], b["x"], b["y"]) for b in raw["buildings"]],
        )

        def ps(k):
            return {(b["x"], b["y"]) for b in base["buildings"] if b["kind"] == k}

        self.assertEqual(ps("town_hall"), {(6, 6)})
        self.assertEqual(ps("clan_castle"), {(12, 14)})
        self.assertEqual(ps("firecracker_tower"), {(5, 14), (16, 13)})
        self.assertEqual(ps("inferno_tower"), {(3, 3), (6, 12), (17, 17)})
        self.assertTrue({(19, 20), (20, 19)} <= ps("storage"))

    def test_defensive_damage_calibrated_once_in_all_splits(self):
        raw = json.loads(
            (Path(__file__).parent / "data" / "base_th19.json").read_text()
        )
        reference = {b["id"]: b["dps"] for b in raw["buildings"]}
        new = json.loads(
            (Path(__file__).parent / "data" / "central_cc_longshot.json").read_text()
        )
        native = {b["id"]: b["dps"] for b in to_raid_layout(new, PROFILES)["buildings"]}
        self.assertEqual(DEFENSE_DAMAGE_FACTOR, 1.7)
        for family in sum(FAMILIES.values(), []):
            for b in get_layout(family, 11)["buildings"]:
                original = (
                    reference[b["id"]]
                    if family == "reference"
                    else native[b["id"]]
                    if family in FAMILIES["published"]
                    else PROFILES[b["kind"]][1]
                )
                self.assertAlmostEqual(b["dps"], original * DEFENSE_DAMAGE_FACTOR)
            first = get_layout(family, 11)
            first["buildings"][0]["dps"] = -10
            self.assertNotEqual(first, get_layout(family, 11))

    def test_invalid(self):
        for family, seed in [
            ("train", 0),
            ("unknown", 1),
            ("reference", True),
            ("reference", -1),
            ("reference", 1.1),
        ]:
            with self.assertRaises(ValueError):
                get_layout(family, seed)
