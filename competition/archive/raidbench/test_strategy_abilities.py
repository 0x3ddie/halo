"""Focused combat tests in raw hitpoints, seconds and tile coordinates."""

import unittest
from collections import Counter
from types import SimpleNamespace

from .combat_catalog import SIEGE_COMBAT, SUMMON_COMBAT, TROOP_COMBAT
from .strategy_abilities import ABILITY_RULES, SOURCES, AbilityState, barrel_profiles


class Field:
    width = height = 20

    def __init__(self):
        self.rules = AbilityState(self)
        self.data = {**TROOP_COMBAT, **SIEGE_COMBAT, **SUMMON_COMBAT}
        self.data.update(barrel_profiles(self.data))
        self._buildings, self._wall_hp, self._units = {}, {}, []
        self.hits, self.disables, self.cargo = [], [], []
        self.now = 0

    def profile(self, k):
        return self.data[k]

    def _spawn(self, k, x, y, count=1):
        result = []
        for _ in range(count):
            u = SimpleNamespace(x=x, y=y, unit=k, id=1 + len(self._units), hp=self.profile(k)["hp"])
            self._units.append(u)
            self.rules.on_spawn(u, self.now)
            result.append(u)
        return result

    def _disable_defense(self, bid, until):
        self.disables.append((bid, until))

    def _release_one_cc(self, x, y):
        self.cargo.append((x, y))

    def _ability_hit(self, bid, damage):
        self.hits.append((bid, damage))

    def spawn(self, k, x=3, y=3):
        return self._spawn(k, x, y)[0]

    def building(self, k, x, y, hp=2000):
        b = {"id": k, "kind": "cannon", "dps": 100, "x": x, "y": y, "hp": hp, "max_hp": 2000}
        self._buildings[k] = b
        return b

    def tick(self, now, dt=1):
        self.now = now
        prior = {u.id: u.hp for u in self._units}
        self.rules.advance(now, dt)
        for u in self._units:
            if u.hp < prior.get(u.id, 0):
                self.rules.on_hp_change(u, prior[u.id], now)

    def counts(self):
        return Counter(x.unit for x in self._units if x.hp > 0)


