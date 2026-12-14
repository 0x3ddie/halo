"""TH19 max-level Home Village spells for the strategic ruleset (real HP, 1s steps)."""

import json
import math
from collections import Counter
from pathlib import Path

_DATA = json.loads(Path(__file__).with_name("data").joinpath("spell_combat.json").read_text())
SPELLS = _DATA["cards"]
SPELL_CAPACITY = 11
CC_SPELL_CAPACITY = 4
# Speeds here are tiles/s (8 game speed units = one tile/s).
SPELL_SUMMONS = {
    "spell_bat": {
        "housing": 1,
        "hp": 50,
        "dps": 35,
        "damage_per_hit": 70,
        "attack_interval_s": 2,
        "speed": 7,
        "range": 0.8,
        "domain": "air",
        "role": "defense",
        "can_attack": True,
        "resource_damage_mult": 0.4,
    },
    # The wiki's main Skeleton Spell table lists 25 DPS at a 1s interval. Its subpage
    # inconsistently also lists 30 damage/hit. Use the internally consistent main row.
    "spell_skeleton": {
        "housing": 1,
        "hp": 30,
        "dps": 25,
        "damage_per_hit": 25,
        "attack_interval_s": 1,
        "speed": 3,
        "range": 0.4,
        "domain": "ground",
        "role": "any",
        "can_attack": True,
        "shield_hp": 30,
    },
    "spell_totem": {
        "housing": 1,
        "hp": 14000,
        "dps": 0,
        "damage_per_hit": 0,
        "attack_interval_s": 1,
        "speed": 0,
        "range": 0,
        "domain": "ground",
        "role": "support",
        "can_attack": False,
        "both_targetable": True,
    },
}


def validate_spell_stock(stock, donated=False, heroes_available=False):
    if not isinstance(stock, dict):
        raise ValueError("spell stock must be a map of counts")
    used = 0
    for key, count in stock.items():
        if key not in SPELLS or type(count) is not int or count < 1:
            raise ValueError(f"unknown spell or invalid count: {key}")
        if donated and SPELLS[key]["cc_donation"] != "listed":
            raise ValueError(f"{key} donation is unverified in the pinned Clan Castle table")
        if key == "revive" and not heroes_available:
            raise ValueError("revive needs a hero in this loadout")
        used += SPELLS[key]["housing"] * count
    cap = CC_SPELL_CAPACITY if donated else SPELL_CAPACITY
    if used > cap:
        raise ValueError(f"spell stock needs {used} of {cap} spaces")
    return used


def _hero(u, env):
    return getattr(env, "_is_hero", lambda unit: False)(u)


def _siege(u, env):
    return (
        getattr(env, "_is_siege", lambda _u: False)(u)
        or u.unit in getattr(env, "_siege_types", ())
        or env._spec.get(u.unit, {}).get("category") == "siege"
        or u.unit
        in {
            "wall_wrecker",
            "battle_blimp",
            "stone_slammer",
            "siege_barracks",
            "log_launcher",
            "flame_flinger",
            "battle_drill",
            "troop_launcher",
            "sky_wagon",
        }
    )


def _near(area, u):
    return (u.x - area["x"]) ** 2 + (u.y - area["y"]) ** 2 <= area["r"] ** 2


def _building_near(area, b):
    # Closest point on the hitbox, with the cast at the center of its tile.
    x, y, w, h = b.get("footprint") or (b["x"], b["y"], 1, 1)
    dx = max(x - 0.5 - area["x"], 0, area["x"] - (x + w - 0.5))
    dy = max(y - 0.5 - area["y"], 0, area["y"] - (y + h - 0.5))
    return dx * dx + dy * dy <= area["r"] ** 2


def _max_hp(u, env):
    return env._spec[u.unit]["hp"]


def _point(env, x, y):
    if type(x) is not int or type(y) is not int or not (0 <= x < env.width and 0 <= y < env.height):
        raise ValueError("cast tile is outside the map")


