"""Behavior at TH19 for paired Heroes and Pets. See COMPANIONS.md for limits."""

import math

from .combat_catalog import HERO_COMBAT, PET_COMBAT

TOME_TICKS = 8  # Whole-second fit, see CALIBRATION.md
TOME_RADIUS = 10
WALL_BYPASS = frozenset({"royal_champion", "grand_warden", "unicorn", "lassi", "diggy", "spirit_fox"})
NEAR_OWNER = {"lassi": 2.5, "frosty": 4.5, "spirit_fox": 4.5, "mighty_yak": 7, "greedy_raven": 8}
SAME_TARGET = {"diggy", "phoenix", "electro_owl", "angry_jelly"}
CAPABILITIES = {
    "barbarian_king": "Base melee combat; equipment and activated ability omitted.",
    "archer_queen": "Base ranged combat; equipment and activated ability omitted.",
    "grand_warden": "Ground-mode base attack and wall crossing. Activate Eternal Tome once for 8 seconds on allies within 10 tiles at cast. Leaving costs protection after one second. Other equipment, group-follow AI and air mode omitted.",
    "royal_champion": "Prefers defenses, jumps walls; equipment and activated ability omitted.",
    "minion_prince": "Base aerial ranged attack; equipment and activated ability omitted.",
    "dragon_duke": "Royal Rampage doubles damage and gives 1.5x attack frequency in aerial isolation; own flying pet is exempt. Equipment and trap reduction omitted.",
    "unicorn": "Follows and heals its paired Hero, including air Heroes. Heals other living allies if its Hero is absent. Cannot heal Siege Machines.",
    "lassi": "Jumps walls and prioritizes targets within 2.5 tiles of its Hero.",
    "electro_owl": "Shares the Hero's building target and chains to one nearby building for 80% damage. Building spacing uses footprint edges.",
    "mighty_yak": "Prioritizes targets within 7 tiles of its Hero. Wall hit uses level table. Owner-loss rage omitted.",
    "diggy": "Shares the Hero's building target, crosses walls, stuns a newly engaged defense for 3.5 seconds. Burrow invulnerability and reassignment after losing its Hero omitted.",
    "frosty": "Prioritizes targets within 4.5 tiles of its Hero. Frostmite summons and frost slow omitted.",
    "poison_lizard": "Base direct attacks. Defender preference near its Hero, poison ramp and slowing effects omitted.",
    "phoenix": "Starts as an untargetable egg. On the paired Hero's first lethal hit, it hatches, grants temporary invulnerability to both, and fights. The Hero falls after 8.5 seconds measured on the decision clock.",
    "spirit_fox": "Cloaks itself and its attached Hero for 4 seconds, followed by 6 seconds visible. Prefers targets within 4.5 tiles of the Hero. Splash can still hit cloaked units.",
    "angry_jelly": "For 40 seconds, rides its Hero untargetably and makes the Hero prefer defenses. Shares the Hero's building target; retaliatory targeting after detachment omitted.",
    "sneezy": "Base ranged attack prefers defenses. Boogers, change of attack range, and enrage omitted.",
    "greedy_raven": "Prefers resources around the Hero; deals 5x resource damage. Falls back to resource targets independently if the Hero falls.",
}


def _number(text):
    return float(str(text).removesuffix("s"))


def _distance(a, b):
    return math.hypot(a.x - b.x, a.y - b.y)


def _box(b):
    return b.get("footprint", [b["x"], b["y"], 1, 1])


def _point_distance(u, b):
    left, top, w, h = _box(b)
    return math.hypot(max(left - 0.5 - u.x, u.x - (left + w - 0.5), 0), max(top - 0.5 - u.y, u.y - (top + h - 0.5), 0))


def _building_gap(a, b):
    ax, ay, aw, ah = _box(a)
    bx, by, bw, bh = _box(b)
    return math.hypot(max(bx - ax - aw, ax - bx - bw, 0), max(by - ay - ah, ay - by - bh, 0))


def _defense(b):
    return b.get("targets", "none") != "none" and b["kind"] != "clan_castle"


