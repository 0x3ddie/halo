import json
import unittest
from .published_meta import published
from .reproduce import DATA, prepare
from .transfer_data import variants
from .transfer_replay import jobs, replay
from .transfer_report import paired


def load(name):
    return json.loads((DATA / name).read_text())


class Transfer(unittest.TestCase):
    def test_interval(self):
        self.assertEqual(paired([0.5] * 16), [0.5] * 3)

    def test_reflections(self):
        def walls(points):
            return dict(buildings=[dict(defId="wall", x=x, y=y) for x, y in points])

        points = [(3, 4), (3, 5), (4, 4), (5, 4)]
        self.assertIn(next(variants(walls(points))), list(variants(walls([(y + 8, 30 - x) for x, y in points]))))

    @unittest.skipUnless((DATA / "eval-maps.json").exists(), "requires local benchmark pack")
    def test_split(self):
        prepare(load("checksums.json"), None)
        records = load("split.json")
        groups = {r["slug"]: r["component"] for r in records}
        used = {r["component"] for r in records[:12]}
        authors = set()
        for split, n in [("train", 80), ("dev", 12), ("eval", 16)]:
            rows = load(split + "-maps.json")
            self.assertEqual(len(rows), n)
            for x in rows:
                self.assertNotIn(groups[x["slug"]], used)
                used.add(groups[x["slug"]])
                handle = x["source"]["authorHandle"]
                self.assertTrue(handle)
                self.assertNotIn(handle, authors)
                authors.add(handle)
                self.assertEqual(len(published(x)["walls"]), 350)
        self.assertEqual(set(load("train-scores.json")), {x["slug"] for x in load("train-maps.json")})

    @unittest.skipUnless((DATA / "eval-maps.json").exists(), "requires local benchmark pack")
    def test_replay(self):
        inputs = jobs(load("eval-maps.json"), load("primary/sft.json"))
        self.assertEqual(len(inputs), 48)
        r = replay(inputs[0])
        self.assertEqual(r["frames"][-1][1:3], r["raid"])
        self.assertEqual(len(r["frames"][0]), 6)


class Batching(unittest.TestCase):
    def test_long_spell_contexts_stay_under_budget(self):
        from .judge import token_batches

        items = [(i, None, range(n)) for i, n in enumerate([5491] * 24 + [5643] * 24 + [4000] * 48)]
        batches = token_batches(items, 5, 24)
        self.assertEqual([r for batch in batches for r in batch], items)
        for batch in batches:
            self.assertLessEqual(len(batch), 24)
            self.assertLessEqual(len(batch) * (max(len(v[2]) for v in batch) + 5), 106000)
        self.assertEqual(len(batches[0]), 19)
