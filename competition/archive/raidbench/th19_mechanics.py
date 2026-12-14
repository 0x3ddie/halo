"""TH19 combat helpers. Geometry and timing assumptions are listed in FIDELITY.md."""

import math
from random import Random
from .strategy_companions import _building_gap
from .strategy_rules import dist_to_building, heroes


def center(v):
    if isinstance(v, dict):
        x, y, w, h = v.get("footprint", (v["x"], v["y"], 1, 1))
        return x + (w - 1) / 2, y + (h - 1) / 2
    return v.x, v.y


def gap(a, b):
    if isinstance(a, dict):
        return _building_gap(a, b) if isinstance(b, dict) else dist_to_building(b, a)
    return dist_to_building(a, b) if isinstance(b, dict) else math.dist(center(a), center(b))


def push(env, u, origin, tiles):
    x, y = center(origin)
    d = max(1, math.hypot(u.x - x, u.y - y))
    u.x = max(0, min(env.width - 1, round(u.x + tiles * (u.x - x) / d)))
    u.y = max(0, min(env.height - 1, round(u.y + tiles * (u.y - y) / d)))
    env._charge.pop(u.id, None)
    env._abilities.reset_lock(u)


def along(origin, target, other):
    x, y = center(origin)
    dx, dy = target.x - x, target.y - y
    r = max(1, math.hypot(dx, dy))
    a, b = other.x - x, other.y - y
    return (a * dx + b * dy) / r, abs(a * dy - b * dx) / r, r


