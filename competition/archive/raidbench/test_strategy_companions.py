"""Check attachment rules and every strategic deployment category on a small raid."""

import unittest

from .combat_catalog import HERO_COMBAT, PET_COMBAT, SIEGE_COMBAT, SUMMON_COMBAT, TROOP_COMBAT
from .spell_combat import SPELLS
from .strategy_companions import CAPABILITIES, WALL_BYPASS
from .strategy_engine import StrategicRaid

WEST = {"side": "W", "slot": 2}
WAIT = {"type": "wait"}


def tiny():
    return {
        "id": "roster_audit",
        "width": 11,
        "height": 11,
        "walls": [],
        "buildings": [
            {"id": kind, "kind": kind, "x": x, "y": 5, "footprint": [x, 5, 1, 1]}
            for kind, x in (("gold_storage", 2), ("gold_mine", 4), ("town_hall", 8))
        ],
    }


def pair(heroname="archer_queen", petname="unicorn"):
    env = StrategicRaid(tiny(), {"heroes": {heroname: petname}})
    [hero] = env._spawn(heroname, 0, 5)
    [pet] = env._spawn(petname, 0, 5)
    env._owner[pet.id] = hero.id
    env._companions.begin_tick()
    return env, hero, pet


class CompanionTests(unittest.TestCase):
    def test_unicorn_favors_its_hero_even_if_a_closer_ally_is_hurt(self):
        e, h, p = pair()
        [ally] = e._spawn("barbarian", 0, 5)
        h.x = 2
        h.hp -= 500
        ally.hp = 1
        e._act(p)
        self.assertEqual(h.hp, e._spec[h.unit]["hp"] - 425)
        self.assertEqual(ally.hp, 1)
        # It follows a full-health Hero, rather than leaving them for another ally.
        h.hp = e._spec[h.unit]["hp"]
        h.x = 7
        e._act(p)
        self.assertGreater(p.x, 0)
        h.hp = 0
        p.x = 0
        e.ticks += 1
        e._act(p)
        self.assertEqual(ally.hp, 76)

    def test_phoenix_hatches_once_and_temporary_hero_expires(self):
        e, h, p = pair(petname="phoenix")
        self.assertTrue(e._companions.hidden(p))
        e._hurt(p, 1000)
        self.assertEqual(p.hp, e._spec[p.unit]["hp"])
        e._hurt(h, h.hp)
        self.assertFalse(e._companions.hidden(p))
        self.assertTrue(h.hp > 0)
        e.ticks = 8
        e._hurt(p, 1000)
        e._hurt(h, 1000)
        self.assertEqual(p.hp, e._spec[p.unit]["hp"])
        e.ticks = 9
        e._companions.begin_tick()
        e._deaths()
        self.assertNotIn(h, e._units)
        self.assertIn(p, e._units)
        e._hurt(p, 100)
        self.assertEqual(p.hp, e._spec[p.unit]["hp"] - 100)
        self.assertIn(h, e._fallen_heroes)

    def test_spirit_fox_cadence_and_splash(self):
        e, h, p = pair(petname="spirit_fox")
        for tick, expect in [(0, True), (3, True), (4, False), (9, False), (10, True)]:
            e.ticks = tick
            self.assertEqual(e._companions.hidden(h), expect)
            self.assertEqual(e._companions.hidden(p), expect)
        before = h.hp
        e._hurt(h, 55)
        self.assertEqual(h.hp, before - 55)

    def test_owl_chain_uses_footprint_gap_and_hero_target(self):
        e, h, p = pair(petname="electro_owl")
        gold = e._buildings["gold_storage"]
        mine = e._buildings["gold_mine"]
        hall = e._buildings["town_hall"]
        all_b = [gold, mine, hall]
        e._companions.building_target(h, mine, all_b)
        self.assertIs(e._companions.building_target(p, gold, all_b), mine)
        before = gold["hp"]
        e._companions.after_hit(p, mine, 100)
        self.assertEqual(gold["hp"], before - 80)
        before = gold["hp"]
        e._companions.after_hit(p, hall, 100)
        self.assertEqual(gold["hp"], before)

    def test_duke_isolation_exempts_only_his_own_pet(self):
        e, h, p = pair("dragon_duke", "electro_owl")
        st = e._companions
        self.assertEqual(st.attack_stats(h, None, 504, 1.2), (1008, 1.2 / 1.5))
        [a] = e._spawn("balloon", 6, 5)
        self.assertEqual(st.attack_stats(h, None, 504, 1.2), (504, 1.2))
        a.x = 7
        self.assertEqual(st.attack_stats(h, None, 504, 1.2), (1008, 1.2 / 1.5))
        self.assertEqual(set(CAPABILITIES), set(HERO_COMBAT) | set(PET_COMBAT))
        self.assertIn("royal_champion", WALL_BYPASS)

    def test_jelly_and_diggy_targeting_and_timers(self):
        e, h, j = pair(petname="angry_jelly")
        gold = e._buildings["gold_storage"]
        hall = dict(e._buildings["town_hall"], targets="both")
        e.ticks = 39
        self.assertTrue(e._companions.hidden(j))
        self.assertIs(e._companions.building_target(h, gold, [gold, hall]), hall)
        e.ticks = 40
        self.assertFalse(e._companions.hidden(j))
        self.assertIs(e._companions.building_target(h, gold, [gold, hall]), gold)
        [dig] = e._spawn("diggy", 0, 5)
        e._companions.after_hit(dig, hall, 100)
        until = e._freeze_until[hall["id"]]
        self.assertEqual(until, 43.5)
        e.ticks = 41
        e._companions.after_hit(dig, hall, 100)
        self.assertEqual(until, e._freeze_until[hall["id"]])


