"""TH19 trap state for the strategic benchmark. Undiscovered placements stay private."""

import json
from math import ceil
from pathlib import Path

from .goofy_layout import FOOTPRINTS

TRAP_RULES = json.loads((Path(__file__).with_name("data") / "trap_combat.json").read_text())
TRAP_SUMMONS = {
    "trap_skeleton_" + domain: {
        **TRAP_RULES["skeleton_trap"]["summon_stats"],
        "level": 2,
        "domain": domain,
        "target_domains": [domain],
        "targets": domain,
        "housing": 0,
        "damage_mode": "direct",
        "preferred_target": "Any",
        "source_url": TRAP_RULES["skeleton_trap"]["source_url"],
    }
    for domain in ("ground", "air")
}
# These actors can take splash after someone else trips the trap.
_NO_TRIGGER = {"skeleton", "bat", "spell_skeleton", "spell_bat", "trap_skeleton_ground", "trap_skeleton_air"}


# This is a synthetic inventory for procedural split families, not a published base.
# Place large footprints first; a small map may legitimately have fewer slots.
_SYNTHETIC_COUNTS = {
    "giga_bomb": 1,
    "giant_bomb": 4,
    "bomb": 4,
    "air_bomb": 4,
    "seeking_air_mine": 5,
    "spring_trap": 5,
    "skeleton_trap": 2,
    "tornado_trap": 1,
}


def generated_traps(width, height, occupied, rng):
    """Generate reproducible private placements only when a synthetic map requests them."""
    used = {tuple(p) for p in occupied}
    slots = []
    for kind, count in _SYNTHETIC_COUNTS.items():
        name = kind.replace("_", "-")
        size = FOOTPRINTS[name]
        candidates = [(x, y) for y in range(1, height - size) for x in range(1, width - size)]
        rng.shuffle(candidates)
        placed = 0
        for x, y in candidates:
            cells = {(x + dx, y + dy) for dx in range(size) for dy in range(size)}
            if not cells.isdisjoint(used):
                continue
            mode = {"mode": rng.choice(("ground", "air"))} if kind == "skeleton_trap" else {}
            slots.append({"source_type": name, "category": "trap", "footprint": [x, y, size, size], "source": mode})
            used.update(cells)
            placed += 1
            if placed == count:
                break
    return slots


class TrapState:
    def __init__(self, layout):
        self._slots = []
        self.ejected = set()
        for p in layout.get("placements", []):
            if p.get("category") != "trap":
                continue
            k = p["source_type"].replace("-", "_")
            if k not in TRAP_RULES:
                continue
            x, y, w, h = p["footprint"]
            self._slots.append(
                {
                    "kind": k,
                    "x": x + (w - 1) / 2,
                    "y": y + (h - 1) / 2,
                    "mode": p.get("source", {}).get("mode") or "ground",
                    "phase": "armed",
                    "tick": None,
                    "resolve": None,
                    "target": None,
                    "age": 0,
                }
            )

    def revealed(self):
        """Only the Giga Bomb and already triggered traps disclose positions to model and replay."""
        return [
            {
                "kind": s["kind"],
                "x": s["x"],
                "y": s["y"],
                "status": s["phase"],
                "triggered_at": s["tick"],
                **({"mode": s["mode"]} if s["kind"] == "skeleton_trap" else {}),
            }
            for s in self._slots
            if s["phase"] != "armed" or TRAP_RULES[s["kind"]]["visible_on_scout"]
        ]

    @staticmethod
    def _housing(env, u):
        p = env.profile(u.unit)
        return p.get("housing") or 0

    def _eligible(self, env, s, candidates, domain):
        k = s["kind"]
        pool = []
        for u in candidates:
            p = env.profile(u.unit)
            if u.hp <= 0 or u.unit in _NO_TRIGGER or (domain != "both" and p["domain"] != domain):
                continue
            if (
                k == "seeking_air_mine"
                and self._housing(env, u) < 5
                and p.get("group") not in ("heroes", "pets", "sieges")
            ):
                continue
            if (u.x - s["x"]) ** 2 + (u.y - s["y"]) ** 2 <= TRAP_RULES[k]["trigger_radius"] ** 2:
                pool.append(u)
        return pool

    @staticmethod
    def _area(env, candidates, x, y, domain, radius):
        valid = [
            u
            for u in candidates
            if u.hp > 0
            and (domain == "both" or env.profile(u.unit)["domain"] == domain)
            and (u.x - x) ** 2 + (u.y - y) ** 2 <= radius**2
        ]
        return sorted(valid, key=lambda u: ((u.x - x) ** 2 + (u.y - y) ** 2, u.id))

    def tick(self, env):
        now = env.ticks
        candidates = list(env._units)
        squads = getattr(env, "_squads", None)

        def hit(u, dmg):
            env._hurt(
                u,
                dmg
                * (squads.trap_factor(u) if squads else 1)
                * env._spell_runtime.unit_effects(u, env).get("incoming_mult", 1),
            )

        for s in self._slots:
            if s["phase"] == "spent":
                continue
            k = s["kind"]
            r = TRAP_RULES[k]
            domain = s["mode"] if r["domain"] == "configured" else r["domain"]
            if s["phase"] == "armed":
                pool = self._eligible(env, s, candidates, domain)
                if not pool:
                    continue
                if k == "giga_bomb" and sum(self._housing(env, u) for u in pool) < 18:
                    continue
                if k == "spring_trap":
                    selected = min(
                        pool, key=lambda u: (-self._housing(env, u), (u.x - s["x"]) ** 2 + (u.y - s["y"]) ** 2, u.id)
                    )
                else:
                    selected = min(pool, key=lambda u: ((u.x - s["x"]) ** 2 + (u.y - s["y"]) ** 2, u.id))
                s.update(phase="triggered", tick=now, resolve=now + ceil(r["delay_seconds"]), target=selected)
            if now < s["resolve"]:
                continue
            target = s["target"]
            s["phase"] = "spent"
            if k == "skeleton_trap":
                anchor = {"x": round(s["x"]), "y": round(s["y"])}
                for _ in range(6):
                    env._enemy("trap_skeleton_" + domain, anchor)
            elif k == "spring_trap":
                if target.hp <= 0:
                    continue
                special = env.profile(target.unit).get("group") in ("heroes", "pets", "sieges")
                if not special and self._housing(env, target) <= 18:
                    # A spring ejection bypasses hitpoint reduction and cannot trigger
                    # death summons. The attacker can still be shielded against damage.
                    target.hp = 0
                    self.ejected.add(target.id)
                else:
                    hit(target, r["damage"] * (0.5 if special else 1))
            elif r["effect"] == "single":
                if target.hp > 0:
                    hit(target, r["damage"])
            else:
                x, y = (target.x, target.y) if r["effect"] == "tracking_splash" else (s["x"], s["y"])
                victims = self._area(env, candidates, x, y, domain, r["damage_radius"])
                damage = r["damage"]
                if k == "tornado_trap":
                    damage /= 7
                    s["age"] += 1
                    if s["age"] < 7:
                        s.update(phase="active", resolve=now + 1)
                for u in squads.splash_targets(victims) if squads else victims:
                    hit(u, damage)
