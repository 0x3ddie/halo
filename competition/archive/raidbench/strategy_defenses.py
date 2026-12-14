"""Published-base defensive spell towers, Battle Builders and directional targeting."""

import math
from collections import defaultdict

from .strategy_rules import BUILDINGS

# Goofy Goblins' persisted angles and cone previews use map-space x right, y down.
CONE = {"air_sweeper": 105, "firespitter": 150}
RAGE = {"trigger_tiles": 9, "dwell_s": 1.2, "radius_tiles": 5, "duration_s": 18, "multiplier": 1.6, "recharge_s": 70}
REPAIR = {"radius_tiles": 7, "interval_s": 0.75, "speed_tiles_s": 20 / 8, "additional": [1.0, 1.0, 0.9, 0.9, 0.7]}
DEFENSE_CAPABILITIES = {
    "spell_tower": "Recorded Central CC towers use the editor's default Rage. Trigger within 9 tiles for 1.2s; 5-tile aura gives 1.6x direct damage for 18s. 70s recharge. A loaded tower also casts when destroyed. Buffs do not stack. Poison and Invisibility use approximated launch timing. Earthquake towers and defending-unit movement speed boosts are omitted.",
    "builder_s_hut": "Weaponized level-9 huts send a separate Battle Builder to repair within 7 tiles. Each hit restores 75 HP every 0.75s. Builders do not rebuild destroyed structures or walls and retire if their hut falls. Only up to five repair contributions follow the wiki stacking table. Builder travel and spell effects use the grid approximation.",
    "air_sweeper": "Targets only inside the published directional sector (105° editor preview). The original footprint/facing is preserved. Gust splash width and displacement remain approximate.",
    "firespitter": "Targets only inside its 150° sector, with the provided 90° rotations. Projectile spread and piercing are approximations.",
}


def _geometry(b):
    x, y, w, h = b.get("footprint", (b["x"], b["y"], 1, 1))
    return x + (w - 1) / 2, y + (h - 1) / 2, w, h


def _distance_to_footprint(x, y, b):
    cx, cy, w, h = _geometry(b)
    return math.hypot(max(abs(x - cx) - w / 2, 0), max(abs(y - cy) - h / 2, 0))


def _closest_point(x, y, b):
    cx, cy, w, h = _geometry(b)
    return min(max(x, cx - w / 2), cx + w / 2), min(max(y, cy - h / 2), cy + h / 2)


