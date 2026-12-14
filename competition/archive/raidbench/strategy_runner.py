"""Run a scripted or model-controlled strategic raid and reproduce its public states."""

from copy import deepcopy

from .combat_catalog import TROOP_COMBAT
from .strategy_engine import StrategicRaid
from .strategy_maps import strategy_map
from .strategy_rules import RULESET, validate_loadout


def candidate_loadouts():
    support = {
        "spells": {"earthquake": 4, "rage": 2, "freeze": 3},
        "cc_spells": {"healing": 2},
        "siege": "wall_wrecker",
        "cc_troops": {"golem": 2},
        "heroes": {},
    }
    return {
        k: validate_loadout(dict(army=army, **support))
        for k, army in {
            "air": {"dragon": 17, "minion": 6},
            "witch_yeti": {"super_witch": 6, "super_yeti": 3, "archer": 7},
            "hogs": {"hog_rider": 40, "golem": 3, "healer": 4, "archer": 6},
        }.items()
    }


def scouting(layout, seed):
    # No teacher action, reserve, seed, label or score in the draft prompt.
    e = StrategicRaid(layout, {"army": {"archer": 1}}, seed)
    return e.observe()


def fixed_action(o):
    """Identical open-loop entry and priority rules for all counterfactual drafts."""
    direction, slot = "W", 2
    at = {"side": direction, "slot": slot}
    reserve = o["strategic_reserves"]
    if o["siege_remaining"]:
        return dict(type="deploy_siege", **at)
    for squad, n in reserve["squads"].items():
        if n:
            return dict(type="deploy_squad", squad=squad, **at)
    if reserve["heroes"]:
        return dict(type="deploy_hero", hero=sorted(reserve["heroes"])[0], **at)
    left = {k: n for k, n in o["remaining"].items() if n > 0}
    if left:
        k = max(left, key=lambda k: (TROOP_COMBAT[k]["hp"], k))
        return dict(type="deploy", unit=k, count=left[k], **at)
    if o["siege_unit_id"] is None and not o["cc_released"] and any(reserve["cc_troops"].values()):
        return dict(type="deploy_cc", **at)
    if o["spell_state"].get("recalled"):
        return dict(type="deploy_recalled", **at)
    live = o["units"]
    if live and o["ticks"] % 3 == 0:
        lead = max(live, key=lambda u: (u["x"], -abs(u["y"] - o["height"] / 2), -u["id"]))

        def near(pt):
            return (pt[0] - lead["x"]) ** 2 + (pt[1] - lead["y"]) ** 2

        for src in ("spells", "cc_spells"):
            for name in ("earthquake", "rage", "freeze", "healing"):
                if not reserve[src].get(name):
                    continue
                if name == "earthquake" and o["walls"]:
                    x, y = min(o["walls"], key=near)
                elif name == "freeze":
                    buildings = [b for b in o["buildings"] if b["hp"] > 0 and b["dps"] > 0]
                    if not buildings:
                        continue
                    b = min(buildings, key=lambda b: near([b["x"], b["y"]]))
                    x, y = b["x"], b["y"]
                else:
                    x, y = lead["x"], lead["y"]
                return {"type": "cast", "source": src, "spell": name, "x": x, "y": y}
    return {"type": "wait"}


def run_strategy(family, seed=0, *, loadout=None, model=None, draft=False, frames=True):
    layout = strategy_map(family, seed)
    if draft:
        if model is None or loadout is not None:
            raise ValueError("model drafting needs a model and no fixed loadout")
        loadout = validate_loadout(model.draft(scouting(layout, seed)))
    elif loadout is None:
        loadout = candidate_loadouts()["witch_yeti"]
    e = StrategicRaid(layout, loadout, seed)
    o = e.observe()
    trace = [{"action": None, "observation": o}] if frames else []
    actions = []
    invalids = 0
    while not o["done"]:
        a = model(o) if model else fixed_action(o)
        # Never silently swap an illegal model action for an expert's action.
        try:
            o = e.step(a)
        except (KeyError, TypeError, ValueError) as ex:
            raise ValueError(f"invalid choice at tick {e.ticks}: {ex}") from ex
        actions.append(a)
        if frames:
            trace.append({"action": a, "observation": o})
    return {
        "version": RULESET,
        "ruleset": RULESET,
        "family": family,
        "seed": seed,
        "policy": "model" if model else "fixed_strategy",
        "army": deepcopy(loadout.get("army", {})),
        "loadout": deepcopy(e.loadout),
        "draft": draft,
        "invalid_responses": invalids,
        "automatic_waits": 0,
        "decisions": len(actions),
        "actions": actions,
        "planning_rollouts": 0,
        "result": e.result(),
        "frames": trace,
    }


def verify_strategy(replay):
    if not replay.get("frames"):
        raise ValueError("missing strategic frames")
    e = StrategicRaid(strategy_map(replay["family"], replay["seed"]), replay["loadout"], replay["seed"])
    for i, f in enumerate(replay["frames"]):
        if i == 0 and f["action"] is not None:
            raise ValueError("initial action must be null")
        obs = e.step(f["action"]) if i else e.observe()
        if f["observation"] != obs:
            raise ValueError(f"strategic replay diverges at frame {i}")
    if not e.done or e.result() != replay["result"]:
        raise ValueError("strategic replay ends early or score diverges")
    if replay.get("actions") != [f["action"] for f in replay["frames"][1:]]:
        raise ValueError("action log diverges")
    return e.result()
