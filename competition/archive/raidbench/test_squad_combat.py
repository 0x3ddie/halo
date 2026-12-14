import unittest
from types import SimpleNamespace

from .roster import SQUADS
from .squad_combat import SQUAD_COMBAT, SquadState, expand_squad, validate_mixed_camp
from .strategy_abilities import AbilityState


class SquadTests(unittest.TestCase):
    def setUp(self):
        self.state = SquadState()
        self.units = []

    def deploy(self, name, now=0):
        new = []
        for kind, n in expand_squad(name).items():
            for _ in range(n):
                u = SimpleNamespace(id=len(self.units) + 1, unit=kind, hp=100, x=0, y=0)
                new.append(u)
                self.units.append(u)
        self.state.register(name, new, now)
        return new

    def test_roster_sources_and_draft(self):
        self.assertEqual(len(SQUAD_COMBAT), 12)
        for name, v in SQUAD_COMBAT.items():
            self.assertEqual((v["housing"], v["troops"]), SQUADS[name])
            self.assertEqual(v["level"], 3)
            self.assertFalse(v["donatable"])
            self.assertIn("oldid=", v["source_url"])
        self.assertEqual(validate_mixed_camp({"archer": 7}, {"barch_squad": 23}), 352)
        self.assertEqual(validate_mixed_camp({}, {}), 0)
        copy = expand_squad("barch_squad")
        copy["archer"] += 49
        self.assertEqual(expand_squad("barch_squad")["archer"], 15)
        for army, squads in [
            ({"archer": 8}, {"barch_squad": 23}),
            ({}, {"archer": 1}),
            ({"barch_squad": 1}, {}),
            ({}, {"barch_squad": True}),
            ({"super_barbarian": 1, "super_archer": 1, "super_giant": 1}, {}),
            ({}, {"dragon_squad": 0}),
        ]:
            with self.assertRaises(ValueError):
                validate_mixed_camp(army, squads)

    def test_separate_groups_and_per_impact_splash(self):
        a, b = [self.deploy("barch_squad") for _ in range(2)]
        ordinary = SimpleNamespace(id=999, hp=10)
        all_units = [b[-1], *a, *b, ordinary]
        hit = self.state.splash_targets(all_units)
        self.assertIs(hit[0], b[-1])
        self.assertEqual(len(hit), 11)
        self.assertEqual(hit, self.state.splash_targets(all_units))
        self.assertNotEqual(
            self.state.observed(a[0])["squad_deployment"], self.state.observed(b[0])["squad_deployment"]
        )
        with self.assertRaises(ValueError):
            self.state.register("barch_squad", a, 0)

    def test_stealth_shields_and_traps(self):
        w = self.deploy("wall_breaker_squad", now=2)[0]
        self.assertTrue(self.state.hidden(w, 5))
        self.assertFalse(self.state.hidden(w, 6))
        self.assertFalse(self.state.protected(w, 3))
        healer = self.deploy("healer_squad", now=2)[0]
        self.assertTrue(self.state.protected(healer, 4))
        self.assertFalse(self.state.protected(healer, 5))
        self.assertFalse(self.state.hidden(healer, 3))
        hog = self.deploy("hog_rider_squad", 0)[0]
        self.assertEqual(self.state.trap_factor(hog), 0.6)
        self.assertEqual(self.state.trap_factor(w), 1)

    def test_focus_lock_and_dead_target(self):
        a, b = self.deploy("pekka_titan_squad")
        x = {"id": "X", "hp": 20}
        y = {"id": "Y", "hp": 20}
        self.assertIs(self.state.share_target(a, x, [x, y]), x)
        self.assertIs(self.state.share_target(b, y, [x, y]), x)
        x["hp"] = 0
        self.assertIs(self.state.share_target(b, y, [x, y]), y)

    def test_tantrum_treats_only_this_deployment_as_isolated(self):
        team = self.deploy("baby_dragon_squad")
        env = SimpleNamespace(_units=self.units, _squads=self.state, profile=lambda _: {"domain": "air"})
        a = AbilityState(env)
        self.assertEqual(a.attack_stats(team[0], "target", 195, 1, 2), (390, 2 / 3))
        self.deploy("baby_dragon_squad")
        self.assertEqual(a.attack_stats(team[0], "target", 195, 1, 2), (195, 1))
