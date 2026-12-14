"""Isolated sensitivity controls. These are not official timing or a new scoring engine."""

from .expert import FastRaid, published, run
from .strategy_abilities import AbilityState, _distance2
from .strategy_companions import _building_gap


class ProbeAbilities(AbilityState):
    def attack_stats(self, unit, target_id, base_hit, interval, now):
        if unit.unit in self.env.delayed_units and self.env.delay and self._state(unit, now).lock != target_id:
            # Delay the first shot on acquisition. Never erase an existing cooldown.
            ready = self.env._ready
            ready[unit.id] = max(ready.get(unit.id, 0), now + self.env.delay)
        return super().attack_stats(unit, target_id, base_hit, interval, now)

    def after_attack(self, unit, target_building, hit, now):
        if unit.unit != "electro_dragon" or not target_building:
            return super().after_attack(unit, target_building, hit, now)
        if self.env.mode == "none":
            return
        if self.env.mode == "base":
            return super().after_attack(unit, target_building, hit, now)
        origin = target_building
        used = {origin["id"]}
        for _ in range(4):
            options = (b for b in self._buildings() if b["id"] not in used and _building_gap(origin, b) <= 1)
            nxt = min(
                options, key=lambda b: (_distance2(origin["x"], origin["y"], b), -b["max_hp"], b["id"]), default=None
            )
            if nxt is None:
                break
            used.add(nxt["id"])
            hit *= 0.8
            self.env._ability_hit(nxt["id"], hit)
            origin = nxt


class ProbeRaid(FastRaid):
    delayed_units = ("electro_dragon",)
    delay = 0
    mode = "base"

    def _in_chain_range(self, origin, v):
        if self.mode == "none":
            return False
        if self.mode == "gap" and isinstance(origin, dict) and isinstance(v, dict):
            # v3 already uses the footprint gap. The alternative restores the old center rule.
            return _distance2(origin["x"], origin["y"], v) <= 9
        return super()._in_chain_range(origin, v)

    def reset(self, seed=None):
        super().reset(seed)
        self._abilities = ProbeAbilities(self)


class Gap(ProbeRaid):
    mode = "gap"


class Delay(ProbeRaid):
    dragon_windup = 1
    delay = 1


class Both(Gap):
    dragon_windup = 1
    delay = 1


class NoChain(ProbeRaid):
    mode = "none"


def probe(x, arg):
    g, seeds = arg
    layout = published(x)
    return {
        k: [run(layout, g, s, raid_type=cls)[0] for s in seeds]
        for k, cls in [("same", ProbeRaid), ("gap", Gap), ("delay", Delay), ("both", Both), ("no_chain", NoChain)]
    }


class SharedDelay(Delay):
    delayed_units = ("electro_dragon", "dragon", "dragon_rider", "super_dragon", "inferno_dragon")


def shared(x, arg):
    gs, seeds = arg
    layout = published(x)
    return [[run(layout, g, s, raid_type=SharedDelay)[0] for s in seeds] for g in gs]