class DefenseState:
    def __init__(self, env, layout):
        self.env = env
        placements = {v["source_index"]: v["source"] for v in layout.get("placements", []) if "source_index" in v}
        self.facing = {}
        self.towers = {}
        self.builders = {}
        self.areas = []
        self.smasher_aura = None
        self.poison = []
        self.invis = []
        self.exposure = {}
        self.damaged = set()
        self.unsupported = {}
        for b in layout["buildings"]:
            src = placements.get(b.get("source_index"), {})
            k = b["kind"]
            bid = b["id"]
            if k in CONE:
                # A missing facing in both published and generated layouts uses the editor default.
                self.facing[bid] = float(src.get("facing", b.get("facing", -90))) % 360
            if k == "spell_tower":
                mode = src.get("mode", b.get("mode")) or "rage"
                if mode not in ("rage", "poison", "invisibility"):
                    self.unsupported[bid] = mode
                    continue
                self.towers[bid] = {"mode": mode, "cooldown": 0.0, "since": {}, "destroyed": False}
            if k == "builder_s_hut":
                x, y, _, _ = _geometry(b)
                self.builders[bid] = {"x": x, "y": y, "target": None}

    def in_facing(self, b, u):
        if b["kind"] not in CONE:
            return True
        x, y, _, _ = _geometry(b)
        dx = u.x - x
        dy = u.y - y
        if dx == 0 and dy == 0:
            return True
        angle = math.degrees(math.atan2(dy, dx))
        delta = (angle - self.facing[b["id"]] + 180) % 360 - 180
        return abs(delta) <= CONE[b["kind"]] / 2 + 1e-8

    def _cast(self, b, state):
        x, y, _, _ = _geometry(b)
        mode = state["mode"]
        if mode == "poison":
            target = next((v for v in self.env._units if v.hp > 0 and v.id in state["since"]), None)
            if target:
                x, y = target.x, target.y
            self.poison.append((x, y, self.env.ticks + 12))
        elif mode == "invisibility":
            self.invis.append((x, y, self.env.ticks + 4.5))
        else:
            self.areas.append((x, y, self.env.ticks + RAGE["duration_s"]))
        state["cooldown"] = 50 if mode == "invisibility" else float(RAGE["recharge_s"])
        state["since"].clear()

    def _spells(self):
        e = self.env
        t = e.ticks
        self.areas[:] = [a for a in self.areas if a[2] > t]
        for bid, s in self.towers.items():
            b = e._buildings[bid]
            if b["hp"] <= 0:
                if not s["destroyed"] and s["cooldown"] <= 0:
                    self._cast(b, s)
                s["destroyed"] = True
                continue
            if e._spell_runtime.building_effects(b, e).get("disabled") or e._freeze_until.get(bid, 0) > t:
                s["since"].clear()
                continue
            if s["cooldown"] > 0:
                s["cooldown"] -= 1
                if s["cooldown"] > 0:
                    continue
            x, y, _, _ = _geometry(b)
            if s["mode"] == "invisibility":
                if any(_distance_to_footprint(x, y, e._buildings[key]) <= 4.5 for key in self.damaged):
                    self._cast(b, s)
                continue
            ids = {
                u.id
                for u in e._units
                if u.hp > 0
                and math.hypot(x - u.x, y - u.y) <= RAGE["trigger_tiles"]
                and not e._spell_runtime.unit_effects(u, e).get("invisible")
                and not e._abilities.is_hidden(u, t)
                and not e._companions.hidden(u)
            }
            s["since"] = {uid: s["since"].get(uid, t) for uid in ids}
            if any(t - start >= RAGE["dwell_s"] for start in s["since"].values()):
                self._cast(b, s)

    def damage_multiplier(self, actor):
        """Cover ordinary defensive attacks and CC units within a Rage aura (nonstacking)."""
        if isinstance(actor, dict):
            in_range = any(_distance_to_footprint(x, y, actor) <= RAGE["radius_tiles"] for x, y, _ in self.areas)
        else:
            in_range = any(math.hypot(x - actor.x, y - actor.y) <= RAGE["radius_tiles"] for x, y, _ in self.areas)
        if self.smasher_aura:
            x, y = self.smasher_aura
            in_range |= (
                _distance_to_footprint(x, y, actor)
                if isinstance(actor, dict)
                else math.hypot(x - actor.x, y - actor.y)
            ) <= 6
        return RAGE["multiplier"] if in_range else 1.0

    def _repairs(self):
        e = self.env
        if not self.builders:
            return
        candidates = [
            b
            for b in e._buildings.values()
            if 0 < b["hp"] < b["max_hp"] and not e._spell_runtime.building_effects(b, e).get("untargetable")
        ]
        by_id = {b["id"]: b for b in candidates}
        assigned = defaultdict(list)
        for bid, state in self.builders.items():
            hut = e._buildings[bid]
            if hut["hp"] <= 0:
                state["target"] = None
                continue
            if e._freeze_until.get(bid, 0) > e.ticks or e._spell_runtime.building_effects(hut, e).get("disabled"):
                continue
            # Lock the current target until it is full, destroyed or becomes hidden.
            target = by_id.get(state["target"])
            hx, hy, _, _ = _geometry(hut)
            if target is None:
                options = [b for b in candidates if _distance_to_footprint(hx, hy, b) <= REPAIR["radius_tiles"]]
                target = min(
                    options,
                    key=lambda b: (_distance_to_footprint(state["x"], state["y"], b), e._rank[b["id"]]),
                    default=None,
                )
            state["target"] = target["id"] if target else None
            goal = target or hut
            px, py = state["x"], state["y"]
            tx, ty = _closest_point(px, py, goal)
            d = math.hypot(tx - px, ty - py)
            if d > 1e-9:
                fraction = min(1, REPAIR["speed_tiles_s"] / d)
                state["x"] += (tx - px) * fraction
                state["y"] += (ty - py) * fraction
                if fraction < 1:
                    continue
                # Crossing the map takes time. Do not also award a full attack interval on arrival.
                continue
            if target:
                assigned[target["id"]].append(bid)
        for target_id, builders in assigned.items():
            target = e._buildings[target_id]
            for i, bid in enumerate(sorted(builders, key=e._rank.get)):
                if i >= len(REPAIR["additional"]):
                    break
                n = e._shots(("repair", bid), REPAIR["interval_s"])
                hit = float(BUILDINGS["builder_s_hut"]["counts"]["Repair per Hit"])
                target["hp"] = min(target["max_hp"], target["hp"] + n * hit * REPAIR["additional"][i])

    def concealed(self, actor):
        for x, y, end in self.invis:
            if (
                end > self.env.ticks
                and (
                    _distance_to_footprint(x, y, actor)
                    if isinstance(actor, dict)
                    else math.hypot(actor.x - x, actor.y - y)
                )
                <= 4.5
            ):
                return True
        return False

    def poisoned(self, u):
        return any(t > self.env.ticks and math.hypot(x - u.x, y - u.y) <= 5 for x, y, t in self.poison)

    def begin_tick(self):
        self.invis = [a for a in self.invis if a[2] > self.env.ticks]
        self.poison = [a for a in self.poison if a[2] > self.env.ticks]
        self._spells()
        self.damaged.clear()
        self.exposure = {u.id: self.exposure.get(u.id, 0) + 1 for u in self.env._units if self.poisoned(u)}
        for u in self.env._units:
            if u.id in self.exposure:
                self.env._hurt(
                    u,
                    min(60, self.exposure[u.id] * 12)
                    * self.env._spell_runtime.unit_effects(u, self.env)["incoming_mult"],
                )
        self._repairs()

    def observe(self):
        return {
            "poison_areas": list(map(list, self.poison)),
            "invisibility_areas": list(map(list, self.invis)),
            "smasher_aura": list(self.smasher_aura) if self.smasher_aura else None,
            "rage_areas": [{"x": x, "y": y, "radius": RAGE["radius_tiles"], "end": t} for x, y, t in self.areas],
            "facings": dict(self.facing),
            "builders": {
                bid: dict(state)
                for bid, state in self.builders.items()
                if self.env._buildings.get(bid, {}).get("hp", 0) > 0
            },
            "unsupported_spell_tower_modes": dict(self.unsupported),
        }
