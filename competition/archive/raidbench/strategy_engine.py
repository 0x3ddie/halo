"""TH19 strategic rollout with separate army, spells, siege cargo and reinforcements.

v1 replay verification remains unchanged. State/decisions are sampled once per second;
attacks inside that interval use individual clocks. Coordinates/pathing are discretized.
"""

import hashlib
import math
from copy import deepcopy

from . import combat_catalog as cat
from . import spell_combat as spells
from .engine import MAX_TICKS, RaidEnv, _int, _Unit
from .squad_combat import SquadState, expand_squad
from .strategy_abilities import AbilityState, barrel_profiles
from .strategy_companions import WALL_BYPASS, CompanionState
from .strategy_defenses import DefenseState
from .strategy_rules import (
    BUILDINGS,
    RESOURCE,
    RULESET,
    RUNTIME_TROOPS,
    decode_garrison,
    dist_to_building,
    heroes,
    pets,
    strategic_layout,
    validate_loadout,
)
from .strategy_siege import siege_advance, siege_destroyed
from .strategy_traps import TRAP_SUMMONS, TrapState
from .th19_mechanics import TH19Combat, along, push


def value(p, *keys, default=0):
    for key in keys:
        if p.get(key) is not None and isinstance(p[key], (float, int)):
            return p[key]
    return default


