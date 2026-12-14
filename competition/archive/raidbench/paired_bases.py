"""Generate and score only the 12 Split Keep development boards. No dataset IO."""
import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
from pathlib import Path

from .strategy_curriculum import CurriculumController
from .strategy_engine import StrategicRaid
from .strategy_maps import strategy_map
from .unified import FIXED, SIDES

SEEDS = (17, 29, 53, 71, 97)
SWAPS = {"town_hall": "army_camp", "air_defense": "gold_storage", "monolith": "gold_storage"}


def variants(board):
    if type(board) is not int or not 1 <= board <= 12:
        raise ValueError("development board 1..12 required")
    original = strategy_map("split_keep", 899999 + board)
    yield "original", original, []
    for kind, other in SWAPS.items():
        layout = deepcopy(original)
        a, b = max(
            ((a, b) for a in layout["buildings"] if a["kind"] == kind
             for b in layout["buildings"] if b["kind"] == other
             and a["footprint"][2:] == b["footprint"][2:]),
            key=lambda pair: sum((pair[0][k] - pair[1][k]) ** 2 for k in ("x", "y")),
        )
        for key in ("x", "y", "footprint"):
            a[key], b[key] = b[key], a[key]
        yield kind, layout, [a["id"], b["id"]]
    layout = deepcopy(original)
    walls = set(map(tuple, layout["walls"]))
    gates = [(x, y) for x, y in walls if any(
        (x-dx, y-dy) in walls and (x+dx, y+dy) in walls
        for dx, dy in ((1, 0), (0, 1)))]
    gate = min(gates, key=lambda p: (sum((v-22)**2 for v in p), p))
    layout["walls"].remove(list(gate))
    yield "wall", layout, list(gate)


def score(layout, side, seed):
    env = StrategicRaid(layout, deepcopy(FIXED), seed)
    policy = CurriculumController()
    policy.entry = {"side": side, "slot": 2}
    obs = env.observe()
    while not obs["done"]:
        obs = env.step(policy(obs))
    result = env.result()
    return [result["stars"], result["destruction_pct"]]


def competitive(scores):
    # Include ties and near ties. A single star always outweighs destruction.
    stars, pct = max(scores.values())
    return {side for side, (s, p) in scores.items() if s == stars and pct - p < 5}


def classify(before, after):
    left, right = [[competitive(row) for row in runs] for runs in (before, after)]
    if set.intersection(*left, *right):
        return "stay"
    if set.intersection(*left) and set.intersection(*right) and not set.union(*left) & set.union(*right):
        return "switch"
    return "mixed"


def run(board):
    results = {}
    for kind, layout, edit in list(variants(board)):
        runs = [{side: score(layout, side, seed) for side in SIDES} for seed in SEEDS]
        results[kind] = {"edit": edit, "runs": runs}
        if kind != "original":
            results[kind]["label"] = classify(results["original"]["runs"], runs)
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    with ProcessPoolExecutor(args.workers) as pool:
        boards = list(pool.map(run, range(1, 13)))
    args.output.write_text(json.dumps({"seeds": SEEDS, "boards": boards}, indent=2) + "\n")