class TH19Combat:
    def _wake(self, living):
        ruined = self.result()["destruction_pct"] >= 51 if self._hidden else False
        for b in self._buildings.values():
            if b["hp"] <= 0:
                continue
            if b["id"] in self._hidden and (ruined or any(math.dist(center(b), center(u)) <= 6 for u in living)):
                self._hidden.remove(b["id"])
            if (
                b["kind"] == "spiky_tower"
                and b["id"] not in self._spikes
                and any(math.dist(center(b), center(u)) <= 11 for u in living)
            ):
                self._spikes[b["id"]] = self.ticks + 1
        for p in self._trap_layout.get("placements", []):
            if p.get("source_type") != "hero-banner":
                continue
            b = p["source"]
            name = str(b.get("mode", "")).replace("-", "_")
            pos = b["x"], b["y"]
            if (
                name in heroes()
                and pos not in self._banner_out
                and any(math.dist(pos, center(u)) <= 9 for u in living)
            ):
                hero = self._enemy(name, b)
                self._hero_home[hero.id] = pos
                self._banner_out.add(pos)

    def _strike_structure(self, u, b, hit):
        actual = self._ability_hit(b["id"], hit)
        if actual and b["hp"] > 0 and self._spikes.get(b["id"], math.inf) <= self.ticks:
            self._hurt(u, self._spec[u.unit]["hp"] * 0.09 * self._spell_runtime.unit_effects(u, self)["incoming_mult"])

    def _combatants(self, defending):
        if defending:
            return [u for u in self._units if u.hp > 0]
        return [b for b in self._buildings.values() if b["hp"] > 0 and b["id"] not in self._hidden] + [
            v for v in self._defenders if v.hp > 0
        ]

    def _secondary(self, u, target, hit, defending=False):
        def deal(v, damage):
            if isinstance(v, dict):
                self._strike_structure(u, v, damage)
            elif defending:
                self._hurt(v, damage * self._spell_runtime.unit_effects(v, self)["incoming_mult"])
            else:
                self._hurt(v, damage)

        if u.unit not in (
            "electro_dragon",
            "dragon",
            "super_dragon",
            "defending_longshot",
            "defending_smasher",
            "defending_logger",
        ):
            return
        if u.unit == "electro_dragon":
            key = ("defender", u.id) if defending else u.id
            at = self._last_release.get(key, self.ticks)
            self._arc(at + 0.128, u, target, hit, defending, [target])
            return
        pool = [v for v in self._combatants(defending) if v is not target]
        if u.unit == "defending_logger":
            for v in [target, *pool]:
                length, width, dist = along(u, target, v)
                if v is target or (0 <= length <= dist + 5 and width <= 1):
                    if v is not target:
                        deal(v, hit)
            for v in [*pool, target]:
                length, width, dist = along(u, target, v)
                if v is target or (0 <= length <= dist + 5 and width <= 1):
                    push(self, v, u, 1)
            return
        radius = {"dragon": 0.3, "super_dragon": 1, "defending_longshot": 1, "defending_smasher": 2.5}[u.unit]
        # Flame impacts are measured from the near edge, not every side of a building.
        x, y = center(target)
        if isinstance(target, dict):
            left, top, w, h = target.get("footprint", (x, y, 1, 1))
            x, y = max(left, min(u.x, left + w - 1)), max(top, min(u.y, top + h - 1))
        victims = []
        for v in pool:
            if isinstance(v, dict):
                left, top, w, h = v.get("footprint", (v["x"], v["y"], 1, 1))
                d = math.hypot(max(0, left - x, x - left - w + 1), max(0, top - y, y - top - h + 1))
            else:
                d = math.hypot(v.x - x, v.y - y)
            if d <= radius:
                victims.append(v)
        if defending:
            victims = [v for v in self._squads.splash_targets([target, *victims]) if v is not target]
        for v in victims:
            deal(v, hit)

    def _in_chain_range(self, origin, v):
        return gap(origin, v) <= (1 if isinstance(origin, dict) and isinstance(v, dict) else 3)

    def _arc(self, at, u, origin, hit, defending, seen):
        if len(seen) >= 5:
            return
        if at >= self.ticks + 1:
            self._arcs.append((at, u, origin, hit, defending, seen))
            return

        def rank(v):
            hp = v["max_hp"] if isinstance(v, dict) else self._spec[v.unit]["hp"]
            return math.dist(center(origin), center(v)), -hp, str(v["id"] if isinstance(v, dict) else v.id)

        opts = [
            v
            for v in self._combatants(defending)
            if all(v is not prev for prev in seen) and self._in_chain_range(origin, v)
        ]
        if not opts:
            return
        nxt = min(opts, key=rank)
        hit *= 0.8
        if isinstance(nxt, dict):
            self._strike_structure(u, nxt, hit)
        elif defending:
            self._hurt(nxt, hit * self._spell_runtime.unit_effects(nxt, self)["incoming_mult"])
        else:
            self._hurt(nxt, hit)
        self._arc(at + 0.128, u, nxt, hit, defending, seen + [nxt])

    def _death_lightning(self, u, defending=False):
        damage, count = map(float, self.profile(u.unit)["wiki_level_stats"]["Damage when destroyed"].split(" x"))
        rng = Random(f"death/{self.seed}/{u.id}")
        for i in range(int(count)):
            angle = rng.random() * math.tau
            r = 2.5 * math.sqrt(rng.random())
            self._bolts.append(
                (self.ticks + 1.1 + 0.4 * i, u.x + r * math.cos(angle), u.y + r * math.sin(angle), damage, defending)
            )

    def _resolve_lightning(self):
        todo, self._arcs = self._arcs, []
        for arc in sorted(todo, key=lambda a: a[0]):
            self._arc(*arc)
        todo, self._bolts = self._bolts, []
        for at, x, y, damage, defending in sorted(todo):
            if at >= self.ticks + 1:
                self._bolts.append((at, x, y, damage, defending))
                continue
            for v in self._combatants(defending):
                if isinstance(v, dict):
                    l, t, w, h = v.get("footprint", (v["x"], v["y"], 1, 1))
                    if math.hypot(max(0, l - 0.5 - x, x - l - w + 0.5), max(0, t - 0.5 - y, y - t - h + 0.5)) <= 2:
                        self._ability_hit(v["id"], damage)
                elif math.hypot(v.x - x, v.y - y) <= 2:
                    self._hurt(
                        v, damage * (self._spell_runtime.unit_effects(v, self)["incoming_mult"] if defending else 1)
                    )

    def _ready_dragon(self, u, target, key):
        # The attack interval and first-hit assumption are separate from the decision clock.
        if u.unit != "electro_dragon":
            return
        if self._charge.get(u.id) != target:
            self._charge[u.id] = target
            # A retarget cancels unfinished windup, keeping only post-shot recovery.
            last = self._last_release.get(key, -math.inf)
            self._ready[key] = max(last + 3.5, self.ticks + self.dragon_windup)

    def _sparks(self, b, primary, mult):
        for v in self._units:
            if v.hp <= 0 or v is primary:
                continue
            length, width, dist = along(b, primary, v)
            behind = length - dist
            if 0 < behind <= 5 and width <= behind * 0.57735 and math.dist(center(primary), center(v)) > 1:
                self._hurt(
                    v, (385 - 185 * behind / 5) * mult * self._spell_runtime.unit_effects(v, self)["incoming_mult"]
                )
