"""Deterministic, dependency-free raid simulator. Rules are approximations.

One valid action advances one simulated second. Units move on a 4-neighbour
grid with fractional speed. Structures occupy one target point and do not
block movement. Ground troops route around walls or breach a short barrier;
flyers, hogs and miners can bypass walls. Ranged fire uses Euclidean distance
and crosses walls. Firecracker Towers hit a small area; other attacks are
single-target. Special unit abilities, cone-shaped spark sprays,
trap triggers and live game physics are not simulated. Native footprints
are used for deployment and display. Movement and attacks use target points.

Within each tick troops choose targets and move or attack; defenses acquire
targets after movement. Damage and healing resolve together. New troops can
act on their deployment tick. Buildings destroyed this tick can return fire.
A field's wall cost and fixed HP are part of these rules, not official stats.
"""

from collections import defaultdict
from copy import deepcopy
from dataclasses import dataclass
from heapq import heappop, heappush
from math import isfinite
from random import Random

from .roster import ARMY_CAPACITY, SUPER_TROOPS, SUPER_TYPE_LIMIT

MAX_TICKS = 180
WALL_HP = 45.0
_WALL_MOVE_COST = 8
_FIRECRACKER_RADIUS = 1.5
_FIRECRACKER_COLLATERAL = 0.5
_PASS_WALLS = {"hog_rider", "super_hog_rider", "miner", "super_miner", "headhunter"}
_ROLES = {"any", "defense", "resource", "wall", "healer", "support"}
_DIRS = ((0, -1), (1, 0), (0, 1), (-1, 0))


def _int(value, name, lo=0, hi=None):
    if type(value) is not int or value < lo or (hi is not None and value > hi):
        raise ValueError(f"{name} must be an integer in [{lo}, {hi or 'unbounded'}]")
    return value


def _num(value, name, lo=0, positive=False):
    if (
        type(value) not in (int, float)
        or not isfinite(value)
        or value < lo
        or (positive and value == 0)
    ):
        raise ValueError(f"invalid {name}: {value!r}")
    return float(value)


def _d2(x, y, tx, ty):
    return (x - tx) * (x - tx) + (y - ty) * (y - ty)


def _kind(text):
    return text.lower().replace(" ", "_").replace("-", "_")


def _hall(kind):
    return kind.replace("_", "") in {"townhall", "hq", "townhall19", "th19"}


@dataclass
class _Unit:
    id: int
    unit: str
    x: int
    y: int
    hp: float
    credit: float = 0.0


