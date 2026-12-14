"""Exercise both ends of the constrained decoder without a network or model."""

import unittest
from suite_policy import Episode, TASKS, LENGTH, legal, decode, advance, draw, prompt
from suite_score import replay


class PolicyTests(unittest.TestCase):
    def test_boundaries(self):
        for t in TASKS:
            for choose in (min, max):
                with self.subTest(task=t, bound=choose):
                    e = Episode(t, 1)
                    traces = []
                    while e.result is None:
                        self.assertLess(len(traces), 11)
                        view = e.observe()
                        self.assertEqual(
                            [x["role"] for x in prompt(view)], ["system", "user"]
                        )
                        p = []
                        for _ in range(LENGTH[e.phase]):
                            p.append(choose(legal(e.phase, p)))
                        traces.append(p)
                        advance(e, decode(view, p))
                    self.assertTrue(e.result["valid"], e.result)
                    r = replay(
                        dict(task=t, board=1, seed=17, choices=traces, result=e.result)
                    )
                    self.assertEqual(r["actions"], e.actions)

    def test_dev_boundary(self):
        for b in [0, 13]:
            with self.assertRaises(ValueError):
                Episode("army", b)

    def test_seed(self):
        def pick(s):
            return draw(s, "army", 1, 0, 0, list(range(30)), [1] * 30)

        self.assertEqual(pick(17), pick(17))
        self.assertGreater(len({pick(s) for s in range(10)}), 1)


if __name__ == "__main__":
    unittest.main()
