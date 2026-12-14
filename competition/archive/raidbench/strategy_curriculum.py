"""Opt-in counterfactual draft curriculum. Runs local simulations without an endpoint."""

import argparse
import json
from collections import Counter
from contextlib import ExitStack
from copy import deepcopy
from pathlib import Path

from .combat_catalog import HERO_COMBAT, PET_COMBAT, SIEGE_COMBAT, TROOP_COMBAT
from .layouts import FAMILIES
from .roster import ARMY_CAPACITY, SUPER_TROOPS
from .spell_combat import CC_SPELL_CAPACITY, SPELL_CAPACITY, SPELLS
from .squad_combat import SQUAD_COMBAT
from .strategy_engine import StrategicRaid
from .strategy_maps import strategy_map
from .draft_contract import assistant_message, draft_messages
from .strategy_rules import CC_CAPACITY, HERO_SLOTS, RULESET, validate_loadout
from .strategy_runner import scouting

AXES = ("camp", "cc", "spells", "siege", "heroes")
FIELDS = {
    "camp": {"army", "squads"},
    "cc": {"cc_troops"},
    "spells": {"spells", "cc_spells"},
    "siege": {"siege"},
    "heroes": {"heroes"},
}
_CAMP = sorted(TROOP_COMBAT) + sorted(SQUAD_COMBAT)
_DONATED = sorted(k for k, p in SPELLS.items() if p["cc_donation"] == "listed")
_REGULAR = sorted(set(TROOP_COMBAT) - SUPER_TROOPS)
_ONE_SPACE = sorted(k for k in _REGULAR if TROOP_COMBAT[k]["housing"] == 1)