def _resource(b):
    return b["kind"] in {
        "town_hall",
        "clan_castle",
        "storage",
        "gold_storage",
        "elixir_storage",
        "dark_elixir_storage",
        "gold_mine",
        "elixir_collector",
        "dark_elixir_drill",
    }


class CompanionState:
    def __init__(self, env):
        self.env = env
        self.born = {}
        self.hero_targets = {}
        self.diggy_target = {}
        self.hatched = set()
        self.invulnerable_until = {}
        self.tome_end = None
        self.tome_members = {}

        self.phoenix_hero_expiry = {}
        self.detached = set()

    def _owner(self, pet):
        pair = self.env._owner.get(pet.id)
        return next((u for u in self.env._units if u.id == pair and u.hp > 0), None)

    def _pet(self, hero, kind):
        return next(
            (p for p in self.env._units if p.unit == kind and p.hp > 0 and self.env._owner.get(p.id) == hero.id), None
        )

    def _age(self, pet):
        return self.env.ticks - self.born.setdefault(pet.id, self.env.ticks)

    def _attached(self, pet):
        if pet is None or pet.id in self.detached:
            return False
        owner = self._owner(pet)
        if owner is None:
            self.detached.add(pet.id)
            return False
        return self._age(pet) < _number(PET_COMBAT["angry_jelly"]["wiki_level_stats"]["Brainwash Duration"])

    def warden(self):
        return next((u for u in self.env._units if u.unit == "grand_warden" and u.hp > 0), None)

    def activate_tome(self):
        e = self.env
        w = self.warden()
        if w is None or self.tome_end is not None:
            raise ValueError("Eternal Tome needs a living deployed Warden and an unused charge")
        self.tome_end = e.ticks + TOME_TICKS
        self.tome_members = {u.id: self.tome_end for u in e._units if u.hp > 0 and _distance(w, u) <= TOME_RADIUS}

    def tome_state(self):
        t = self.env.ticks
        return {
            "available": self.tome_end is None and self.warden() is not None,
            "used": self.tome_end is not None,
            "remaining": max(0, (self.tome_end or 0) - t),
            "protected_ids": sorted(i for i, end in self.tome_members.items() if end > t),
        }

    def check_aura(self):
        e = self.env
        if self.tome_end is None or e.ticks >= self.tome_end:
            return
        w = self.warden()
        inside = {u.id for u in e._units if w and u.hp > 0 and _distance(w, u) <= TOME_RADIUS}
        for uid in self.tome_members.keys() - inside:
            self.tome_members[uid] = min(self.tome_members[uid], e.ticks + 1)

    def begin_tick(self):
        """Run before actions; expiry is quantized to the next whole-second decision."""
        e = self.env
        for pet in e._units:
            if pet.id in e._owner:
                self._age(pet)
        for h in list(e._units):
            if h.id in self.phoenix_hero_expiry and e.ticks >= self.phoenix_hero_expiry[h.id]:
                h.hp = 0
                del self.phoenix_hero_expiry[h.id]

    def _fox(self, u):
        pet = u if u.unit == "spirit_fox" else self._pet(u, "spirit_fox") if u.unit in HERO_COMBAT else None
        if not pet:
            return False
        duration = _number(PET_COMBAT["spirit_fox"]["wiki_level_stats"]["Invisibility Duration"])
        return self._age(pet) % (duration + 6) < duration

    def hidden(self, u):
        return (
            (u.unit == "phoenix" and u.id not in self.hatched)
            or (u.unit == "angry_jelly" and self._attached(u))
            or self._fox(u)
        )

    def prevent_damage(self, u, amount):
        e = self.env
        if (u.unit == "phoenix" and u.id not in self.hatched) or (u.unit == "angry_jelly" and self._attached(u)):
            return True
        if e.ticks < self.invulnerable_until.get(u.id, -1):
            return True
        if u.unit not in HERO_COMBAT or amount < u.hp:
            return False
        egg = self._pet(u, "phoenix")
        if egg is None or egg.id in self.hatched:
            return False
        self.hatched.add(egg.id)
        end = e.ticks + _number(PET_COMBAT["phoenix"]["wiki_level_stats"]["Revive Duration"])
        self.phoenix_hero_expiry[u.id] = self.invulnerable_until[u.id] = self.invulnerable_until[egg.id] = end
        # The hero remains active temporarily. No permanent HP recovery is awarded.
        u.hp = 1
        return True

    def before_action(self, u, ignore, speed, effects):
        if u.unit not in PET_COMBAT:
            return False
        e = self.env
        self._age(u)
        hero = self._owner(u)
        if u.unit == "phoenix" and u.id not in self.hatched:
            if hero:
                u.x, u.y = hero.x, hero.y
            return True
        if u.unit == "angry_jelly" and hero and self._attached(u):
            u.x, u.y = hero.x, hero.y
        if u.unit != "unicorn":
            return False
        # Heal the assigned hero even if some unrelated unit has a greater HP deficit.
        ally = hero
        if ally is None:
            pool = [v for v in e._units if v.id != u.id and 0 < v.hp < e._spec[v.unit]["hp"] and not e._is_siege(v)]
            ally = min(pool, key=lambda v: (_distance(u, v), v.id), default=None)
        if ally is None:
            return True
        p = PET_COMBAT["unicorn"]
        if _distance(u, ally) > p["range_tiles"]:
            e._move_to(u, ally.x, ally.y, True, speed)
        elif ally.hp < e._spec[ally.unit]["hp"]:
            n = e._shots(u.id, p["attack_interval_s"], rate=effects.get("attack_rate_mult", 1))
            ally.hp = min(e._spec[ally.unit]["hp"], ally.hp + n * p["heal_per_attack"] * effects.get("damage_mult", 1))
        return True

    def building_target(self, u, default, alive):
        if not alive:
            return default
        e = self.env

        def nearest(pool):
            return min(pool, key=lambda b: (_point_distance(u, b), e._rank[b["id"]]))

        if u.unit in HERO_COMBAT:
            jelly = self._pet(u, "angry_jelly")
            if self._attached(jelly):
                defenses = [b for b in alive if _defense(b)]
                if defenses:
                    default = nearest(defenses)
            self.hero_targets[u.id] = default["id"]
            return default
        if u.unit not in PET_COMBAT:
            return default
        owner = self._owner(u)
        if not owner:
            return default
        selected = next((b for b in alive if b["id"] == self.hero_targets.get(owner.id)), None)
        if u.unit in SAME_TARGET:
            return selected or default
        if u.unit in NEAR_OWNER:
            near = [b for b in alive if _point_distance(owner, b) <= NEAR_OWNER[u.unit]]
            if u.unit == "greedy_raven":
                resources = [b for b in near if _resource(b)]
                if resources:
                    return nearest(resources)
            if near:
                return nearest(near)
            return selected or default
        return default

    def resource_multiplier(self, u):
        """Used in place of the engine's generic resource-role multiplier."""
        return 5 if u.unit == "greedy_raven" else 2

    def attack_stats(self, u, _target, hit, period):
        if u.unit != "dragon_duke":
            return hit, period
        e = self.env
        nearby = any(
            v.id != u.id
            and v.hp > 0
            and e._spec[v.unit]["domain"] == "air"
            and e._owner.get(v.id) != u.id
            and _distance(v, u) <= 6
            for v in e._units
        )
        if not nearby:
            hit *= 2
            period /= 1.5
        return hit, period

    def after_hit(self, u, b, dmg):
        e = self.env
        if u.unit == "diggy":
            if _defense(b) and self.diggy_target.get(u.id) != b["id"]:
                until = e.ticks + _number(PET_COMBAT["diggy"]["wiki_level_stats"]["Stun Duration"])
                e._disable_defense(b["id"], until)
            self.diggy_target[u.id] = b["id"]
        if u.unit == "electro_owl":
            pool = [
                other
                for other in e._buildings.values()
                if other["id"] != b["id"]
                and other["hp"] > 0
                and not e._spell_runtime.building_effects(other, e).get("untargetable")
                and _building_gap(b, other) < 2
            ]
            if pool:
                target = min(pool, key=lambda v: (_building_gap(b, v), e._rank[v["id"]]))
                e._ability_hit(target["id"], dmg * 0.8)
