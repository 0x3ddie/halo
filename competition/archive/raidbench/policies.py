"""Reproducible deployment baselines and a simulation-assisted opening search."""

from .engine import RaidEnv
from .roster import DEFAULT_ARMY, ROSTER


def deployment(obs, side, slot):
    # Same wave order everywhere, including the fixed-entry control.
    order = dict.fromkeys((*DEFAULT_ARMY, *sorted(obs["remaining"])))
    for troop in order:
        n = obs["remaining"].get(troop, 0)
        if n:
            return {
                "type": "deploy",
                "unit": troop,
                "count": n,
                "side": side,
                "slot": slot,
            }
    return {"type": "wait"}


def rollout_opening(layout, army, side, slot, seed):
    env = RaidEnv(layout, ROSTER, army, seed=seed)
    obs = env.observe()
    while not obs["done"]:
        obs = env.step(deployment(obs, side, slot))
    return env.result()


def search_entry(layout, army):
    """Use 20 simulations with a fixed planning seed independent of the evaluation seed."""
    candidates = []
    for side in "NESW":
        for slot in range(5):
            result = rollout_opening(layout, army, side, slot, seed=142857)
            key = result["stars"], result["destruction_pct"], -result["ticks"]
            candidates.append((key, side, slot))
    _, side, slot = max(candidates, key=lambda candidate: candidate[0])
    return side, slot
