import unittest
from .expert import army, baseline, sources, published, run
from .robust_cpu import OTHERS, SCREEN, RANK, HOLD, quality, replace_main
from .robust_probes import ProbeRaid, ProbeAbilities
from .site.scripts.suite_policy import groups
from .test_strategy_abilities import Field


class RobustTests(unittest.TestCase):
    def test_splits(self):
        self.assertEqual(len(set(SCREEN + RANK + HOLD)), 13)
        self.assertEqual(len(sources("train")), 80)
        self.assertEqual(len(sources("dev")), 12)
        self.assertGreater(quality([[3, 100], [1, 48]]), quality([[2, 99], [2, 99]]))

    def test_group_order(self):
        for parent in baseline():
            ref = None
            for unit in (9, *OTHERS):
                g = replace_main(parent, unit)
                load = army(g)
                gr = groups(load)
                signature = [gr[i]["unit"] == "minion" if i < 2 else gr[i] for i in g[20:27]]
                if ref is None:
                    ref = signature
                self.assertEqual(ref, signature)
                self.assertNotIn("electro_dragon", load["cc_troops"])
                self.assertEqual(g[15:20], parent[15:20])

    def test_probe_reproduces_base(self):
        layout = published(sources("train")[0])
        g = baseline()[5]
        self.assertEqual(run(layout, g, SCREEN[0]), run(layout, g, SCREEN[0], raid_type=ProbeRaid))

    def test_timer_only_restarts_on_new_lock(self):
        f = Field()
        f._ready = {}
        f.delay = 1
        f.delayed_units = ("electro_dragon",)
        f.rules = ProbeAbilities(f)
        u = f.spawn("electro_dragon")
        for t, lock, expected in [(0, "a", 1), (1, "a", 1), (2, "b", 3)]:
            f.rules.attack_stats(u, lock, 100, 3.5, t)
            self.assertEqual(f._ready[u.id], expected)
        f._ready[u.id] = 10
        f.rules.attack_stats(u, "c", 100, 3.5, 4)
        self.assertEqual(f._ready[u.id], 10)

    def test_edge_gap(self):
        f = Field()
        f.mode = "gap"
        f.rules = ProbeAbilities(f)
        u = f.spawn("electro_dragon")
        a = f.building("a", 3, 3)
        b = f.building("b", 7, 3)
        c = f.building("c", 12, 3)
        for building in (a, b, c):
            building["footprint"] = (building["x"] - 1, 2, 3, 3)
        f.rules.after_attack(u, a, 100, 0)
        self.assertEqual(f.hits, [("b", 80)])
