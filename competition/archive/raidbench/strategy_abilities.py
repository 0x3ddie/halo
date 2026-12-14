"""Source-backed offensive abilities for the TH19 strategic ruleset.

The environment owns normal hits, spell targeting, wall hits and the final CC
release. Call these hooks only for the offensive side. See ABILITY_RULES for
explicit timing and geometry approximations; none modifies the legacy engine.
"""

import json
import math
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path

from .combat_catalog import combat_at_level

SOURCES = json.loads((Path(__file__).with_name("data") / "ability_sources.json").read_text())
ABILITY_RULES = {
    "witch": "Up to 5 skeletons per summon, every 7 s, at most 16 live skeletons per Witch. Initial summon on first update.",
    "super_witch": "One live Big Boy per caster. This benchmark uses a 4 s initial and replacement wind-up; exact animation timing is unverified.",
    "yeti": "One Yetimite after 1,200 damage and each 600 thereafter, up to 15; death releases remaining stock.",
    "super_yeti": "One Electromite after 800 damage and each 400 thereafter, up to 14. Healing cannot refill stock. No separate death payout assumed.",
    "furnace": "Stationary; 22 Firemites, 60 s nominal lifetime. Uniform 2.5 s spawn spacing is a timing approximation.",
    "firemite": "One suicide impact. Persistent ramping fire tiles are not simulated.",
    "yetimite": "Single suicide hit; 4x to defenses, half vs resources including the unarmed TH19, 2x vs an active weaponized Town Hall. Can bypass walls.",
    "electromite": "Single suicide attack; 4x vs buildings; chains through at most three targets, retaining 80% per hop.",
    "electro_dragon": "Up to five troops or structures, 80% retained per jump. Six death bolts with estimated scatter. The estimated first charge takes 2.875 seconds. Repeat interval 3.5 seconds. Hops are 0.128 seconds apart.",
    "super_wizard": "Side arcs hit up to nine other eligible buildings within 3 tiles of the primary for 40% each. No further bounces.",
    "electro_titan": "65 aura damage per 0.4 s to buildings and defending troops within 3.5 tiles. Auras do not target walls here.",
    "inferno_dragon": "Uninterrupted beam advances from 92 to 186 DPS at 1.7 s and 1,860 DPS at 3.2 s; retargeting resets it.",
    "super_miner": "Uninterrupted drilling advances from 285 to 545 DPS at 1.5 s and 785 DPS at 3 s; death bomb deals 2,600 in 2 tiles. Bomb delay omitted.",
    "baby_dragon": "No friendly air unit within 4.5 tiles doubles hit damage and multiplies attack rate by 1.5.",
    "super_barbarian": "Initial 8 s give +70% damage and +16 movement-speed points. Siege cargo does not receive this opening rage.",
    "sneaky_goblin": "Invisible to normal defense targeting for the first 5 s. Does not block incidental splash.",
    "rocket_balloon": "First 4 s give +52 movement-speed points; death deals 790 in 1.2 tiles.",
    "golem": "On death, 1,100 damage in 1.5 tiles and four Golemites.",
    "golemite": "On death, 220 damage in 1.2 tiles.",
    "ice_golem": "On offensive death, freeze defenses within 7.5 tiles for 9 s; chill on basic attacks is omitted.",
    "lava_hound": "On offensive death, releases 24 Lava Pups. The separate explosion radius is unverified here; no invented area damage.",
    "ice_hound": "On offensive death, releases 18 Ice Pups. Freeze duration is known (5.75 s); radius and attack chill are not modeled.",
    "balloon": "450 damage on death in 1.2 tiles.",
    "dragon_rider": "1,300 damage on death in 2 tiles.",
    "super_hog_rider": "Splits into a Super Hog and a Super Rider when defeated.",
    "druid": "Becomes a Bear at 30 s or when defeated earlier.",
    "ruin_witch": "Walk to reachable rubble; spend 4 s scavenging and 2 s raising a Ruin Knight. Each ruin consumed once, up to 10 per Witch.",
    "siege_barracks": "Spawns two P.E.K.K.As then twelve Wizards at home lab levels over its 30 s life. Individual dispatch times are uniformly spaced approximations.",
    "sky_wagon": "Five barrels on primary hits; each delivers four Minions, a Balloon, a Baby Dragon and up to one CC passenger. The built-in troops use levels 13/12/11.",
    "troop_launcher": "Up to seven barrels at 6 s intervals at allied groups worth ≥2 housing. Each delivers 1 Giant, 2 Barbarians, 4 Archers, 2 Wall Breakers and up to one CC passenger. Friendly clusters use 1 tile; flight time omitted. The built-in troops use level 12.",
    "battle_drill": "First hit after acquiring a new defense stuns that target for 2 s. Eruption splash is omitted.",
    "flame_flinger": "HP decays by 17/s. Ramping ground fire is not modeled.",
    "log_launcher": "HP decays by 156/s. Log piercing and point-blank damage are not modeled here.",
    "battle_blimp": "Arrival/delivery is handled by the engine. The 1,200 death damage has no verified radius here and is not applied.",
}