class DeployableRosterSmokeTests(unittest.TestCase):
    def test_every_camp_siege_cc_hero_and_pet_can_deploy(self):
        categories = {
            "army": TROOP_COMBAT,
            "cc_troops": TROOP_COMBAT,
            "siege": SIEGE_COMBAT,
            "heroes": HERO_COMBAT,
            "pets": PET_COMBAT,
        }
        for section, records in categories.items():
            for k in records:
                with self.subTest(section=section, item=k):
                    if section == "army":
                        draft = {"army": {k: 1}}
                        act = dict(type="deploy", unit=k, count=1, **WEST)
                    elif section == "cc_troops":
                        draft = {"cc_troops": {k: 1}}
                        act = dict(type="deploy_cc", **WEST)
                    elif section == "siege":
                        draft = {"siege": k, "cc_troops": {"archer": 1}}
                        act = dict(type="deploy_siege", **WEST)
                    else:
                        hero = k if section == "heroes" else "archer_queen"
                        draft = {"heroes": {hero: k if section == "pets" else None}}
                        act = dict(type="deploy_hero", hero=hero, **WEST)
                    e = StrategicRaid(tiny(), draft)
                    observation = e.step(act)
                    for _ in range(4):
                        if not e.done:
                            observation = e.step(WAIT)
                    self.assertGreater(observation["ticks"], 0)
                    self.assertTrue(all(u["hp"] > 0 for u in observation["units"]))

    def test_every_spell_can_be_cast_with_legal_preconditions(self):
        for k in SPELLS:
            with self.subTest(spell=k):
                e = StrategicRaid(tiny(), {"heroes": {"archer_queen": None}, "spells": {k: 1}, "army": {"archer": 1}})
                if k == "revive":
                    [h] = e._spawn("archer_queen", 3, 5)
                    h.hp = 0
                    e._deaths()
                obs = e.step({"type": "cast", "source": "spells", "spell": k, "x": 3, "y": 5})
                self.assertEqual(obs["ticks"], 1)
                self.assertEqual(e._stock["spells"][k], 0)

    def test_every_summoned_profile_acts_in_engine(self):
        e = StrategicRaid(tiny(), {"army": {"archer": 1}})
        for k in SUMMON_COMBAT:
            with self.subTest(summon=k):
                [u] = e._spawn(k, 2, 5)
                e._act(u)
                e._deaths()
                self.assertIsInstance(e.observe()["units"], list)