class SpellRuntime:
    def __init__(self):
        self.areas = []
        self.quakes = Counter()
        self.wall_max = {}
        self.ice = {}
        self.anger = {}
        self.clone_expires = {}
        self.recalled = []
        self.paused_anger = {}
        self.poison = {}
        self.last_apply_tick = None

    def _area(self, name, x, y, env):
        stats = SPELLS[name]["stats"]
        return {
            "name": name,
            "x": x,
            "y": y,
            "r": stats["radius_tiles"],
            "start": env.ticks,
            "end": env.ticks + stats.get("duration_s", 0),
        }

    def has_pending_summons(self):
        return any(a["name"] in ("bat", "skeleton") and a["released"] < a["count"] for a in self.areas)

    def state(self, env):
        return {
            "active": [
                {"spell": a["name"], "x": a["x"], "y": a["y"], "ends_at_s": a["end"]}
                for a in self.areas
                if env.ticks < a["end"]
            ],
            "recalled": [{"unit": u.unit, "id": u.id, "hp": u.hp} for u, _ in self.recalled],
        }

    def _spawn(self, env, kind, x, y):
        before = len(env._units)
        env._spawn(kind, x, y, count=1)
        if len(env._units) != before + 1:
            raise ValueError("spell spawn hook must append one live unit")
        return env._units[-1]

    def _strike(self, kind, area, env):
        s = SPELLS[kind]["stats"]

        def damage(key, maxhp, pct):
            self.quakes[key] += 1
            return maxhp * pct / 100 / (2 * self.quakes[key] - 1)

        for b in env._buildings.values():
            if b["hp"] <= 0 or not _building_near(area, b) or self.building_effects(b, env)["invulnerable"]:
                continue
            if "storage" in b["kind"] or (kind == "lightning" and b["kind"] in ("town_hall", "clan_castle")):
                continue
            hit = (
                s["damage_per_cast"]
                if kind == "lightning"
                else damage(("b", b["id"]), b["max_hp"], s["building_max_hp_pct"])
            )
            b["hp"] = max(0, b["hp"] - hit)
        for u in getattr(env, "_defenders", []):
            if u.hp <= 0 or not _near(area, u):
                continue
            if kind == "earthquake" and env._spec[u.unit]["domain"] != "ground":
                continue
            hit = (
                s["damage_per_cast"]
                if kind == "lightning"
                else damage(("d", u.id), _max_hp(u, env), s["defender_max_hp_pct"])
            )
            u.hp = max(0, u.hp - hit)
        for p, hp in list(env._wall_hp.items()):
            if (p[0] - area["x"]) ** 2 + (p[1] - area["y"]) ** 2 > area["r"] ** 2:
                continue
            if kind == "lightning":
                hit = s["damage_per_cast"]
            else:
                self.quakes[("wall", p)] += 1
                n = self.quakes[("wall", p)]
                # Cache base HP before any combat damage in before_tick() or the caller's reset.
                mx = self.wall_max.setdefault(p, hp)
                hit = mx * (s["building_max_hp_pct"] / n + 5 * (n - 1) ** 2) / 100
            if hit >= hp or (kind == "earthquake" and n >= 4):
                del env._wall_hp[p]
                env._fields.clear()
            else:
                env._wall_hp[p] = hp - hit

    def cast(self, name, x, y, env):
        if name not in SPELLS:
            raise ValueError("unknown spell")
        _point(env, x, y)
        area = self._area(name, x, y, env)
        s = SPELLS[name]["stats"]
        now = env.ticks
        if not self.wall_max and env._wall_hp:
            self.wall_max.update(env._wall_hp)
        if name in ("lightning", "earthquake"):
            self._strike(name, area, env)
            if name == "lightning":
                area["end"] = now + s["stun_s"]
                self.areas.append(area)
        elif name == "revive":
            pool = [u for u in getattr(env, "_fallen_heroes", []) if _near(area, u)]
            if not pool:
                raise ValueError("no fallen hero in revive radius")
            u = min(pool, key=lambda z: ((z.x - x) ** 2 + (z.y - y) ** 2, z.id))
            env._revive(u, _max_hp(u, env) * s["revive_hp_pct"] / 100)
        elif name == "recall":
            pool = [
                u for u in env._units if u.hp > 0 and _near(area, u) and not _siege(u, env) and u.unit != "spell_totem"
            ]
            left = s["recall_housing"]
            for u in sorted(pool, key=lambda z: (not _hero(z, env), -self._housing(z, env), z.id)):
                cost = self._housing(u, env)
                if cost > left:
                    continue
                left -= cost
                life = self.clone_expires.pop(u.id, None)
                self.recalled.append((u, None if life is None else life - now))
                if self.anger.get(u.id, 0) > now:
                    self.paused_anger[u.id] = self.anger.pop(u.id) - now
                env._units.remove(u)
        elif name == "ice_block":
            for u in env._units:
                if _near(area, u) and not _siege(u, env) and u.unit != "spell_totem":
                    self.ice[u.id] = max(self.ice.get(u.id, 0), area["end"])
            self.areas.append(area)
        elif name == "totem":
            self._spawn(env, "spell_totem", x, y)
            area["end"] = now + 0.2
            self.areas.append(area)
        else:
            if name in ("skeleton", "bat"):
                area.update(released=0, count=s["summon_count"])
                area["end"] = (
                    now
                    + (1 if name == "skeleton" else 0.6) * (s["summon_count"] - (4 if name == "skeleton" else 2))
                    + 1
                )
            if name == "healing":
                area.update(pulses=0, end=now + (s["pulses"] - 1) * s["pulse_interval_s"] + 0.001)
            if name == "rage":
                area["end"] = now + s["pulses"] * s["pulse_interval_s"]
            if name == "clone":
                area["remaining"] = s["clone_housing"]
            self.areas.append(area)

    @staticmethod
    def _housing(u, env):
        if _hero(u, env):
            return 25
        if u.id in getattr(env, "_owner", {}):
            return 20
        return env._spec[u.unit]["housing"]

    def redeploy_recalled(self, x, y, env):
        _point(env, x, y)
        if not self.recalled:
            raise ValueError("no recalled units")
        for u, lifetime in self.recalled:
            u.x, u.y = x, y
            if lifetime is not None:
                self.clone_expires[u.id] = env.ticks + lifetime
            if u.id in self.paused_anger:
                self.anger[u.id] = env.ticks + self.paused_anger.pop(u.id)
            env._units.append(u)
        self.recalled = []

    def _active(self, env):
        return (a for a in self.areas if a["start"] <= env.ticks < a["end"])

    def _spawns(self, a, env):
        name = a["name"]
        first, gap = (4, 1.0) if name == "skeleton" else (2, 0.6)
        total = min(a["count"], first + int((env.ticks - a["start"]) / gap + 1e-8))
        for i in range(a["released"], total):
            # Replay-stable offsets within the reported spell radius. The live game
            # samples positions randomly, and this simulator uses integer tiles.
            points = []
            for dx in range(-3, 4):
                for dy in range(-3, 4):
                    x = a["x"] + dx
                    y = a["y"] + dy
                    if (
                        0 <= x < env.width
                        and 0 <= y < env.height
                        and dx * dx + dy * dy <= a["r"] ** 2
                        and (name == "bat" or (x, y) not in env._wall_hp)
                    ):
                        points.append((x, y))
            if points:
                self._spawn(env, "spell_" + name, *points[(i * 17 + env.seed) % len(points)])
        a["released"] = total

    def before_tick(self, env):
        now = env.ticks
        if self.last_apply_tick == now:
            return
        self.last_apply_tick = now
        if now == 0:
            self.wall_max.update({p: hp for p, hp in env._wall_hp.items() if p not in self.wall_max})
        for a in self._active(env):
            s = SPELLS[a["name"]]["stats"]
            if a["name"] in ("bat", "skeleton"):
                self._spawns(a, env)
            elif a["name"] == "healing":
                # [t,t+1): collect each of the 41 pulses exactly once.
                target = min(s["pulses"], math.ceil((now + 1 - a["start"]) / s["pulse_interval_s"] - 1e-8))
                pulses = target - a["pulses"]
                a["pulses"] = target
                for u in env._units:
                    if not _siege(u, env) and _near(a, u):
                        heal_per = s["total_hero_healing"] / s["pulses"] if _hero(u, env) else s["healing_per_pulse"]
                        u.hp = min(_max_hp(u, env), u.hp + pulses * heal_per)
            elif a["name"] == "angry":
                for u in env._units:
                    if _near(a, u) and not _siege(u, env):
                        self.anger[u.id] = max(self.anger.get(u.id, 0), now + s["anger_s"])
            elif a["name"] == "clone" and a["remaining"]:
                for u in sorted(env._units[:], key=lambda z: z.id):
                    if (
                        not _near(a, u)
                        or _hero(u, env)
                        or u.id in getattr(env, "_owner", {})
                        or _siege(u, env)
                        or u.unit == "spell_totem"
                    ):
                        continue
                    cost = self._housing(u, env)
                    if cost <= 0:
                        continue
                    while cost <= a["remaining"]:
                        clone = self._spawn(env, u.unit, u.x, u.y)
                        self.clone_expires[clone.id] = now + s["clone_lifetime_s"]
                        a["remaining"] -= cost
        p = SPELLS["poison"]["stats"]
        for u in getattr(env, "_defenders", []):
            if u.hp <= 0:
                continue
            stacks = sum(a["name"] == "poison" and _near(a, u) for a in self._active(env))
            exposure, until = self.poison.get(u.id, (0, 0))
            if stacks:
                exposure = (exposure if until > now else 0) + stacks
                until = now + 1 + 6
            if until > now:
                self.poison[u.id] = (exposure, until)
                mult = 0.05 if _hero(u, env) else 0.3 if u.unit == "defending_longshot" else 1.0
                u.hp = max(0, u.hp - p["max_dps"] * mult * min(1, exposure / 5))

    def after_tick(self, env):
        # Called after advancing the clock. Expired clones vanish without death effects.
        live = []
        for u in env._units:
            if u.unit == "spell_totem":
                u.hp = max(0, u.hp - SPELLS["totem"]["stats"]["health_decay_dps"])
            if u.hp > 0 and self.clone_expires.get(u.id, math.inf) > env.ticks:
                live.append(u)
        env._units[:] = live
        self.areas = [a for a in self.areas if a["end"] > env.ticks]
        live_ids = {u.id for u in live}
        for table in (self.ice, self.clone_expires, self.anger):
            for key in list(table):
                if key not in live_ids or table[key] <= env.ticks:
                    del table[key]

    def unit_effects(self, u, env):
        out = {
            "damage_mult": 1.0,
            "incoming_mult": 1.0,
            "speed_add": 0.0,
            "pass_walls": False,
            "invisible": False,
            "disabled": False,
            "prefer_defenses": False,
        }
        if _siege(u, env):
            return out
        hero = _hero(u, env)
        special = hero or env._spec[u.unit]["role"] in ("defense", "resource", "wall")
        if self.ice.get(u.id, 0) > env.ticks:
            out.update(disabled=True, incoming_mult=1 - SPELLS["ice_block"]["stats"]["damage_reduction_pct"] / 100)
        out["prefer_defenses"] = self.anger.get(u.id, 0) > env.ticks
        for a in self._active(env):
            if not _near(a, u):
                continue
            k = a["name"]
            s = SPELLS[k]["stats"]
            if k == "invisibility":
                out["invisible"] = True
            if k in ("rage", "haste", "heroic") and u.unit != "spell_totem":
                out["speed_add"] = max(
                    out["speed_add"],
                    s["speed_bonus_units"]
                    / (16 if special or (k == "heroic" and u.id in getattr(env, "_owner", {})) else 8),
                )
            if k == "rage":
                out["damage_mult"] = max(out["damage_mult"], 1 + s["bonus_damage_pct"] / (200 if hero else 100))
            if k == "jump" or (k == "heroic" and u.unit != "spell_totem"):
                out["pass_walls"] = True
            if k == "heroic" and u.unit != "spell_totem":
                out["incoming_mult"] = min(out["incoming_mult"], 1 - s["damage_reduction_pct"] / 100)
        return out

    def building_effects(self, b, env):
        d=getattr(env,"_defenses",None)
        out = {"disabled": False, "untargetable": bool(d and d.concealed(b)), "invulnerable": False, "active_fraction": 1.0}
        for a in self._active(env):
            if not _building_near(a, b):
                continue
            n = a["name"]
            if n == "overgrowth":
                out.update(disabled=True, untargetable=True, invulnerable=True)
            elif n == "invisibility":
                out["untargetable"] = True
            elif n == "freeze" and b["kind"] != "spiky_tower":
                out["disabled"] = True
            elif n in ("lightning", "totem") and b["kind"] != "spiky_tower":
                if n == "lightning" and ("storage" in b["kind"] or b["kind"] in ("town_hall", "clan_castle")):
                    continue
                out["active_fraction"] = min(out["active_fraction"], max(0, 1 - a["end"] + env.ticks))
        return out

    def defender_effects(self, u, env):
        out = {"disabled": False, "speed_mult": 1.0, "attack_rate_mult": 1.0, "invisible": False}
        if getattr(env,"_defenses",None) and env._defenses.concealed(u):out["invisible"]=True
        if self.poison.get(u.id, (0, 0))[1] > env.ticks:
            s = SPELLS["poison"]["stats"]
            out.update(
                speed_mult=1 - s["speed_reduction_pct"] / 100,
                attack_rate_mult=1 - s["attack_rate_reduction_pct"] / 100,
            )
        for a in self._active(env):
            if _near(a, u) and a["name"] == "freeze":
                out["disabled"] = True
            if _near(a, u) and a["name"] == "invisibility":
                out["invisible"] = True
        return out