# Documented offensive max-level damage and blast radius (tiles).
DEATH_BLAST = {
    "golem": (1100, 1.5),
    "golemite": (220, 1.2),
    "balloon": (450, 1.2),
    "rocket_balloon": (790, 1.2),
    "dragon_rider": (1300, 2),
    "super_miner": (2600, 2),
}
DEATH_SPAWNS = {
    "golem": [("golemite", 4)],
    "lava_hound": [("lava_pup", 24)],
    "ice_hound": [("ice_pup", 18)],
    "super_hog_rider": [("super_hog", 1), ("super_rider", 1)],
    "druid": [("bear", 1)],
}
RAMPS = {"inferno_dragon": [(0, 92), (1.7, 186), (3.2, 1860)], "super_miner": [(0, 285), (1.5, 545), (3, 785)]}
DECAY = {
    "furnace": 1800 / 60,
    "siege_barracks": 5100 / 30,
    "troop_launcher": 2600 / 104,
    "log_launcher": 156,
    "flame_flinger": 17,
}
MITE = {"yeti": ("yetimite", 1200, 600, 15), "super_yeti": ("electromite", 800, 400, 14)}
RESOURCE = {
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
EPS = 1e-8


def _distance2(x, y, building):
    """Squared distance to the nearest occupied tile center."""
    left, t, w, h = building.get("footprint", (building["x"], building["y"], 1, 1))
    return (x - min(max(x, left), left + w - 1)) ** 2 + (y - min(max(y, t), t + h - 1)) ** 2


@dataclass
class _Actor:
    birth: float
    next_time: float
    sent: int = 0
    damage: float = 0.0
    children: set = field(default_factory=set)
    dead: bool = False
    from_machine: bool = False
    lock: object = None
    since: float = 0.0
    harvester: object = None
    harvest_start: float = 0.0


_BARREL_LEVELS = {
    "minion": 13,
    "balloon": 12,
    "baby_dragon": 11,
    "giant": 12,
    "barbarian": 12,
    "archer": 12,
    "wall_breaker": 12,
}


def barrel_profiles(base_profiles):
    """Only the machine can spawn these fixed-level actors. Never offer them in drafts."""
    return {
        "barrel_" + name: {**base_profiles[name], **combat_at_level(name, level), "base_unit": name}
        for name, level in _BARREL_LEVELS.items()
    }


class AbilityState:
    def __init__(self, env):
        self.env = env
        self.actors = {}
        self.rubble = set()
        self.pending_knights = []

    def on_spawn(self, unit, now):
        delay = {"super_witch": 4, "furnace": 2.5, "electro_titan": 0.4, "troop_launcher": 6}.get(unit.unit, 0)
        self.actors[unit.id] = _Actor(now, now + delay)

    def from_siege(self, unit):
        self.actors[unit.id].from_machine = True

    def _state(self, unit, now):
        if unit.id not in self.actors:
            self.on_spawn(unit, now)
        return self.actors[unit.id]

    def is_hidden(self, unit, now):
        a = self._state(unit, now)
        return unit.unit == "sneaky_goblin" and now - a.birth < 5

    def speed_bonus(self, unit, now):
        a = self._state(unit, now)
        if unit.unit == "super_barbarian" and not a.from_machine and now - a.birth < 8:
            return 16
        if unit.unit == "rocket_balloon" and now - a.birth < 4:
            return 52
        return 0

    def reset_lock(self, unit):
        if unit.id in self.actors:
            self.actors[unit.id].lock = None

    def _buildings(self):
        return (b for b in self.env._buildings.values() if b["hp"] > 0)

    def _near(self, x, y, reach):
        return (b for b in self._buildings() if _distance2(x, y, b) <= reach**2 + EPS)

    def _spawn(self, name, unit, count):
        if count <= 0:
            return []
        return self.env._spawn(name, unit.x, unit.y, count)

    def ruin_goal(self, unit):
        ruins = [b for b in self.env._buildings.values() if b["hp"] <= 0 and b["id"] not in self.rubble]
        if not ruins:
            return None
        targets = set()
        for b in ruins:
            x, y, w, h = b.get("footprint", (b["x"], b["y"], 1, 1))
            targets.update((i, j) for i in range(x, x + w) for j in range(y, y + h))
        seen = {(unit.x, unit.y)}
        queue = deque(seen)
        while queue:
            x, y = queue.popleft()
            if (x, y) in targets:
                return x, y
            for dx, dy in ((0, -1), (1, 0), (0, 1), (-1, 0)):
                pt = x + dx, y + dy
                if (
                    0 <= pt[0] < self.env.width
                    and 0 <= pt[1] < self.env.height
                    and pt not in self.env._wall_hp
                    and pt not in seen
                ):
                    seen.add(pt)
                    queue.append(pt)
        return None

    def _barrel(self, x, y, troops):
        for name, count in troops:
            self.env._spawn("barrel_" + name, x, y, count)
        self.env._release_one_cc(x, y)

    def advance(self, now, dt):
        """Process producer timers at simulation time now (seconds) and HP decay for dt."""
        troops = list(self.env._units)
        live_ids = {u.id for u in troops if u.hp > 0}
        for u in troops:
            if u.hp <= 0:
                continue
            kind = u.unit
            a = self._state(u, now)
            if a.dead:
                continue
            if kind in DECAY:
                u.hp = max(0, u.hp - DECAY[kind] * dt)
                if u.hp < EPS:
                    u.hp = 0
                    continue
            if kind == "druid" and now - a.birth >= 30:
                u.hp = 0
            if kind in ("witch", "super_witch"):
                a.children.intersection_update(live_ids)
                if now + EPS >= a.next_time:
                    count = min(5, 16 - len(a.children)) if kind == "witch" else int(not a.children)
                    if count:
                        children = self._spawn("skeleton" if kind == "witch" else "big_boy", u, count)
                        a.children.update(v.id for v in children)
                        a.next_time = now + (7 if kind == "witch" else 4)
            elif kind in ("furnace", "siege_barracks"):
                cap, interval = (22, 2.5) if kind == "furnace" else (14, 30 / 14)
                while a.sent < cap and now + EPS >= a.next_time:
                    name = "firemite" if kind == "furnace" else ("pekka" if a.sent < 2 else "wizard")
                    self._spawn(name, u, 1)
                    a.sent += 1
                    a.next_time += interval
            elif kind == "troop_launcher" and now + EPS >= a.next_time:
                allies = [v for v in troops if v.id != u.id and v.hp > 0]

                def mass(v, allies=allies):
                    return sum(
                        self.env.profile(a.unit).get("housing", 0) or 0
                        for a in allies
                        if (a.x - v.x) ** 2 + (a.y - v.y) ** 2 <= 1
                    )

                if allies:
                    dest = max(allies, key=lambda v: (mass(v), -v.id))
                    if mass(dest) >= 2:
                        self._barrel(
                            dest.x, dest.y, [("giant", 1), ("barbarian", 2), ("archer", 4), ("wall_breaker", 2)]
                        )
                        a.sent += 1
                        a.next_time = now + 6
                        if a.sent == 7:
                            u.hp = 0
            elif kind == "electro_titan":
                while now + EPS >= a.next_time:
                    for b in self._near(u.x, u.y, 3.5):
                        self.env._ability_hit(b["id"], 65)
                    for enemy in getattr(self.env, "_defenders", ()):
                        if enemy.hp > 0 and (enemy.x - u.x) ** 2 + (enemy.y - u.y) ** 2 <= 3.5**2:
                            self.env._hurt(enemy, 65)
                    a.next_time += 0.4
            elif kind == "ruin_witch":
                b = next(
                    (
                        b
                        for b in self.env._buildings.values()
                        if b["hp"] <= 0 and b["id"] not in self.rubble and _distance2(u.x, u.y, b) == 0
                    ),
                    None,
                )
                if b is None:
                    a.harvester = None
                elif a.harvester != b["id"]:
                    a.harvester = b["id"]
                    a.harvest_start = now
                elif now - a.harvest_start + EPS >= 4:
                    self.rubble.add(b["id"])
                    a.harvester = None
                    a.sent += 1
                    self.pending_knights.append((now + 2, u.id, u.x, u.y, a.sent))
        remaining = []
        for when, uid, x, y, n in self.pending_knights:
            if now + EPS < when:
                remaining.append((when, uid, x, y, n))
                continue
            self.env._spawn("ruin_knight", x, y, 1)
            if n >= 10:
                for u in troops:
                    if u.id == uid:
                        u.hp = 0
                        break
        self.pending_knights = remaining

    def on_hp_change(self, unit, old_hp, now):
        a = self._state(unit, now)
        if a.dead:
            return
        kind = unit.unit
        if kind in MITE:
            name, first, increment, cap = MITE[kind]
            a.damage += max(0, old_hp - max(0, unit.hp))
            owed = 0 if a.damage < first else 1 + math.floor((a.damage - first) / increment + EPS)
            if kind == "yeti" and unit.hp <= 0:
                owed = cap
            count = max(0, min(cap, owed) - a.sent)
            self._spawn(name, unit, count)
            a.sent += count
        if unit.hp > 0:
            return
        a.dead = True
        for name, count in DEATH_SPAWNS.get(kind, []):
            self._spawn(name, unit, count)
        if kind == "barrel_balloon":
            for b in self._near(unit.x, unit.y, 1.2):
                self.env._ability_hit(b["id"], 398)
        elif kind in DEATH_BLAST:
            damage, radius = DEATH_BLAST[kind]
            for b in self._near(unit.x, unit.y, radius):
                self.env._ability_hit(b["id"], damage)
        elif kind == "ice_golem":
            for b in self._near(unit.x, unit.y, 7.5):
                self.env._disable_defense(b["id"], now + 9)
        elif kind == "big_boy":
            for owner in self.actors.values():
                if unit.id in owner.children:
                    owner.children.discard(unit.id)
                    owner.next_time = now + 4
                    break

    def attack_stats(self, unit, target_id, base_hit, interval, now):
        a = self._state(unit, now)
        if a.lock != target_id:
            a.lock = target_id
            a.since = now
        kind = unit.unit
        if kind in RAMPS:
            stages = RAMPS[kind]
            elapsed = now - a.since
            dps = next(d for at, d in reversed(stages) if elapsed + EPS >= at)
            base_hit *= dps / stages[0][1]
        elif kind in ("baby_dragon", "barrel_baby_dragon"):
            if not any(
                v.id != unit.id
                and v.hp > 0
                and self.env.profile(v.unit).get("domain") == "air"
                and not (getattr(self.env, "_squads", None) and self.env._squads.same_tantrum_group(unit, v))
                and (v.x - unit.x) ** 2 + (v.y - unit.y) ** 2 <= 4.5**2
                for v in self.env._units
            ):
                base_hit *= 2
                interval /= 1.5
        elif kind == "super_barbarian" and now - a.birth < 8 and not a.from_machine:
            base_hit *= 1.7
        elif kind in ("yetimite", "electromite") and target_id in self.env._buildings:
            b = self.env._buildings[target_id]
            if kind == "electromite":
                base_hit *= 4
            else:
                if b["kind"] in RESOURCE:
                    base_hit *= 0.5
                if (
                    b.get("dps", 0) > 0
                    or b.get("targets", "none") != "none"
                    or b["kind"] in ("spiky_tower", "air_sweeper", "spell_tower")
                ):
                    base_hit *= 4
        return base_hit, interval

    def after_attack(self, unit, target_building, hit, now):
        """Apply only secondary effects. The engine already dealt the primary hit."""
        if not target_building:
            return
        a = self._state(unit, now)
        kind = unit.unit
        b = target_building
        if kind in ("electro_dragon", "electromite", "super_wizard"):
            origin = b
            excluded = {b["id"]}
            remaining = hit
            if kind == "super_wizard":
                candidates = sorted(
                    (v for v in self._near(b["x"], b["y"], 3) if v["id"] not in excluded),
                    key=lambda v: (_distance2(b["x"], b["y"], v), v["id"]),
                )
                for v in candidates[:9]:
                    self.env._ability_hit(v["id"], hit * 0.4)
            else:
                for _ in range(2 if kind == "electromite" else 4):
                    opts = [v for v in self._near(origin["x"], origin["y"], 3) if v["id"] not in excluded]
                    if not opts:
                        break
                    b2 = min(
                        opts,
                        key=lambda v: (_distance2(origin["x"], origin["y"], v), -v.get("max_hp", v["hp"]), v["id"]),
                    )
                    excluded.add(b2["id"])
                    remaining *= 0.8
                    self.env._ability_hit(b2["id"], remaining)
                    origin = b2
        if kind in ("electromite", "yetimite", "firemite"):
            unit.hp = 0
        elif kind == "sky_wagon" and a.sent < 5:
            self._barrel(b["x"], b["y"], [("minion", 4), ("balloon", 1), ("baby_dragon", 1)])
            a.sent += 1
            if a.sent == 5:
                unit.hp = 0
        elif kind == "battle_drill" and a.harvester != b["id"]:
            a.harvester = b["id"]
            self.env._disable_defense(b["id"], now + 2)