class AbilityTests(unittest.TestCase):
    def test_summons_owned_and_capped(self):
        f = Field()
        f.spawn("super_witch")
        f.spawn("super_witch")
        f.spawn("witch")
        for t in range(24):
            f.tick(t)
        self.assertEqual(f.counts()["big_boy"], 2)
        self.assertEqual(f.counts()["skeleton"], 16)
        u = next(u for u in f._units if u.unit == "big_boy")
        u.hp = 0
        f.rules.on_hp_change(u, 4100, 23)
        for t in (24, 25, 26):
            f.tick(t)
            self.assertEqual(f.counts()["big_boy"], 1)
        f.tick(27)
        self.assertEqual(f.counts()["big_boy"], 2)

    def test_health_thresholds_and_remaining_stock(self):
        for kind, mite, first, step, cap in [
            ("yeti", "yetimite", 1200, 600, 15),
            ("super_yeti", "electromite", 800, 400, 14),
        ]:
            f = Field()
            u = f.spawn(kind)
            old = u.hp
            u.hp -= first - 1
            f.rules.on_hp_change(u, old, 1)
            self.assertEqual(f.counts()[mite], 0)
            old = u.hp
            u.hp -= 1
            f.rules.on_hp_change(u, old, 2)
            self.assertEqual(f.counts()[mite], 1)
            old = u.hp
            u.hp -= 2 * step
            f.rules.on_hp_change(u, old, 3)
            self.assertEqual(f.counts()[mite], 3)
            # Healing neither resets thresholds nor replenishes stock.
            for _ in range(30):
                old = u.hp
                u.hp += step
                f.rules.on_hp_change(u, old, 4)
                old = u.hp
                u.hp -= step
                f.rules.on_hp_change(u, old, 5)
            self.assertEqual(f.counts()[mite], cap)
            old = u.hp
            u.hp = 0
            f.rules.on_hp_change(u, old, 6)
            f.rules.on_hp_change(u, old, 6)
            self.assertEqual(f.counts()[mite], cap)
        f = Field()
        u = f.spawn("yeti")
        u.hp = 0
        f.rules.on_hp_change(u, 5300, 1)
        self.assertEqual(f.counts()["yetimite"], 15)

    def test_ramp_resets_and_mite_chain_is_single_use(self):
        f = Field()
        u = f.spawn("inferno_dragon")
        p = f.profile(u.unit)
        hits = [
            f.rules.attack_stats(u, "a", p["damage_per_attack"], p["attack_interval_s"], t)[0] for t in (0, 1.7, 3.2)
        ]
        for i, dps in enumerate((92, 186, 1860)):
            h = hits[i]
            self.assertAlmostEqual(h, dps * 0.128)
        self.assertEqual(f.rules.attack_stats(u, "b", hits[0], 0.128, 9)[0], hits[0])
        f.rules.reset_lock(u)
        self.assertEqual(f.rules.attack_stats(u, "b", hits[0], 0.128, 20)[0], hits[0])
        targets = [f.building(str(i), i * 2, 2) for i in range(5)]
        u = f.spawn("electromite")
        h, _ = f.rules.attack_stats(u, "0", 94, 1, 0)
        self.assertEqual(h, 376)
        f.rules.after_attack(u, targets[0], h, 0)
        self.assertEqual([k for k, _ in f.hits], ["1", "2"])
        self.assertAlmostEqual(f.hits[-1][1], 376 * 0.8 * 0.8)
        self.assertEqual(u.hp, 0)

    def test_yetimite_distinguishes_unarmed_town_hall(self):
        f = Field()
        u = f.spawn("yetimite")
        b = f.building("hall", 0, 0)
        b.update(kind="town_hall", dps=0, targets="none")
        self.assertEqual(f.rules.attack_stats(u, "hall", 94, 1, 0)[0], 47)
        b.update(dps=100, targets="both")
        self.assertEqual(f.rules.attack_stats(u, "hall", 94, 1, 0)[0], 188)

    def test_death_blast_and_offensive_freeze(self):
        f = Field()
        f.building("near", 4, 3)
        f.building("far", 15, 15)
        golem = f.spawn("golem")
        golem.hp = 0
        f.rules.on_hp_change(golem, 800, 1)
        self.assertEqual(f.hits, [("near", 1100)])
        self.assertEqual(f.counts()["golemite"], 4)
        ice = f.spawn("ice_golem")
        ice.hp = 0
        f.rules.on_hp_change(ice, 100, 2)
        self.assertEqual(f.disables, [("near", 11)])

    def test_stationary_producers_stop_early_and_count_spawns(self):
        for name, out, qty, lifetime in [("furnace", "firemite", 22, 60), ("siege_barracks", "wizard", 12, 30)]:
            f = Field()
            u = f.spawn(name)
            for t in range(lifetime + 1):
                f.tick(t)
            self.assertEqual(u.hp, 0)
            self.assertEqual(f.counts()[out], qty)
            if name == "siege_barracks":
                self.assertEqual(f.counts()["pekka"], 2)
            f = Field()
            u = f.spawn(name)
            f.tick(0)
            u.hp = 0
            for t in range(1, lifetime):
                f.tick(t)
            self.assertEqual(f.counts()[out], 0)

    def test_siege_barrels_and_fixed_level_stats(self):
        f = Field()
        u = f.spawn("sky_wagon")
        b = f.building("core", 5, 8)
        for i in range(5):
            f.rules.after_attack(u, b, 32, i * 8)
        self.assertEqual(f.counts()["barrel_minion"], 20)
        self.assertEqual(f.counts()["barrel_baby_dragon"], 5)
        self.assertEqual(f.cargo, [(5, 8)] * 5)
        self.assertEqual(f.profile("barrel_balloon")["damage_per_attack"], 912)
        self.assertEqual(u.hp, 0)
        f = Field()
        launcher = f.spawn("troop_launcher")
        f.spawn("archer", 7, 7)
        f.tick(6)
        self.assertFalse(f.cargo)
        f.spawn("giant", 9, 9)
        f.tick(7)
        self.assertEqual(f.cargo, [(9, 9)])
        self.assertEqual(f.counts()["barrel_giant"], 1)
        self.assertEqual(f.profile("barrel_wall_breaker")["wiki_level_stats"]["Damage vs. Walls"], 4400)
        self.assertGreater(launcher.hp, 0)

    def test_rubble_claims_and_delayed_knight(self):
        f = Field()
        f.building("rubble", 3, 3, hp=0)
        a = f.spawn("ruin_witch")
        b = f.spawn("ruin_witch")
        self.assertEqual(f.rules.ruin_goal(a), (3, 3))
        for t in range(5):
            f.tick(t)
        self.assertEqual(f.rules.ruin_goal(b), None)
        a.hp = 0
        f.tick(5)
        self.assertEqual(f.counts()["ruin_knight"], 0)
        f.tick(6)
        self.assertEqual(f.counts()["ruin_knight"], 1)

    def test_buffs(self):
        f = Field()
        u = f.spawn("baby_dragon")
        self.assertEqual(f.rules.attack_stats(u, "x", 195, 1, 0), (390, 2 / 3))
        f.spawn("balloon", 6, 3)
        self.assertEqual(f.rules.attack_stats(u, "x", 195, 1, 0), (195, 1))
        bar = f.spawn("super_barbarian")
        self.assertAlmostEqual(f.rules.attack_stats(bar, "x", 232, 0.8, 0)[0], 394.4)
        f.rules.from_siege(bar)
        self.assertEqual(f.rules.attack_stats(bar, "x", 232, 0.8, 1)[0], 232)
        hidden = f.spawn("sneaky_goblin")
        self.assertTrue(f.rules.is_hidden(hidden, 4))
        self.assertFalse(f.rules.is_hidden(hidden, 5))
        self.assertLessEqual(set(ABILITY_RULES), set(SOURCES))
