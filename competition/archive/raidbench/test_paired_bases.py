import unittest

from .paired_bases import SWAPS, classify, competitive, variants


class Pairs(unittest.TestCase):
    def test_scope(self):
        for board in (0, 13, True, "test"):
            with self.assertRaises(ValueError):
                list(variants(board))

    def test_edits(self):
        for board in range(1, 13):
            maps = list(variants(board))
            self.assertEqual(maps, list(variants(board)))
            self.assertEqual(len(maps), 5)
            original = maps[0][1]
            for kind, layout, edit in maps[1:]:
                self.assertEqual(layout["placements"], original["placements"])
                if kind == "wall":
                    self.assertEqual(layout["buildings"], original["buildings"])
                    self.assertEqual(layout["walls"], [p for p in original["walls"] if p != edit])
                    self.assertEqual(len(layout["walls"]), len(original["walls"]) - 1)
                    continue
                self.assertEqual(layout["walls"], original["walls"])
                changed = [(a, b) for a, b in zip(original["buildings"], layout["buildings"]) if a != b]
                self.assertEqual([a["id"] for a, b in changed], edit)
                self.assertEqual([b["kind"] for a, b in changed], [kind, SWAPS[kind]])
                for (a, b), (other, _) in zip(changed, reversed(changed)):
                    self.assertEqual(a["footprint"][2:], b["footprint"][2:])
                    self.assertEqual(b, dict(a, **{k: other[k] for k in ("x", "y", "footprint")}))

    def test_margin_and_seed_conflict(self):
        a = {"N": [2, 90], "E": [2, 85], "S": [1, 95]}
        b = dict(a, E=[3, 100])
        tie = dict(a, E=[2, 86])
        self.assertEqual(competitive(a), {"N"})
        self.assertEqual(classify([a, a], [b, b]), "switch")
        self.assertEqual(classify([a, a], [tie, tie]), "stay")
        self.assertEqual(classify([a, a], [b, a]), "mixed")
