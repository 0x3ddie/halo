"""Cross-check the published geometry, model view, deployment and replay."""

import json
import unittest
import xml.etree.ElementTree as ET

from .blueprint import render_blueprint
from .engine import RaidEnv
from .extract_goofygoblins import placement_digest
from .layouts import get_layout
from .model import build_messages
from .roster import DEFAULT_ARMY, ROSTER
from .runner import play, verify_replay


class NativeRaidTests(unittest.TestCase):
    def setUp(self):
        self.layout = get_layout("central_cc_longshot", 0)
        self.env = RaidEnv(self.layout, ROSTER, DEFAULT_ARMY, 0)

    def test_source_identity(self):
        digest = "678e56748f97bdaee240386973b6ea23f26d152801f2064a66cd54df83276ddb"
        self.assertEqual(
            placement_digest([p["source"] for p in self.layout["placements"]]), digest
        )
        self.assertEqual(
            self.layout["source_metadata"]["source"]["placementDigestSha256"], digest
        )
        self.assertEqual(self.layout["audit"]["occupied_tiles"], 1274)
        self.assertEqual(self.layout, get_layout("central_cc_longshot", 37))

    def test_slots_observation_and_model_input(self):
        obs = self.env.observe()
        occupied = set(map(tuple, obs["walls"]))
        for b in obs["buildings"]:
            x, y, w, h = b["footprint"]
            occupied.update((i, j) for i in range(x, x + w) for j in range(y, y + h))
        for side, slots in obs["zones"].items():
            self.assertEqual(len(set(map(tuple, slots))), 5)
            for x, y in slots:
                self.assertTrue(
                    {"N": y == 0, "S": y == 43, "W": x == 0, "E": x == 43}[side]
                )
                self.assertNotIn((x, y), occupied)
        for draft in (False, True):
            visible = json.loads(build_messages(obs, draft=draft)[1]["content"])
            self.assertEqual(visible["size"], [44, 44])
            self.assertEqual(len(visible["buildings"]), 97)
            self.assertIn(
                [3, 20, 4, 4],
                [row[-1] for row in visible["buildings"] if row[0] == "town_hall"],
            )
        obs["buildings"][0]["footprint"][0] = -1
        self.assertEqual(
            self.env.observe()["buildings"][0]["footprint"], [18, 21, 3, 3]
        )

    def test_overlap_rejected_away_from_target_point(self):
        self.layout["walls"].append([3, 20])
        with self.assertRaisesRegex(ValueError, "occupied tiles"):
            RaidEnv(self.layout, ROSTER, DEFAULT_ARMY)

    def test_full_replay_and_svg(self):
        raid = play(
            "central_cc_longshot",
            0,
            policy="west",
            army={"dragon": 17, "minion": 6},
            frames=True,
        )
        self.assertEqual(verify_replay(json.loads(json.dumps(raid))), raid["result"])
        self.assertEqual(raid["result"]["total_buildings"], 97)
        self.assertTrue(raid["result"]["done"])
        self.assertGreater(raid["result"]["destroyed"], 0)
        svg = ET.fromstring(render_blueprint(self.layout))
        items = svg.findall(".//*[@data-source-index]")
        self.assertEqual(len(items), 500)
        self.assertEqual(
            len([el for el in items if el.get("data-category") == "wall"]), 350
        )
        ls = next(el for el in items if el.get("data-kind") == "guardian-shrine")
        self.assertIn("Longshot · (21, 21)", "".join(ls.itertext()))