class StrategicRaid(TH19Combat, RaidEnv):
    dragon_windup = 2.875

    def __init__(self, layout, loadout, seed=0):
        self.loadout = validate_loadout(loadout)
        self._garrison = {}
        for placed in layout.get("placements", []):
            if placed["source_type"] == "clan-castle":
                raw = placed["source"].get("troops")
                self._garrison = decode_garrison(raw)
        self._trap_layout = layout
        self._profiles = {
            **RUNTIME_TROOPS,
            **cat.SIEGE_COMBAT,
            **heroes(),
            **pets(),
            **getattr(cat, "SUMMON_COMBAT", {}),
            **spells.SPELL_SUMMONS,
            **TRAP_SUMMONS,
        }
        self._profiles["defending_longshot"] = {
            "hp": 11000,
            "damage_per_attack": 810,
            "attack_interval_s": 1.8,
            "range_tiles": 11,
            "movement_speed": 12,
            "domain": "ground",
            "target_domains": ["air", "ground"],
            "dps": 450,
            "damage_mode": "direct",
        }
        guardian = BUILDINGS["guardian_shrine_longshot"]
        self._profiles["defending_longshot"].update(
            hp=guardian["hp"],
            damage_per_attack=guardian["hit"],
            attack_interval_s=guardian["interval"],
            range_tiles=guardian["range"],
            dps=guardian["dps"],
        )
        for name, hp, dps, reach, speed, period in [
            ("smasher", 21000, 950, 1.25, 20, 1.8),
            ("logger", 12000, 350, 7, 8, 2.5),
        ]:
            self._profiles["defending_" + name] = dict(
                self._profiles["defending_longshot"],
                hp=hp,
                dps=dps,
                damage_per_attack=dps * period,
                range_tiles=reach,
                movement_speed=speed,
                attack_interval_s=period,
            )
        self._profiles.update(barrel_profiles(self._profiles))
        spec = {}
        for k, p in self._profiles.items():
            pref = str(p.get("preferred_target", "")).lower()
            role = (
                "healer"
                if value(p, "hps", "heal_per_attack") > 0 and k not in cat.SIEGE_COMBAT
                else (
                    "defense"
                    if "defen" in pref
                    else "resource"
                    if "resource" in pref
                    else "wall"
                    if "wall" in pref
                    else "any"
                )
            )
            if p.get("role") in ("defense", "healer", "resource", "support"):
                role = p["role"]
            exact_speed = value(p, "movement_speed", default=value(p, "speed") * 8) / 8
            hp = value(p, "hp")
            domain = p.get("domain", "ground")
            if hp <= 0 or domain not in ("ground", "air"):
                raise ValueError(f"incomplete strategic profile: {k}")
            spec[k] = {
                "hp": hp,
                "housing": max(1, int(value(p, "housing", default=1))),
                "range": value(p, "range_tiles", "range", default=0.5),
                "dps": value(p, "dps"),
                "role": role,
                "domain": domain,
                "speed": max(0.001, exact_speed),
            }
        self._v2_specs = spec
        prepared = strategic_layout(layout)
        self._modes = {b["id"]: b["mode"] for b in prepared["buildings"] if "mode" in b}
        self._building_profiles = {b["id"]: b["combat_profile"] for b in prepared["buildings"]}
        super().__init__(prepared, spec, self.loadout["army"], seed)

    def profile(self, k):
        return self._profiles[k]

    def reset(self, seed=None):
        # RaidEnv.reset() calls observe(); the version-specific fields must already exist.
        self._spell_runtime = spells.SpellRuntime()
        self._stock = {s: dict(self.loadout[s]) for s in ("spells", "cc_spells", "cc_troops", "heroes", "squads")}
        self._siege = self.loadout["siege"]
        self._siege_id = None
        self._used_cc = False
        self._defenders = []
        self._fallen_heroes = []
        self._garrison_out = False
        self._guardian_out = False
        self._enemy_lock = {}
        self._single_lock = {}
        self._spikes = {}
        self._charge = {}
        self._last_release = {}
        self._bolts = []
        self._arcs = []
        self._hidden = set()
        self._banner_out = set()
        self._hero_home = {}
        self._ready = {}
        self._freeze_until = {}
        self._shield = {}
        self._owner = {}
        self._defenses = DefenseState(self, self._trap_layout)
        self._traps = TrapState(self._trap_layout)
        self._squads = SquadState()
        self._abilities = AbilityState(self)
        self._companions = CompanionState(self)
        self._death_done = set()
        self._burst = {}
        self._pending_bombs = []
        super().reset(seed)
        for bid, b in self._buildings.items():
            b["combat_profile"] = self._building_profiles[bid]
            if bid in self._modes:
                b["mode"] = self._modes[bid]
            if b["kind"] == "hidden_tesla":
                self._hidden.add(bid)
            if b["kind"] == "firecracker_tower":
                b.update(splash_radius=1, splash_fraction=1)
        self._wall_hp = dict.fromkeys(self._wall_cells, float(BUILDINGS["wall"]["hp"]))
        if len(self._wall_hp) == 350:
            # Editor exports do not locate the 150 upgraded segments. A stable
            # coordinate ordering keeps this assumption identical across seeds.

            order = sorted(self._wall_hp, key=lambda p: hashlib.sha256(str(p).encode()).digest())
            for pos in order[150:]:
                self._wall_hp[pos] = 14000.0
        self.done = False
        return self.observe()

    def _spawn(self, name, x, y, count=1):
        spec = self._spec[name]
        new = []
        for _ in range(count):
            u = _Unit(self._next_id, name, x, y, spec["hp"])
            self._next_id += 1
            self._units.append(u)
            new.append(u)
            self._shield[u.id] = value(self.profile(name), "shield_hp")
            self._abilities.on_spawn(u, self.ticks)
        return new

    def _enemy(self, name, b):
        u = _Unit(self._next_id, name, b["x"], b["y"], self._spec[name]["hp"])
        self._next_id += 1
        self._defenders.append(u)
        return u

    def _is_hero(self, u):
        return u.unit in heroes()

    def _is_siege(self, u):
        return u.unit in cat.SIEGE_COMBAT

    def _revive(self, u, hp):
        if u not in self._fallen_heroes:
            return
        self._fallen_heroes.remove(u)
        self._death_done.discard(u.id)
        u.hp = min(hp, self._spec[u.unit]["hp"])
        self._units.append(u)

    def _disable_defense(self, bid, until):
        self._freeze_until[bid] = max(self._freeze_until.get(bid, 0), until)

    def _wall_hit(self, p, amount):
        if p not in self._wall_hp:
            return
        self._wall_hp[p] = max(0, self._wall_hp[p] - amount)
        if not self._wall_hp[p]:
            del self._wall_hp[p]
            self._fields.clear()

    def _ability_hit(self, bid, damage):
        b = self._buildings[bid]
        if self._spell_runtime.building_effects(b, self).get("invulnerable"):
            return 0
        before = b["hp"]
        b["hp"] = max(0, before - damage)
        if b["hp"] < before:
            self._defenses.damaged.add(bid)
        return before - b["hp"]

    def _release(self, x, y):
        if self._used_cc:
            return
        self._used_cc = True
        for k, n in self._stock["cc_troops"].items():
            for u in self._spawn(k, x, y, n):
                if self._siege_id is not None:
                    self._abilities.from_siege(u)
        self._stock["cc_troops"].clear()

    def _entry(self, a):
        if a["side"] not in self._zones:
            raise ValueError("unknown side")
        return self._zones[a["side"]][_int(a["slot"], "slot", 0, 4)]

    def step(self, a):
        if self.done:
            raise ValueError("episode is already done")
        if not isinstance(a, dict):
            raise ValueError("action must be an object")
        k = a.get("type")
        schema = {
            "wait": "",
            "eternal_tome": "",
            "deploy": "unit count side slot",
            "deploy_split": "unit groups",
            "deploy_cc": "side slot",
            "deploy_siege": "side slot",
            "deploy_squad": "squad side slot",
            "open_siege": "",
            "cast": "spell x y source",
            "deploy_hero": "hero side slot",
            "deploy_recalled": "side slot",
        }
        if not isinstance(k, str) or k not in schema or set(a) != {"type", *schema[k].split()}:
            raise ValueError("unknown action or unexpected fields")
        if "side" in a:
            x, y = self._entry(a)
        if k == "deploy_split":
            name = a["unit"]
            parts = a["groups"]
            if not isinstance(name, str) or not isinstance(parts, list) or not 2 <= len(parts) <= 20:
                raise ValueError("split requires two to twenty groups")
            drops = []
            for part in parts:
                if (
                    not isinstance(part, dict)
                    or set(part) != {"side", "slot", "count"}
                    or not isinstance(part["side"], str)
                ):
                    raise ValueError("invalid split group")
                drops.append((*self._entry(part), _int(part["count"], "count", 1)))
            n = sum(t[2] for t in drops)
            if n > self._remaining.get(name, 0):
                raise ValueError("insufficient camp troops")
            for dx, dy, num in drops:
                self._spawn(name, dx, dy, num)
            self._remaining[name] -= n
        elif k == "deploy":
            name = a["unit"]
            n = _int(a["count"], "count", 1)
            if not isinstance(name, str) or n > self._remaining.get(name, 0):
                raise ValueError("invalid camp deployment")
            self._spawn(name, x, y, n)
            self._remaining[name] -= n
        elif k == "deploy_squad":
            name = a["squad"]
            if not isinstance(name, str) or self._stock["squads"].get(name, 0) < 1:
                raise ValueError("squad unavailable")
            members = []
            for unit, n in expand_squad(name).items():
                members.extend(self._spawn(unit, x, y, n))
            self._squads.register(name, members, self.ticks)
            self._stock["squads"][name] -= 1
        elif k == "eternal_tome":
            self._companions.activate_tome()
        elif k == "deploy_hero":
            name = a["hero"]
            if name not in self._stock["heroes"]:
                raise ValueError("hero unavailable")
            pet = self._stock["heroes"].pop(name)
            [hero] = self._spawn(name, x, y)
            if pet:
                [buddy] = self._spawn(pet, x, y)
                self._owner[buddy.id] = hero.id
        elif k == "deploy_cc":
            if self._used_cc or self._siege_id is not None or not self._stock["cc_troops"]:
                raise ValueError("CC already used, in siege, or empty")
            self._release(x, y)
            self._siege = None
        elif k == "deploy_siege":
            if not self._siege or self._used_cc:
                raise ValueError("siege unavailable")
            [unit] = self._spawn(self._siege, x, y)
            self._siege = None
            self._siege_id = unit.id
        elif k == "open_siege":
            u = next((u for u in self._units if u.id == self._siege_id), None)
            if not u:
                raise ValueError("no deployed siege")
            u.hp = 0
            self._deaths()
        elif k == "cast":
            name = a["spell"]
            src = a["source"]
            if src not in ("spells", "cc_spells") or not isinstance(name, str) or self._stock[src].get(name, 0) <= 0:
                raise ValueError("spell unavailable in that reserve")
            x, y = self._point(a["x"], a["y"])
            self._spell_runtime.cast(name, x, y, self)
            self._stock[src][name] -= 1
        elif k == "deploy_recalled":
            self._spell_runtime.redeploy_recalled(x, y, self)
        self._advance()
        return self.observe()

    def _move_to(self, u, tx, ty, ignore, speed=None):
        speed = self._spec[u.unit]["speed"] if speed is None else speed
        self._abilities.reset_lock(u)
        self._charge.pop(u.id, None)
        if speed <= 0 or self.profile(u.unit).get("movement_speed") == 0:
            return
        u.credit += speed
        steps = int(u.credit)
        u.credit = round(u.credit - steps, 8)
        for _ in range(steps):
            if (u.x, u.y) == (tx, ty):
                break
            pt = self._next_cell(u, (tx, ty), ignore)
            if not ignore and pt in self._wall_hp:
                self._attack_wall(u, pt)
                break
            u.x, u.y = pt

    def _shots(self, actor, period, *, rate=1, burst=None):
        # No idle damage banking. Boundaries are half-open [tick,tick+1).
        if period is None or period <= 0 or rate <= 0:
            return 0
        at = max(self._ready.get(actor, 0), self.ticks)
        n = 0
        while at < self.ticks + 1 - 1e-8:
            n += 1
            self._last_release[actor] = at
            if burst and self._burst.get(actor, 0) + 1 >= burst[0]:
                at += burst[1] / rate
                self._burst[actor] = 0
            else:
                at += period / rate
                if burst:
                    self._burst[actor] = self._burst.get(actor, 0) + 1
        self._ready[actor] = at
        return n

    def _attack_wall(self, u, pt):
        p = self.profile(u.unit)
        k = p.get("base_unit", u.unit)
        stats = p.get("wiki_level_stats", {})

        def from_wiki(keys):
            for name in keys:
                if name in stats:
                    try:
                        return float(str(stats[name]).replace(",", ""))
                    except ValueError:
                        continue
            return None

        hit = from_wiki(
            (
                "Damage vs. Walls",
                "Damage to Walls",
                "Damage vs Walls",
                "Damage per Hit vs. Walls",
                "Wall Damage per Hit",
            )
        )
        if hit is None:
            hit = value(p, "damage_per_attack", "damage_per_hit")
        tick = 0.4 if k == "root_rider" else value(p, "attack_interval_s", default=1)
        hits = self._shots(u.id, tick)
        if hits:
            self._wall_hit(pt, hit * hits)
            if k in ("wall_breaker", "super_wall_breaker"):
                extra = from_wiki(("Damage when destroyed vs. Walls", "Damage when destroyed to Walls")) or 0
                self._wall_hit(pt, extra)
                u.hp = 0

    def _garrisons(self):
        living = [
            u
            for u in self._units
            if u.hp > 0
            and not self._spell_runtime.unit_effects(u, self).get("invisible")
            and not self._abilities.is_hidden(u, self.ticks)
            and not self._squads.hidden(u, self.ticks)
            and not self._companions.hidden(u)
        ]
        self._wake(living)
        for b in self._buildings.values():
            if b["hp"] <= 0:
                continue
            if (
                b["kind"] == "clan_castle"
                and not self._garrison_out
                and self._garrison
                and any(math.hypot(u.x - b["x"], u.y - b["y"]) <= 13 for u in living)
            ):
                for k, n in self._garrison.items():
                    for _ in range(n):
                        self._enemy(k, b)
                self._garrison_out = True
            if (
                b["kind"].startswith("guardian_shrine_")
                and not self._guardian_out
                and (
                    self._buildings[self._hall_id]["hp"] <= 0
                    or any(math.hypot(u.x - b["x"], u.y - b["y"]) <= 19 for u in living)
                )
            ):
                self._enemy("defending_" + b["kind"].removeprefix("guardian_shrine_"), b)
                self._guardian_out = True

    def _hurt(self, u, amount):
        if amount <= 0 or u.hp <= 0 or self._squads.protected(u, self.ticks):
            return
        if self.ticks < self._companions.tome_members.get(u.id, 0):
            return
        if self._shield.get(u.id, 0) > 0:
            self._shield[u.id] = max(0, self._shield[u.id] - amount)
            return
        if self._companions.prevent_damage(u, amount):
            return
        u.hp = max(0, u.hp - amount)

    def _deaths(self):
        for u in list(self._units):
            if u.hp > 0:
                continue
            if u.id not in self._death_done:
                self._death_done.add(u.id)
                if u.unit == "electro_dragon" and u.id not in self._traps.ejected:
                    self._death_lightning(u)
                siege_destroyed(self, u)
                if self._is_hero(u):
                    self._fallen_heroes.append(u)
                if u.id == self._siege_id:
                    self._release(u.x, u.y)
                    self._siege_id = None
        self._units[:] = [u for u in self._units if u.hp > 0]
        for foe in list(self._defenders):
            if foe.hp > 0:
                continue
            pos = {"x": foe.x, "y": foe.y}
            if foe.unit in ("ice_hound", "lava_hound"):
                details = self.profile(foe.unit)["wiki_level_stats"]
                n = next(v for k, v in details.items() if "Pups Spawned" in k and "On Defense" in k)
                for _ in range(n):
                    self._enemy("ice_pup" if foe.unit == "ice_hound" else "lava_pup", pos)
            if foe.unit == "electro_dragon":
                self._death_lightning(foe, True)
            if foe.unit == "defending_smasher":
                self._defenses.smasher_aura = (foe.x, foe.y)
            if foe.unit == "defending_longshot":
                row = BUILDINGS["guardian_shrine_longshot"]
                radius = float(row["attack"]["Death Damage Radius"].split()[0])
                for ally in self._squads.splash_targets(
                    [a for a in self._units if math.hypot(a.x - foe.x, a.y - foe.y) <= radius]
                ):
                    self._hurt(
                        ally,
                        float(row["counts"]["Damage Upon Death"].replace(",", ""))
                        * self._spell_runtime.unit_effects(ally, self).get("incoming_mult", 1),
                    )
        self._defenders[:] = [u for u in self._defenders if u.hp > 0]

    def _person_in_range(self, u, targets, reach, ground_only=False):
        return [
            v
            for v in targets
            if v.hp > 0
            and (not ground_only or self._spec[v.unit]["domain"] == "ground")
            and math.hypot(u.x - v.x, u.y - v.y) <= max(1, reach)
        ]

    def _act(self, u):
        p = self.profile(u.unit)
        s = self._spec[u.unit]
        effects = self._spell_runtime.unit_effects(u, self)
        if effects.get("disabled") or u.hp <= 0:
            self._charge.pop(u.id, None)
            self._abilities.reset_lock(u)
            return
        if p.get("can_attack") is False:
            return
        role = s["role"]
        reach = s["range"]
        speed = s["speed"] + effects.get("speed_add", 0) + self._abilities.speed_bonus(u, self.ticks) / 8
        poisoned = self._defenses.poisoned(u)
        if poisoned:
            speed *= 0.65
        ignore = (
            s["domain"] == "air"
            or effects.get("pass_walls")
            or u.unit in WALL_BYPASS
            or u.unit
            in {"hog_rider", "super_hog_rider", "miner", "super_miner", "headhunter", "battle_drill", "diggy"}
        )
        if self._companions.before_action(u, ignore, speed, effects):
            return
        if u.unit == "ruin_witch":
            goal = self._abilities.ruin_goal(u)
            if goal:
                self._move_to(u, *goal, ignore, speed)
            return
        if role == "healer":
            targets = [
                a
                for a in self._units
                if a.id != u.id
                and a.hp > 0
                and not self._is_siege(a)
                and (u.unit != "healer" or self._spec[a.unit]["domain"] == "ground")
            ]
            if not targets:
                return
            targets.sort(key=lambda a: (a.hp >= self._spec[a.unit]["hp"], math.hypot(a.x - u.x, a.y - u.y), a.id))
            ally = targets[0]
            if math.hypot(u.x - ally.x, u.y - ally.y) > max(1, reach):
                self._move_to(u, ally.x, ally.y, ignore, speed)
                return
            hit = value(p, "heal_per_attack")
            period = value(p, "attack_interval_s", default=1)
            for v in (
                targets[:1]
                if u.unit != "druid"
                else [a for a in targets if math.hypot(a.x - ally.x, a.y - ally.y) <= 3][:4]
            ):
                if not hit:
                    break
                if v == ally:
                    n = self._shots(u.id, period)
                v.hp = min(self._spec[v.unit]["hp"], v.hp + hit * n * effects.get("damage_mult", 1))
            return
        if role == "wall" and p.get("base_unit", u.unit) in ("wall_breaker", "super_wall_breaker") and self._wall_hp:
            target = min(self._wall_hp, key=lambda pt: (math.hypot(u.x - pt[0], u.y - pt[1]), pt))
            if math.hypot(u.x - target[0], u.y - target[1]) <= max(1, reach):
                self._attack_wall(u, target)
            else:
                self._move_to(u, *target, False, speed)
            return
        alive = [
            b
            for b in self._buildings.values()
            if b["hp"] > 0
            and b["id"] not in self._hidden
            and not self._spell_runtime.building_effects(b, self).get("untargetable")
        ]
        if siege_advance(self, u, alive, ignore, speed):
            return
        if not alive:
            return
        targets = (
            [b for b in alive if b["targets"] != "none" and b["kind"] != "clan_castle"]
            if role == "defense" or effects.get("prefer_defenses")
            else [b for b in alive if b["kind"] in RESOURCE]
            if role == "resource"
            else alive
        )
        b = min(targets or alive, key=lambda b: (dist_to_building(u, b), self._rank[b["id"]]))
        b = self._companions.building_target(u, b, alive)
        b = self._squads.share_target(u, b, alive)
        enemies = [
            v
            for v in self._defenders
            if v.hp > 0
            and self._spec[v.unit]["domain"] in p.get("target_domains", ["ground"])
            and not self._spell_runtime.defender_effects(v, self).get("invisible")
        ]
        v = min(enemies, key=lambda v: (math.hypot(v.x - u.x, v.y - u.y), v.id), default=None)
        attack_enemy = v is not None and role == "any" and math.hypot(v.x - u.x, v.y - u.y) <= max(5, reach)
        # Once charging, finish on a still-valid target instead of changing
        # victims each tick merely because another unit moved slightly closer.
        lock = self._charge.get(u.id)
        if lock is not None:
            old = next((other for other in enemies if str(other.id) == lock), None)
            if old and math.hypot(old.x - u.x, old.y - u.y) <= max(1, reach):
                v, attack_enemy = old, True
            elif lock in self._buildings:
                old = self._buildings[lock]
                if (
                    old["hp"] > 0
                    and dist_to_building(u, old) <= reach
                    and not self._spell_runtime.building_effects(old, self)["untargetable"]
                ):
                    b, attack_enemy = old, False
        if attack_enemy and math.hypot(v.x - u.x, v.y - u.y) > max(1, reach):
            self._move_to(u, v.x, v.y, ignore, speed)
            return
        if not attack_enemy and dist_to_building(u, b) > max(0.5, reach):
            self._move_to(u, b["x"], b["y"], ignore, speed)
            return
        hit = value(p, "damage_per_attack", "damage_per_hit")
        period = value(p, "attack_interval_s")
        if period <= 0 and hit > 0 and value(p, "dps") > 0:
            period = hit / p["dps"]
        wall_bomber = p.get("base_unit", u.unit) in ("wall_breaker", "super_wall_breaker")
        suicide = u.unit in ("firemite", "yetimite", "electromite") or wall_bomber
        burst = None
        if u.unit == "super_dragon":
            c = p["wiki_constants"]
            period = float(c["Time Between Shots"].removesuffix("s"))
            burst = (c["Shots per Burst"], float(c["Time Between Bursts"].removesuffix("s")))
        if not hit or (not period and not suicide):
            return
        target = str(v.id) if attack_enemy else b["id"]
        self._ready_dragon(u, target, u.id)
        hit, period = self._abilities.attack_stats(u, target, hit, period, self.ticks)
        hit, period = self._companions.attack_stats(u, b, hit, period)
        for _ in range(1 if suicide else self._shots(u.id, period, burst=burst, rate=0.75 if poisoned else 1)):
            if u.hp <= 0 or (attack_enemy and v.hp <= 0):
                break
            dmg = hit * effects.get("damage_mult", 1)
            if attack_enemy:
                self._hurt(v, dmg)
                self._secondary(u, v, dmg)
                if suicide:
                    u.hp = 0
                continue
            if wall_bomber:
                dmg += value(p["wiki_level_stats"], "Damage when destroyed")
            if b["hp"] <= 0:
                break
            if b["kind"] in RESOURCE:
                dmg *= self._companions.resource_multiplier(u) if role == "resource" or u.unit == "greedy_raven" else 1
            if b["kind"] in RESOURCE:
                dmg *= p.get("resource_damage_mult", 1)
            self._strike_structure(u, b, dmg)
            self._secondary(u, b, dmg)
            if u.unit != "electro_dragon":
                self._abilities.after_attack(u, b, dmg, self.ticks)
            self._companions.after_hit(u, b, dmg)
            if suicide:
                u.hp = 0

    def _release_one_cc(self, x, y):
        if self._used_cc:
            return None
        for name in list(self._stock["cc_troops"]):
            if self._stock["cc_troops"][name] <= 0:
                continue
            self._stock["cc_troops"][name] -= 1
            [u] = self._spawn(name, x, y)
            self._abilities.from_siege(u)
            return u
        return None

    def _enemy_act(self, v):
        if v.hp <= 0:
            return
        ef = self._spell_runtime.defender_effects(v, self)
        if ef.get("disabled"):
            self._charge.pop(v.id, None)
            return
        p = self.profile(v.unit)
        s = self._spec[v.unit]
        pool = [
            u
            for u in self._units
            if u.hp > 0
            and self._spec[u.unit]["domain"] in p.get("target_domains", ["ground"])
            and not self._spell_runtime.unit_effects(u, self).get("invisible")
            and not self._squads.hidden(u, self.ticks)
            and not self._companions.hidden(u)
            and not self._abilities.is_hidden(u, self.ticks)
        ]
        if v.id in self._hero_home:
            pool = [u for u in pool if math.dist((u.x, u.y), self._hero_home[v.id]) <= 9 + s["range"]]
        if not pool:
            self._charge.pop(v.id, None)
            return
        u = min(pool, key=lambda a: (a.id != self._charge.get(v.id), math.hypot(a.x - v.x, a.y - v.y), a.id))
        if math.hypot(u.x - v.x, u.y - v.y) > max(1, s["range"]):
            self._move_to(v, u.x, u.y, True, s["speed"] * ef.get("speed_mult", 1))
            return
        hit = value(p, "damage_per_attack", "damage_per_hit")
        if v.unit == "inferno_dragon":
            key = (v.id, u.id)
            start = self._enemy_lock.get(key, self.ticks)
            self._enemy_lock = {pair: t for pair, t in self._enemy_lock.items() if pair[0] != v.id}
            self._enemy_lock[key] = start
            label = (
                "After 3.2s" if self.ticks - start >= 3.2 else "After 1.7s" if self.ticks - start >= 1.7 else "Initial"
            )
            hit = p["wiki_level_stats"]["Damage per Second / " + label] * p["attack_interval_s"]
        if v.unit == "defending_smasher" and self._buildings[self._hall_id]["hp"] <= 0:
            hit *= 1.6
        self._ready_dragon(v, u.id, ("defender", v.id))
        n = self._shots(("defender", v.id), value(p, "attack_interval_s"), rate=ef.get("attack_rate_mult", 1))
        for _ in range(n):
            if u.hp <= 0:
                break
            self._secondary(v, u, hit * self._defenses.damage_multiplier(v), True)
            self._hurt(
                u,
                hit
                * self._defenses.damage_multiplier(v)
                * self._spell_runtime.unit_effects(u, self).get("incoming_mult", 1),
            )

    def _tower(self, b):
        name = b["kind"]
        f = BUILDINGS[b["combat_profile"].split("/")[-1]]
        flags = self._spell_runtime.building_effects(b, self)
        if (
            b["hp"] <= 0
            or flags.get("disabled")
            or self._freeze_until.get(b["id"], 0) > self.ticks
            or b["id"] in self._hidden
        ):
            self._single_lock.pop(b["id"], None)
            return
        if not f["hit"] and name != "air_sweeper":
            return
        if name == "revenge_tower" and self.result()["destroyed"] < 5:
            return

        def dist(u):
            return math.hypot(u.x - b["x"], u.y - b["y"])

        targets = sorted(
            [
                u
                for u in self._units
                if u.hp > 0
                and self._defenses.in_facing(b, u)
                and (
                    f["targets"] in ("both", self._spec[u.unit]["domain"])
                    or self.profile(u.unit).get("both_targetable")
                )
                and f["min_range"] <= dist(u) <= f["range"]
                and not self._spell_runtime.unit_effects(u, self).get("invisible")
                and not self._squads.hidden(u, self.ticks)
                and not self._companions.hidden(u)
                and not self._abilities.is_hidden(u, self.ticks)
            ],
            key=lambda u: (dist(u), u.id),
        )
        if not targets:
            self._single_lock.pop(b["id"], None)
            return
        single = name == "inferno_tower" and b.get("mode") == "single"
        if single:
            uid, start = self._single_lock.get(b["id"], (None, self.ticks))
            locked = next((u for u in targets if u.id == uid), None)
            if locked is None:
                locked, start = targets[0], self.ticks
            targets = [locked]
            self._single_lock[b["id"]] = (locked.id, start)
        mult = flags.get("damage_mult", 1) * self._defenses.damage_multiplier(b)
        hit = f["hit"]
        period = f["interval"]
        burst = None
        extra = None
        if name in ("multi_gear_tower", "firespitter") and b.get("mode") != "long-range":
            a = f["attack"]
            burst = (int(a["Shots Per Burst"].split()[0]), float(a["Time Between Bursts"].removesuffix("s")))
        if name == "revenge_tower":
            lost = self.result()["destroyed"]
            if lost >= 25:
                hit, period = 250, (0.35 if lost >= 50 else 0.6)
                extra = [150, 90] if lost >= 50 else [150]
        n = self._shots(b["id"], period, burst=burst, rate=flags.get("active_fraction", 1))
        for _ in range(n):
            live = [u for u in targets if u.hp > 0]
            if not live:
                break
            if name == "air_sweeper":
                for u in [*live[1:], live[0]]:
                    length, width, _distance = along(b, live[0], u)
                    if u is live[0] or (length > 0 and width <= length * 0.268):
                        push(self, u, b, 4)
                continue
            primary = (
                live[:6]
                if name == "inferno_tower"
                else [live[i % len(live)] for i in range(3)]
                if name == "multi_archer_tower"
                else live[:1]
            )
            for u in primary:
                damage = hit
                if single:
                    age = self.ticks - self._single_lock[b["id"]][1] + _ * period
                    damage = period * (3300 if age >= 5.25 else 330 if age >= 1.5 else 155)
                if name == "monolith":
                    damage += 0.15 * self._spec[u.unit]["hp"]
                self._hurt(u, damage * mult * self._spell_runtime.unit_effects(u, self).get("incoming_mult", 1))
                if name == "firecracker_tower":
                    self._sparks(b, u, mult)
                if name == "crafting_station":
                    self._pending_bombs.append((self.ticks + 3, u.x, u.y, float(f["counts"]["explosion_damage"])))
                splash = self._squads.splash_targets(
                    [u]
                    + [
                        v
                        for v in (self._units if name == "firecracker_tower" else live)
                        if v.hp > 0
                        and v.id != u.id
                        and f["splash"] > 0
                        and math.hypot(v.x - u.x, v.y - u.y) <= f["splash"]
                    ]
                )
                for v in splash:
                    if v.id != u.id:
                        self._hurt(v, hit * mult * self._spell_runtime.unit_effects(v, self).get("incoming_mult", 1))
                chain = extra or (
                    [246.4]
                    if name == "ricochet_cannon"
                    else [166.4 * 0.4**i for i in range(15)]
                    if name == "super_wizard_tower"
                    else []
                )
                seen = {u.id}
                last = u
                for dmg in chain:
                    near = [
                        v
                        for v in live
                        if v.id not in seen and v.hp > 0 and math.hypot(last.x - v.x, last.y - v.y) <= 4
                    ]
                    if not near:
                        break
                    last = min(near, key=lambda v: (math.hypot(v.x - last.x, v.y - last.y), v.id))
                    seen.add(last.id)
                    self._hurt(last, dmg * mult * self._spell_runtime.unit_effects(last, self).get("incoming_mult", 1))

    def _advance(self):
        start_hp = {u.id: u.hp for u in self._units}
        self._companions.begin_tick()
        self._companions.check_aura()
        self._spell_runtime.before_tick(self)
        self._abilities.advance(self.ticks, 1)
        self._garrisons()
        self._resolve_lightning()
        for u in list(self._units):
            self._act(u)
        self._traps.tick(self)
        self._defenses.begin_tick()
        for v in list(self._defenders):
            self._enemy_act(v)
        for b in self._buildings.values():
            self._tower(b)
        for due, x, y, damage in self._pending_bombs:
            if due == self.ticks:
                for u in self._squads.splash_targets([v for v in self._units if math.hypot(v.x - x, v.y - y) <= 2.5]):
                    self._hurt(u, damage * self._spell_runtime.unit_effects(u, self).get("incoming_mult", 1))
        self._pending_bombs = [a for a in self._pending_bombs if a[0] > self.ticks]
        self.ticks += 1
        self._spell_runtime.after_tick(self)
        for u in list(self._units):
            before = start_hp.get(u.id, self._spec[u.unit]["hp"])
            if u.hp < before and u.id not in self._traps.ejected:
                self._abilities.on_hp_change(u, before, self.ticks)
        self._deaths()
        state = self._spell_runtime.state(self)
        self.done = (
            self.ticks >= MAX_TICKS
            or not any(b["hp"] > 0 for b in self._buildings.values())
            or not (
                self._units
                or any(self._stock["squads"].values())
                or any(self._remaining.values())
                or self._siege
                or self._stock["heroes"]
                or any(self._stock["cc_troops"].values())
                or any(self._stock["spells"].values())
                or any(self._stock["cc_spells"].values())
                or self._arcs
                or self._bolts
                or self._spell_runtime.has_pending_summons()
                or any(state.get(k) for k in ("active", "recalled"))
            )
        )

    def observe(self):
        o = super().observe()
        o["buildings"] = [b for b in o["buildings"] if b["id"] not in self._hidden]
        for row, u in zip(o["units"], self._units, strict=True):
            row["max_hp"] = self._spec[u.unit]["hp"]
            row.update(self._squads.observed(u))
        o.update(
            eternal_tome=self._companions.tome_state(),
            revealed_traps=self._traps.revealed(),
            pending_lightning=len(self._bolts) + len(self._arcs),
            defense_state=self._defenses.observe(),
            fallen_hero_tiles=[{"hero": u.unit, "x": u.x, "y": u.y} for u in self._fallen_heroes],
            ruleset=RULESET,
            loadout=deepcopy(self.loadout),
            strategic_reserves=deepcopy(self._stock),
            siege_remaining=self._siege,
            siege_unit_id=self._siege_id,
            cc_released=self._used_cc,
            spell_state=self._spell_runtime.state(self),
            defending_heroes=[
                deepcopy(p["source"])
                for p in self._trap_layout.get("placements", [])
                if p.get("source_type") == "hero-banner"
            ],
            defenders=[
                {"id": v.id, "unit": v.unit, "x": v.x, "y": v.y, "hp": v.hp, "max_hp": self._spec[v.unit]["hp"]}
                for v in self._defenders
            ],
            fallen_heroes=[u.unit for u in self._fallen_heroes],
            wall_max_hp=BUILDINGS["wall"]["hp"],
        )
        return o
