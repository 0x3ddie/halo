"""Structural regressions for the one published base used as a reference."""

import json
import unittest
from copy import deepcopy
from pathlib import Path

from .engine import RaidEnv
from .goofy_layout import BOARD_SIZE, FOOTPRINTS, to_raid_layout
from .layouts import PROFILES
from .roster import DEFAULT_ARMY, ROSTER

DATA = Path(__file__).parent / "data" / "central_cc_longshot.json"


class PublishedLayoutTests(unittest.TestCase):
    def setUp(self):
        self.src = json.loads(DATA.read_text())
        self.board = to_raid_layout(self.src, PROFILES)

    def test_every_placement_accounted_for(self):
        board = self.board
        self.assertEqual((board["width"], board["height"]), (44, 44))
        self.assertEqual(board["audit"]["source_records"], 500)
        self.assertEqual(len(board["audit"]["crosswalk"]), 52)
        self.assertEqual(
            board["audit"]["by_category"],
            {"wall": 350, "target": 97, "trap": 49, "hero_banner": 4},
        )
        self.assertEqual(len(board["buildings"]), 97)
        self.assertEqual(
            board["source_metadata"],
            {k: v for k, v in self.src.items() if k != "buildings"},
        )
        self.assertEqual(
            [p["source"] for p in board["placements"]], self.src["buildings"]
        )
        self.assertEqual(
            [p["source_index"] for p in board["placements"]], list(range(500))
        )
        source_walls = sorted(
            (p["x"], p["y"]) for p in self.src["buildings"] if p["defId"] == "wall"
        )
        self.assertEqual(sorted(map(tuple, board["walls"])), source_walls)
        all_cells = set()
        for entry in board["placements"]:
            x, y, w, h = entry["footprint"]
            self.assertEqual([x, y], [entry["source"]["x"], entry["source"]["y"]])
            self.assertEqual(w, h)
            self.assertEqual(w, FOOTPRINTS[entry["source_type"]])
            for px in range(x, x + w):
                for py in range(y, y + h):
                    self.assertTrue(0 <= px < BOARD_SIZE and 0 <= py < BOARD_SIZE)
                    self.assertNotIn((px, py), all_cells)
                    all_cells.add((px, py))
        self.assertEqual(len(all_cells), board["audit"]["occupied_tiles"])
        self.assertEqual(len(all_cells), 1274)

    def test_anchors_modes_and_unscaled_combat(self):
        bs = self.board["buildings"]

        def get(kind):
            return next(b for b in bs if b["source_type"] == kind)

        for name, origin, center, n in [
            ("town-hall", [3, 20], [4, 21], 4),
            ("clan-castle", [18, 21], [19, 22], 3),
            ("guardian-shrine", [21, 21], [22, 22], 3),
        ]:
            b = get(name)
            self.assertEqual(b["footprint"], [*origin, n, n])
            self.assertEqual([b["x"], b["y"]], center)
        p = self.board["placements"][get("clan-castle")["source_index"]]
        self.assertEqual(p["source"]["troops"], "1x76-2x10-1x1-1x63")
        g = get("guardian-shrine")
        self.assertEqual(
            (g["kind"], g["range"], g["targets"]),
            ("guardian_shrine_longshot", 11, "both"),
        )
        self.assertEqual((g["hp"], g["dps"]), (200, 45))
        self.assertEqual(
            (get("firecracker-tower")["hp"], get("firecracker-tower")["range"]),
            (670, 10),
        )
        self.assertEqual(
            (get("multi-gear-tower")["dps"], get("multi-gear-tower")["range"]), (77, 8)
        )
        self.assertEqual(get("inferno-tower")["range"], 10)
        self.assertEqual(get("x-bow")["range"], 14)
        self.assertEqual(get("spiky-tower")["dps"], 0)
        self.assertEqual(get("air-sweeper")["dps"], 0)
        self.assertEqual(get("spell-tower")["dps"], 0)
        self.assertEqual(get("crafting-station")["targets"], "both")
        self.assertTrue(
            all(b["targets"] == "ground" for b in bs if b["source_type"] == "x-bow")
        )
        self.assertEqual(get("firecracker-tower")["dps"], 28)
        self.assertEqual(len([b for b in bs if b["kind"] == "hidden_tesla"]), 5)
        self.assertFalse(
            any(b["kind"] == "hero_banner" or "trap" in b["kind"] for b in bs)
        )
        self.assertEqual(
            RaidEnv(self.board, ROSTER, DEFAULT_ARMY).result()["total_buildings"], 97
        )

    def test_independence_and_rejection(self):
        original = deepcopy(self.src)
        b = self.board["buildings"][0]
        b["footprint"][0] = -8
        self.board["placements"][0]["source"]["troops"] = "changed"
        self.assertEqual(self.src, original)
        self.assertEqual(
            to_raid_layout(self.src, PROFILES)["placements"][0]["footprint"][:2],
            [18, 21],
        )
        for change, regex in [
            ({"defId": "unrecognized-new-attack"}, "unknown source object"),
            ({"x": 44}, "out-of-bounds"),
            ({"y": True}, "noninteger"),
            ({"x": 3, "y": 20}, "overlapping footprints"),
        ]:
            bad = deepcopy(original)
            bad["buildings"][0].update(change)
            with self.assertRaisesRegex(ValueError, regex):
                to_raid_layout(bad, PROFILES)
        bad = deepcopy(original)
        next(r for r in bad["buildings"] if r["defId"] == "guardian-shrine")["mode"] = (
            "new-mode"
        )
        with self.assertRaisesRegex(ValueError, "unsupported guardian-shrine mode"):
            to_raid_layout(bad, PROFILES)


if __name__ == "__main__":
    unittest.main()