def _camp(i):
    main = _CAMP[i % len(_CAMP)]
    table = SQUAD_COMBAT if main in SQUAD_COMBAT else TROOP_COMBAT
    army, squads = Counter(), Counter()
    reserve = squads if main in SQUAD_COMBAT else army
    n = max(1, (ARMY_CAPACITY * 3 // 5) // table[main]["housing"])
    # Deploy large batches of the individually trained focus; bound repeated squad deployments.
    if main in SQUAD_COMBAT:
        n = min(n, 3)
    reserve[main] = n
    left = ARMY_CAPACITY - n * table[main]["housing"]
    for offset in (9, 21):
        members = [k for k in _REGULAR if k != main and TROOP_COMBAT[k]["housing"] >= 5]
        k = members[(i + offset) % len(members)]
        cost = TROOP_COMBAT[k]["housing"]
        n = (left * 3 // 4) // cost
        if n:
            army[k] += n
            left -= n * cost
    if left:
        army[_ONE_SPACE[i % len(_ONE_SPACE)]] += left
    return {"army": dict(army), "squads": dict(squads)}


def _cc(i):
    names = sorted(TROOP_COMBAT)
    focus = names[i % len(names)]
    cost = TROOP_COMBAT[focus]["housing"]
    reserve = Counter({focus: max(1, (CC_CAPACITY * 3 // 4) // cost)})
    left = CC_CAPACITY - reserve[focus] * cost
    support = names[(i + 17) % len(names)]
    cost2 = TROOP_COMBAT[support]["housing"]
    if left >= cost2:
        reserve[support] += left // cost2
        left %= cost2
    if left:
        reserve[_ONE_SPACE[i % len(_ONE_SPACE)]] += left
    return {"cc_troops": dict(reserve)}


def _spells(i):
    def budget(names, cap, offset):
        focus = names[i % len(names)]
        cost = SPELLS[focus]["housing"]
        out = Counter({focus: 1})
        left = cap - cost
        for j in range(len(names)):
            if not left:
                break
            s = names[(i + offset + j) % len(names)]
            c = SPELLS[s]["housing"]
            if c <= left:
                # Keep several distinct applications rather than 11 copies of the anchor.
                n = min(2, left // c)
                out[s] += n
                left -= n * c
        if left:
            out["lightning"] += left
        return dict(out)

    return {"spells": budget(sorted(SPELLS), SPELL_CAPACITY, 7), "cc_spells": budget(_DONATED, CC_SPELL_CAPACITY, 5)}


def _heroes(i):
    h = sorted(HERO_COMBAT)
    p = sorted(PET_COMBAT)
    return {"heroes": {h[(i + j) % len(h)]: p[(i + 3 * j + j // 3) % len(p)] for j in range(HERO_SLOTS)}}


def _field(axis, i):
    return {
        "camp": _camp,
        "cc": _cc,
        "spells": _spells,
        "siege": lambda n: {"siege": sorted(SIEGE_COMBAT)[n % len(SIEGE_COMBAT)]},
        "heroes": _heroes,
    }[axis](i)


def matched_drafts(seed, axis):
    """Full camp, CC, two spell stocks, one siege and four unique pet-equipped heroes on each side."""
    if type(seed) is not int or seed < 0 or axis not in AXES:
        raise ValueError("choose a nonnegative seed and a known axis")
    # Offsets decorrelate the category order. Only the chosen dimension changes between arms.
    offsets = {"camp": 0, "cc": 11, "spells": 7, "siege": 3, "heroes": 5}
    left = {}
    for a in AXES:
        left.update(_field(a, seed + offsets[a]))
    right = deepcopy(left)
    right.update(_field(axis, seed + offsets[axis] + 1))
    left, right = validate_loadout(left), validate_loadout(right)
    changed = {k for k in left if left[k] != right[k]}
    if not changed or changed - FIELDS[axis]:
        raise AssertionError("unmatched comparison")
    return left, right


def _dist(a, b):
    return (a["x"] - b["x"]) ** 2 + (a["y"] - b["y"]) ** 2


def _point(item):
    return int(item["x"]), int(item["y"])


class CurriculumController:
    """One observation-only policy shared by every arm. Tracks attempts to fairly use distinct spells."""

    def __init__(self):
        self.casts = Counter()
        self.entry = None
        self.normalized_uses = Counter()

    def _entry(self, o):
        # Scout objective only; both arms on the same map use the identical initial entry.
        hall = next((b for b in o["buildings"] if b["kind"] == "town_hall"), o["buildings"][0])
        choices = [
            ((x - hall["x"]) ** 2 + (y - hall["y"]) ** 2, side, i)
            for side, slots in o["zones"].items()
            for i, (x, y) in enumerate(slots)
        ]
        _, side, slot = min(choices)
        return {"side": side, "slot": slot}

    def spell_target(self, name, o):
        live = [u for u in o["units"] if u["hp"] > 0]
        allies = [u for u in live if u["unit"] not in SIEGE_COMBAT and u["unit"] != "spell_totem"]
        buildings = [b for b in o["buildings"] if b["hp"] > 0]
        defenses = [b for b in buildings if b.get("dps", 0) > 0]
        foes = [u for u in o.get("defenders", []) if u["hp"] > 0]
        hall = next((b for b in buildings if b["kind"] == "town_hall"), None)
        goal = hall or (buildings[0] if buildings else {"x": o["width"] // 2, "y": o["height"] // 2})
        lead = min(allies, key=lambda a: (_dist(a, goal), a["id"]), default=None)

        def nearest(units, pt):
            return min(units, key=lambda a: (_dist(a, pt), str(a.get("id", ""))), default=None)

        front = lead or goal
        defense = nearest(defenses, front)

        def use(v):
            return _point(v) if v is not None else None

        if name == "revive":
            return use(next(iter(o.get("fallen_hero_tiles", [])), None))
        if name == "recall":
            # Reposition a threatened unit or group; never burn a cast on a siege.
            return use(min(allies, key=lambda a: (a["hp"] / a.get("max_hp", max(1, a["hp"])), a["id"]), default=None))
        if name == "clone":
            cap = SPELLS[name]["stats"]["clone_housing"]
            valid = [u for u in allies if u["unit"] in TROOP_COMBAT and TROOP_COMBAT[u["unit"]]["housing"] <= cap]
            return use(max(valid, key=lambda a: (TROOP_COMBAT[a["unit"]]["housing"], -a["id"]), default=None))
        if name == "heroic":
            return use(nearest([u for u in allies if u["unit"] in HERO_COMBAT], goal) or lead)
        if name == "poison":
            return use(nearest(foes, front))
        if name == "healing" or name == "ice_block":
            # Keep a healthy group eligible once it is actually engaged.
            return use(
                min(
                    allies,
                    key=lambda a: (a["hp"] / a.get("max_hp", max(1, a["hp"])), _dist(a, goal), a["id"]),
                    default=None,
                )
            )
        if name == "earthquake" or name == "jump":
            if name == "jump" and not any(
                (TROOP_COMBAT.get(u["unit"]) or HERO_COMBAT.get(u["unit"]) or PET_COMBAT.get(u["unit"]) or {}).get(
                    "domain"
                )
                == "ground"
                for u in allies
            ):
                return None
            if o.get("walls"):
                return tuple(
                    min(o["walls"], key=lambda xy: ((xy[0] - front["x"]) ** 2 + (xy[1] - front["y"]) ** 2, xy))
                )
            return use(defense or (goal if name == "earthquake" else None))
        if name in ("freeze", "overgrowth", "lightning"):
            return use(defense or (buildings[0] if buildings else None))
        if name in ("skeleton", "bat", "totem"):
            return use(defense or (buildings[0] if buildings else None))
        if name in ("rage", "haste", "angry", "invisibility"):
            return use(lead)
        raise ValueError("missing spell policy: " + name)

    def __call__(self, o):
        if self.entry is None:
            self.entry = self._entry(o)
        at = self.entry
        stock = o["strategic_reserves"]
        if o["spell_state"].get("recalled"):
            return {"type": "deploy_recalled", **at}
        dep = None
        left = {k: n for k, n in o["remaining"].items() if n}
        if left and (not o["units"] or o["ticks"] % 2 == 0):
            k = max(left, key=lambda k: (TROOP_COMBAT[k]["hp"], k))
            dep = {"type": "deploy", "unit": k, "count": left[k], **at}
        elif o.get("siege_remaining"):
            dep = {"type": "deploy_siege", **at}
        elif stock.get("squads") and any(stock["squads"].values()):
            k = next(k for k in sorted(stock["squads"]) if stock["squads"][k])
            dep = {"type": "deploy_squad", "squad": k, **at}
        elif stock.get("heroes"):
            dep = {"type": "deploy_hero", "hero": sorted(stock["heroes"])[0], **at}
        elif left:
            k = max(left, key=lambda k: (TROOP_COMBAT[k]["hp"], k))
            dep = {"type": "deploy", "unit": k, "count": left[k], **at}
        elif o.get("siege_unit_id") is not None and not o.get("cc_released") and o["ticks"] >= 45:
            # Long-lived stand-off machines can hold their entire cargo beyond the useful deployment window.
            if any(u["id"] == o["siege_unit_id"] and u["hp"] > 0 for u in o["units"]):
                dep = {"type": "open_siege"}
        elif o.get("siege_unit_id") is None and not o.get("cc_released") and any(stock.get("cc_troops", {}).values()):
            dep = {"type": "deploy_cc", **at}
        if dep and (o["ticks"] < 3 or o["ticks"] % 2 == 0):
            return dep
        available = [(k, src) for src in ("spells", "cc_spells") for k, n in stock[src].items() if n]
        # Prioritize a usable revive/poison on their transient targets, then distinct untried spells.
        available.sort(key=lambda z: (0 if z[0] in ("revive", "poison") else 1, self.casts[z[0]], z[0], z[1]))
        for name, src in available:
            pt = self.spell_target(name, o)
            if pt is None:
                continue
            self.casts[name] += 1
            self.normalized_uses[src, name] += 1
            return {"type": "cast", "spell": name, "source": src, "x": pt[0], "y": pt[1]}
        return dep or {"type": "wait"}


def _episode(layout, seed, draft):
    controller = CurriculumController()
    env = StrategicRaid(layout, draft, seed)
    o = env.observe()
    while not o["done"]:
        o = env.step(controller(o))
    sources = ("spells", "cc_spells")
    return {
        "draft": draft,
        "result": env.result(),
        "cast": {s: {k: n for (src, k), n in controller.normalized_uses.items() if src == s} for s in sources},
        "unspent": {s: {k: n for k, n in o["strategic_reserves"][s].items() if n} for s in sources},
    }


def compare(family, seed, axis, draft_seed=None):
    if family not in sum((FAMILIES[k] for k in ("train", "dev", "test")), []):
        raise ValueError("choose a procedural train, development, or test family")
    layout = strategy_map(family, seed)
    draft_seed = seed if draft_seed is None else draft_seed
    left, right = matched_drafts(draft_seed, axis)
    return {
        "family": family,
        "seed": seed,
        "draft_seed": draft_seed,
        "axis": axis,
        "ruleset": RULESET,
        "left": _episode(layout, seed, left),
        "right": _episode(layout, seed, right),
    }


def unexercised_changed_spells(report):
    """Which changed spell quantities the controller did not spend in the higher-stock arm."""
    if report["axis"] != "spells":
        return []
    missing = []
    for src in ("spells", "cc_spells"):
        a, b = (report[key] for key in ("left", "right"))
        for k in sorted(a["draft"][src].keys() | b["draft"][src].keys()):
            x, y = a["draft"][src].get(k, 0), b["draft"][src].get(k, 0)
            if x != y:
                high = a if x > y else b
                if high["cast"][src].get(k, 0) < max(x, y):
                    missing.append([src, k])
    return missing


def training_pair(report):
    family, seed, axis = report["family"], report["seed"], report["axis"]
    if family not in FAMILIES["train"]:
        raise ValueError("only training maps may create labels")

    def score(arm):
        r = report[arm]["result"]
        return r["stars"], r["destroyed"]

    if report["ruleset"] != RULESET:
        raise ValueError("only current-ruleset outcomes may create labels")
    a, b = score("left"), score("right")
    if a == b or unexercised_changed_spells(report):
        return None
    arms = matched_drafts(report["draft_seed"], axis)
    if tuple(report[k]["draft"] for k in ("left", "right")) != arms:
        raise ValueError("draft does not match curriculum parameters")
    best, worst = arms if a > b else arms[::-1]
    prompt = draft_messages(scouting(strategy_map(family, seed), seed))

    def answer(v):
        return [assistant_message(v)]

    return {"prompt": prompt, "chosen": answer(best), "rejected": answer(worst)}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--family", choices=FAMILIES["train"] + FAMILIES["dev"] + FAMILIES["test"], default=FAMILIES["train"][0]
    )
    p.add_argument("--seeds", type=int, nargs="+", default=[0])
    p.add_argument(
        "--draft-seeds", type=int, nargs="+", help="cross each map with these draft seeds; defaults to each map seed"
    )
    p.add_argument("--axes", choices=AXES, nargs="+", default=list(AXES))
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args(argv)
    args.out.mkdir(exist_ok=True, parents=True)
    labels, comparisons = 0, 0
    with ExitStack() as stack:
        scores = stack.enter_context((args.out / "scores.jsonl").open("w"))
        train = args.family in FAMILIES["train"]
        if train:
            preferences = stack.enter_context((args.out / "train-preferences.jsonl").open("w"))
            sft = stack.enter_context((args.out / "train-sft.jsonl").open("w"))
        for seed in args.seeds:
            for draft_seed in args.draft_seeds or [seed]:
                for axis in args.axes:
                    r = compare(args.family, seed, axis, draft_seed)
                    r["unexercised_changed_spells"] = unexercised_changed_spells(r)
                    scores.write(json.dumps(r) + "\n")
                    scores.flush()
                    comparisons += 1
                    pair = training_pair(r) if train else None
                    if pair:
                        preferences.write(json.dumps(pair) + "\n")
                        sft.write(json.dumps({"messages": pair["prompt"] + pair["chosen"]}) + "\n")
                        labels += 1
    print(f"{comparisons} matched comparisons, {labels} strict train preferences")  # noqa: T201


if __name__ == "__main__":
    main()
