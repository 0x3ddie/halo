from copy import deepcopy
import json
import unittest
from .published_meta import PACK, layouts, published
from .unified import FIXED, StrategicRaid


class PublishedMaps(unittest.TestCase):
    def test_geometry(self):
        original = json.loads(PACK.read_text())
        for src, layout in zip(original, layouts(), strict=True):
            self.assertEqual(src["thLevel"], 19)
            self.assertEqual(len(layout["buildings"]), 97)
            for raw, item in zip(src["buildings"], layout["placements"], strict=True):
                self.assertEqual(item["source_type"], raw["defId"])
                self.assertEqual(item["footprint"][:2], [raw["x"], raw["y"]])
            view = StrategicRaid(layout, deepcopy(FIXED), 17).observe()
            self.assertEqual(sorted(view["walls"]), sorted(layout["walls"]))
            hidden = {b["id"] for b in layout["buildings"] if b["kind"] == "hidden_tesla"}
            self.assertEqual({b["id"] for b in view["buildings"]}, {b["id"] for b in layout["buildings"]} - hidden)

    def test_integrity(self):
        source = json.loads(PACK.read_text())[0]
        source["buildings"][0]["x"] += 1
        with self.assertRaises(ValueError):
            published(source)