class RaidEnv:
    """Local environment with a public board. reset() returns the initial observation.

    step({'type':'deploy','unit':slug,'count':n,'side':'N','slot':0}) deploys
    exactly n of that troop. A smaller group than the available stock is fine;
    overdraws, unknown fields, illegal actions and actions after done raise
    ValueError before any state change. step({'type':'wait'}) only ticks.
    Each call returns a detached, JSON-serializable observation. result() also
    works before completion. Unit ids start at one. Seed is only a tiebreaker.
    """

    def __init__(self, layout: dict, roster: dict, army: dict, seed=0):
        if (
            not isinstance(layout, dict)
            or not isinstance(roster, dict)
            or not isinstance(army, dict)
        ):
            raise ValueError("layout, roster and army must be dictionaries")
        if type(seed) is not int:
            raise ValueError("seed must be an integer")
        self.seed = seed
        self.width = _int(layout.get("width"), "width", 5, 128)
        self.height = _int(layout.get("height"), "height", 5, 128)
        if not isinstance(layout.get("id"), str) or not layout["id"]:
            raise ValueError("layout id must be a nonempty string")
        self.layout_id = layout["id"]
        self._spec = {}
        for name, spec in roster.items():
            if not isinstance(name, str) or not isinstance(spec, dict):
                raise ValueError("invalid roster entry")
            data = {"housing": _int(spec.get("housing"), "housing", 1)}
            for k in ("hp", "dps", "speed", "range"):
                data[k] = _num(spec.get(k), k, positive=k in {"hp", "speed"})
            if (
                spec.get("domain") not in ("ground", "air")
                or spec.get("role") not in _ROLES
            ):
                raise ValueError(f"invalid domain/role for {name}")
            data.update(domain=spec["domain"], role=spec["role"])
            self._spec[name] = data
        self._army = {}
        for name, count in army.items():
            if name not in self._spec:
                raise ValueError(f"unknown troop: {name}")
            self._army[name] = _int(count, f"count for {name}", 1)
        if (
            sum(self._spec[k]["housing"] * n for k, n in self._army.items())
            > ARMY_CAPACITY
        ):
            raise ValueError(f"army exceeds {ARMY_CAPACITY} housing")
        if len(SUPER_TROOPS.intersection(army)) > SUPER_TYPE_LIMIT:
            raise ValueError("army exceeds the distinct super troop limit")

        self._wall_cells = set()
        for pt in layout.get("walls", []):
            if not isinstance(pt, (list, tuple)) or len(pt) != 2:
                raise ValueError("wall must be an [x, y] point")
            self._wall_cells.add(self._point(*pt))
        self._initial_buildings = {}
        seen = set(self._wall_cells)
        if not isinstance(layout.get("buildings"), list) or not layout["buildings"]:
            raise ValueError("layout must have buildings")
        for b in layout["buildings"]:
            if not isinstance(b, dict):
                raise ValueError("invalid building")
            bid, kind = b.get("id"), b.get("kind")
            if not isinstance(bid, str) or not bid or bid in self._initial_buildings:
                raise ValueError("building ids must be unique nonempty strings")
            if not isinstance(kind, str) or not kind:
                raise ValueError("missing building kind")
            pos = self._point(b.get("x"), b.get("y"))
            if pos in seen:
                raise ValueError(f"overlapping building/wall at {pos}")
            footprint = b.get("footprint")
            if footprint is None:
                seen.add(pos)
            else:
                if not isinstance(footprint, (list, tuple)) or len(footprint) != 4:
                    raise ValueError("footprint requires [x, y, width, height]")
                left, top = self._point(footprint[0], footprint[1])
                width = _int(footprint[2], "footprint width", 1, self.width - left)
                height = _int(footprint[3], "footprint height", 1, self.height - top)
                cells = {
                    (x, y)
                    for x in range(left, left + width)
                    for y in range(top, top + height)
                }
                if pos not in cells or seen.intersection(cells):
                    raise ValueError(f"invalid footprint or occupied tiles for {bid}")
                seen.update(cells)
            if b.get("targets") not in ("ground", "air", "both", "none"):
                raise ValueError(f"invalid defense targets on {bid}")
            hp = _num(b.get("hp"), "building hp", positive=True)
            self._initial_buildings[bid] = {
                "id": bid,
                "kind": kind,
                "x": pos[0],
                "y": pos[1],
                "hp": hp,
                "max_hp": hp,
                "dps": _num(b.get("dps"), "building dps"),
                "range": _num(b.get("range"), "building range"),
                "targets": b["targets"],
            }
            if footprint is not None:
                self._initial_buildings[bid]["footprint"] = tuple(footprint)
                for field in ("source_type", "combat_profile"):
                    if field in b:
                        self._initial_buildings[bid][field] = b[field]
            if _kind(kind) == "firecracker_tower":
                self._initial_buildings[bid].update(
                    splash_radius=_FIRECRACKER_RADIUS,
                    splash_fraction=_FIRECRACKER_COLLATERAL,
                )
        halls = [
            b["id"] for b in self._initial_buildings.values() if _hall(_kind(b["kind"]))
        ]
        if len(halls) != 1:
            raise ValueError("layout must contain exactly one town_hall")
        self._hall_id = halls[0]
        self._zones = {}
        for side in ("N", "E", "S", "W"):
            if side in ("N", "S"):
                line = [
                    (x, 0 if side == "N" else self.height - 1)
                    for x in range(self.width)
                ]
            else:
                line = [
                    (self.width - 1 if side == "E" else 0, y)
                    for y in range(self.height)
                ]
            legal = [(i, pt) for i, pt in enumerate(line) if pt not in seen]
            if not legal:
                raise ValueError(f"no free deployment tile on {side}")
            indexes = [
                min(len(line) - 1, (2 * s + 1) * len(line) // 10) for s in range(5)
            ]
            if len(legal) >= len(indexes) and any(
                "footprint" in b for b in self._initial_buildings.values()
            ):
                # Select distinct slots in order, minimizing total displacement
                # from the five nominal entry points along this edge.
                best = [(0, ())] + [None] * len(indexes)
                for i, _pt in legal:
                    for k in range(len(indexes), 0, -1):
                        prev = best[k - 1]
                        if prev is not None:
                            candidate = (
                                prev[0] + abs(indexes[k - 1] - i),
                                prev[1] + (i,),
                            )
                            if best[k] is None or candidate < best[k]:
                                best[k] = candidate
                self._zones[side] = [line[i] for i in best[-1][1]]
            else:
                self._zones[side] = [
                    min(legal, key=lambda p: (abs(p[0] - i), p[0]))[1] for i in indexes
                ]
        self.reset()

    def _point(self, x, y):
        return _int(x, "x", 0, self.width - 1), _int(y, "y", 0, self.height - 1)

    def reset(self, seed=None):
        if seed is not None:
            if type(seed) is not int:
                raise ValueError("seed must be an integer")
            self.seed = seed
        rng = Random(self.seed)
        bids = sorted(self._initial_buildings)
        rng.shuffle(bids)
        self._rank = {bid: i for i, bid in enumerate(bids)}
        self._dirs = list(_DIRS)
        rng.shuffle(self._dirs)
        self._remaining = self._army.copy()
        self._buildings = deepcopy(self._initial_buildings)
        self._wall_hp = dict.fromkeys(self._wall_cells, WALL_HP)
        self._units = []
        self._next_id = 1
        self._fields = {}
        self.ticks = 0
        self.done = not self._army
        return self.observe()

    def _adjacent(self, x, y):
        for dx, dy in self._dirs:
            nx, ny = x + dx, y + dy
            if 0 <= nx < self.width and 0 <= ny < self.height:
                yield nx, ny

    def _next_cell(self, u, dest, ignore_walls):
        """Follow a weighted shortest path, updated whenever a wall is breached."""
        if (u.x, u.y) == dest:
            return dest
        adjacent = self._adjacent(u.x, u.y)
        if ignore_walls or not self._wall_hp:
            return min(adjacent, key=lambda p: _d2(*p, *dest))
        flat = self._fields.get(dest)
        if flat is None:
            # Reverse distances: the price of the forward move is the cost of
            # entering its destination. A field is shared by all troops.
            flat = {dest: 0}
            queue = [(0, dest)]
            while queue:
                d, pt = heappop(queue)
                if d != flat[pt]:
                    continue
                nd = d + (_WALL_MOVE_COST if pt in self._wall_hp else 1)
                for pre in self._adjacent(*pt):
                    if nd < flat.get(pre, 10**9):
                        flat[pre] = nd
                        heappush(queue, (nd, pre))
            self._fields[dest] = flat
        return min(
            adjacent,
            key=lambda pt: flat[pt] + (_WALL_MOVE_COST if pt in self._wall_hp else 1),
        )

    def _target(self, u, role, alive):
        if role == "defense":
            pool = [b for b in alive if b["dps"] > 0 and b["targets"] != "none"]
        elif role == "resource":
            pool = [
                b
                for b in alive
                if any(
                    word in _kind(b["kind"])
                    for word in ("storage", "collector", "mine", "drill", "resource")
                )
            ]
        else:
            pool = alive
        b = min(
            pool or alive,
            key=lambda b: (_d2(u.x, u.y, b["x"], b["y"]), self._rank[b["id"]]),
        )
        return b

    def _move(self, u, dest, reach2, ignore, spec, wall_damage):
        # Do not bank whole movement points while standing or attacking.
        u.credit = round(u.credit + spec["speed"], 9)
        steps = int(u.credit)
        u.credit -= steps
        for _ in range(steps):
            if _d2(u.x, u.y, *dest) <= reach2:
                break
            p = self._next_cell(u, dest, ignore)
            if not ignore and p in self._wall_hp:
                if spec["role"] != "healer":
                    wall_damage[p] += spec["dps"] * (3 if u.unit == "root_rider" else 1)
                break
            u.x, u.y = p

    def _advance(self):
        alive = [b for b in self._buildings.values() if b["hp"] > 0]
        hurt_b, hurt_w, hurt_u, heal = (defaultdict(float) for _ in range(4))
        consumed = set()
        # Healing chooses allies by injury, then distance, then id. A healthy ally
        # gives the healer a deterministic escort target before damage begins.
        for u in self._units:
            spec = self._spec[u.unit]
            role, reach2 = spec["role"], spec["range"] ** 2
            ignore = spec["domain"] == "air" or u.unit in _PASS_WALLS
            if role == "healer":
                allies = [
                    other
                    for other in self._units
                    if other.id != u.id
                    and self._spec[other.unit]["role"] != "healer"
                    and self._spec[other.unit]["domain"] == "ground"
                ]
                if not allies:
                    continue
                injured = [v for v in allies if v.hp < self._spec[v.unit]["hp"]]
                v = min(
                    injured or allies, key=lambda v: (_d2(u.x, u.y, v.x, v.y), v.id)
                )
                if _d2(u.x, u.y, v.x, v.y) <= reach2:
                    heal[v.id] += spec["dps"]
                else:
                    self._move(u, (v.x, v.y), reach2, ignore, spec, hurt_w)
                continue
            if role == "wall" and self._wall_hp:
                wall = min(self._wall_hp, key=lambda pt: (_d2(u.x, u.y, *pt), pt))
                d2 = _d2(u.x, u.y, *wall)
                if d2 <= max(1, reach2):
                    hurt_w[wall] += spec["dps"] * 8
                    consumed.add(u.id)
                else:
                    self._move(u, wall, max(1, reach2), False, spec, hurt_w)
                continue
            b = self._target(u, role, alive)
            dest = b["x"], b["y"]
            if _d2(u.x, u.y, *dest) <= reach2:
                hurt_b[b["id"]] += spec["dps"]
            else:
                self._move(u, dest, reach2, ignore, spec, hurt_w)
        for b in alive:
            if not b["dps"] or b["targets"] == "none":
                continue
            targets = [
                u
                for u in self._units
                if u.id not in consumed
                and b["targets"] in ("both", self._spec[u.unit]["domain"])
                and _d2(b["x"], b["y"], u.x, u.y) <= b["range"] ** 2
            ]
            if targets:
                v = min(targets, key=lambda u: (_d2(b["x"], b["y"], u.x, u.y), u.id))
                hurt_u[v.id] += b["dps"]
                if "splash_radius" in b:
                    for other in self._units:
                        if (
                            other.id != v.id
                            and other.id not in consumed
                            and b["targets"]
                            in ("both", self._spec[other.unit]["domain"])
                            and _d2(v.x, v.y, other.x, other.y)
                            <= b["splash_radius"] ** 2
                        ):
                            hurt_u[other.id] += b["dps"] * b["splash_fraction"]
        for bid, dmg in hurt_b.items():
            self._buildings[bid]["hp"] = max(
                0.0, round(self._buildings[bid]["hp"] - dmg, 8)
            )
        for pt, dmg in hurt_w.items():
            self._wall_hp[pt] = max(0.0, round(self._wall_hp[pt] - dmg, 8))
            if self._wall_hp[pt] == 0:
                del self._wall_hp[pt]
                self._fields.clear()
        for u in self._units:
            u.hp = min(
                self._spec[u.unit]["hp"], round(u.hp - hurt_u[u.id] + heal[u.id], 8)
            )
        self._units = [u for u in self._units if u.id not in consumed and u.hp > 0]
        self.ticks += 1
        self.done = (
            self.ticks >= MAX_TICKS
            or not any(b["hp"] > 0 for b in alive)
            or (not self._units and not any(self._remaining.values()))
        )

    def step(self, action):
        if self.done:
            raise ValueError("episode is already done")
        if not isinstance(action, dict):
            raise ValueError("action must be an object")
        kind = action.get("type")
        if kind == "deploy":
            if set(action) != {"type", "unit", "count", "side", "slot"}:
                raise ValueError("deploy takes exactly type, unit, count, side, slot")
            name, side = action["unit"], action["side"]
            if not isinstance(name, str) or name not in self._remaining:
                raise ValueError("unknown or unavailable troop")
            if not isinstance(side, str) or side not in self._zones:
                raise ValueError("side must be N, E, S or W")
            slot = _int(action["slot"], "slot", 0, 4)
            count = _int(action["count"], "count", 1)
            if count > self._remaining[name]:
                raise ValueError("deployment exceeds remaining troops")
            x, y = self._zones[side][slot]
            for _ in range(count):
                self._units.append(
                    _Unit(self._next_id, name, x, y, self._spec[name]["hp"])
                )
                self._next_id += 1
            self._remaining[name] -= count
        elif kind != "wait" or set(action) != {"type"}:
            raise ValueError("unknown action or unexpected fields")
        self._advance()
        return self.observe()

    def result(self):
        destroyed = sum(b["hp"] == 0 for b in self._buildings.values())
        n = len(self._buildings)
        stars = (
            int(self._buildings[self._hall_id]["hp"] == 0)
            + int(2 * destroyed >= n)
            + int(destroyed == n)
        )
        return {
            "stars": stars,
            "destruction_pct": round(100 * destroyed / n, 3),
            "destroyed": destroyed,
            "total_buildings": n,
            "done": self.done,
            "ticks": self.ticks,
        }

    def observe(self):
        return dict(
            id=self.layout_id,
            width=self.width,
            height=self.height,
            buildings=[
                dict(b, footprint=list(b["footprint"]))
                if "footprint" in b
                else b.copy()
                for b in self._buildings.values()
            ],
            walls=[list(pt) for pt in sorted(self._wall_hp)],
            wall_health=[[p[0], p[1], v] for p, v in sorted(self._wall_hp.items())],
            remaining=self._remaining.copy(),
            units=[
                {
                    "id": u.id,
                    "unit": u.unit,
                    "x": u.x,
                    "y": u.y,
                    "hp": u.hp,
                    "movement_credit": u.credit,
                }
                for u in self._units
            ],
            zones={s: [list(pt) for pt in pts] for s, pts in self._zones.items()},
            max_ticks=MAX_TICKS,
            **self.result(),
        )
