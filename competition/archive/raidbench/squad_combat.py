"""Max-level Home Village squads and per-deployment ability state for TH19."""

import json
from collections import Counter
from pathlib import Path

from .combat_catalog import TROOP_COMBAT
from .roster import ARMY_CAPACITY, SUPER_TROOPS, SUPER_TYPE_LIMIT

SQUAD_COMBAT = json.loads((Path(__file__).with_name("data") / "squad_combat.json").read_text())


def expand_squad(name):
    """Separate the fixed deployment into individual actors at the player's lab levels."""
    if not isinstance(name, str) or name not in SQUAD_COMBAT:
        raise ValueError("unknown squad")
    return dict(SQUAD_COMBAT[name]["troops"])


def validate_mixed_camp(army, squads):
    """Count ordinary and discounted squad slots together. Allow an empty camp."""
    total = 0
    for stock, catalog in ((army, TROOP_COMBAT), (squads, SQUAD_COMBAT)):
        if not isinstance(stock, dict):
            raise ValueError("camp and squads must be count objects")
        for name, n in stock.items():
            if name not in catalog or type(n) is not int or n <= 0:
                raise ValueError(f"invalid camp or squad entry {name!r}")
            total += catalog[name]["housing"] * n
    if total > ARMY_CAPACITY:
        raise ValueError(f"mixed army uses {total} of {ARMY_CAPACITY} camp spaces")
    if len(set(army) & SUPER_TROOPS) > SUPER_TYPE_LIMIT:
        raise ValueError("at most two trained Super Troop types")
    return total


class SquadState:
    """A group ID denotes one deployment, including repeated copies of one squad type."""

    def __init__(self):
        self.members = {}
        self.groups = {}
        self.locks = {}

    def register(self, name, units, now):
        units = list(units)
        if Counter(u.unit for u in units) != expand_squad(name):
            raise ValueError("squad deployment must contain exactly the published members")
        if len({u.id for u in units}) != len(units) or any(u.id in self.members for u in units):
            raise ValueError("a unit may join its squad only once")
        gid = len(self.groups) + 1
        self.groups[gid] = (name, now)
        self.members.update((u.id, gid) for u in units)
        return gid

    def _rule(self, unit):
        gid = self.members.get(unit.id)
        if gid is None:
            return None, None
        name, t = self.groups[gid]
        return SQUAD_COMBAT[name], t

    def hidden(self, unit, now):
        rule, start = self._rule(unit)
        return bool(rule and rule["ability"] == "stealthy_start" and now < start + rule["value"])

    def protected(self, unit, now):
        rule, start = self._rule(unit)
        return bool(rule and rule["ability"] == "shielded_start" and now < start + rule["value"])

    def trap_factor(self, unit):
        rule, _ = self._rule(unit)
        return 1 - rule["value"] / 100 if rule and rule["ability"] == "trap_sense" else 1.0

    def splash_targets(self, units):
        """Preserve caller's primary-first ordering. Limit each squad separately per impact."""
        hits = Counter()
        result = []
        seen = set()
        for u in units:
            if u.id in seen or u.hp <= 0:
                continue
            seen.add(u.id)
            gid = self.members.get(u.id)
            rule, _ = self._rule(u)
            if rule and rule["ability"] == "splash_resistance":
                if hits[gid] >= rule["value"]:
                    continue
                hits[gid] += 1
            result.append(u)
        return result

    def share_target(self, unit, preferred, eligible):
        """Return the current chosen building object, using the previous lock if still eligible."""
        rule, _ = self._rule(unit)
        if not rule or rule["ability"] != "focus_attack":
            return preferred
        gid = self.members[unit.id]
        if gid in self.locks:
            old = next((b for b in eligible if b["id"] == self.locks[gid] and b["hp"] > 0), None)
            if old is not None:
                return old
        if preferred is not None:
            self.locks[gid] = preferred["id"]
        return preferred

    def same_tantrum_group(self, unit, other):
        gid = self.members.get(unit.id)
        return gid is not None and self.members.get(other.id) == gid and self.groups[gid][0] == "baby_dragon_squad"

    def observed(self, unit):
        gid = self.members.get(unit.id)
        if gid is None:
            return {}
        name, start = self.groups[gid]
        return {"squad": name, "squad_deployment": gid, "squad_deployed_at": start}
