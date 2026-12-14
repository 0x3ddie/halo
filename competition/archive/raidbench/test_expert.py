import unittest
from .expert import sources, initial, run, army, baseline, SEARCH
from .expert_select import features, neighbors, proposals
from .army_sft import play
from .published_meta import published, PACK
from .strategy_training import valid_suite_label
import json


class ExpertTests(unittest.TestCase):
    def test_split_guard(self):
        for name in ("test", "eval", "all", "../other"):
            with self.assertRaises(ValueError):
                sources(name)

    def test_labels(self):
        prompt = "Choose whether to keep the scheduled spell target"
        for invalid in [[1, -1, 2], [0, 1, 44], [2, 2, 2], [True, 0, 2], [0] * 15]:
            self.assertFalse(valid_suite_label(invalid, prompt))
        self.assertTrue(valid_suite_label([1, 0, 43], prompt))
        self.assertFalse(valid_suite_label([1, 0, 43], "Draft your army"))

    def test_retrieval_and_search(self):
        x = json.loads(PACK.read_text())[0]
        f = features(x)
        rows = initial(x)
        previous = [(g, [1, 50]) for g in rows]
        prior = neighbors({"a": (f, rows[0]), "b": (f, rows[1])}, "a", f)
        self.assertEqual(prior, [rows[1]])
        new = proposals("a", previous, prior, 1)
        self.assertEqual(len({tuple(g) for g in rows + new}), 128)
        self.assertEqual(new, proposals("a", previous, prior, 1))

    def test_baseline_exact(self):
        layout = published(json.loads(PACK.read_text())[0])
        g = baseline()[5]
        self.assertEqual(run(layout, g, SEARCH), play(layout, SEARCH, army(g), 1))
