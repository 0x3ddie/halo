"""Generate army and timed-plan supervision on a fixed, stratified training subset."""

import json
import sys
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from .site.scripts.suite_policy import decode, prompt, pack, TROOPS, groups
from .strategy_maps import strategy_map
from .strategy_runner import scouting
from .strategy_engine import StrategicRaid
from .strategy_curriculum import CurriculumController
from .unified import FIXED, SIDES

FAMILIES = ("paired_rooms", "central_keep", "broken_lanes")
DRAFTS = [
    [6, 17, 24, 6, 6, 0, 0, 0, 1, 2, 5, 2, 5, 7, 6],
    [9, 11, 24, 9, 6, 0, 0, 0, 1, 2, 5, 2, 5, 7, 6],
    [33, 8, 26, 6, 6, 0, 0, 0, 1, 2, 5, 2, 5, 7, 6],
]


def play(layout, seed, army, side=None, variant=0):
    env = StrategicRaid(layout, army, seed)
    ctrl = CurriculumController()
    o = env.observe()
    if side is not None:
        view = dict(phase="plan", state=o)
        g = groups(o["loadout"])
        first = TROOPS.index(g[0]["unit"]) != 24 and g[0]["unit"] != "rocket_balloon"
        k = 0 if first else 1
        p = [
            side,
            2,
            side,
            2 if not variant else 3,
            7 if not variant else 5,
            k,
            2,
            1 - k,
            3,
            4,
            5,
            6,
            4 if not variant else 3,
        ] + [22, 22] * 9
        orders = decode(view, p)["actions"]
        j = 13
    while not o["done"]:
        if side is None:
            a = ctrl(o)
        elif o["ticks"] >= len(orders):
            a = dict(type="wait")
        else:
            a = orders[o["ticks"]]
            if a["type"] == "cast":
                pt = ctrl.spell_target(a["spell"], o) or (22, 22)
                p[j : j + 2] = list(pt)
                j += 2
                a.update(x=pt[0], y=pt[1])
        o = env.step(a)
    result = env.result()
    score = [result["stars"], result["destruction_pct"]]
    if side is None:
        return score
    assert decode(view, p)["actions"] == orders
    return score, p


def generate(row):
    seed = row["seed"]
    assert 2100000 <= seed < 2102000 and row["family"] == FAMILIES[(seed - 2100000) % 3]
    layout = strategy_map(row["family"], seed)
    army_view = dict(phase="army", state=scouting(layout, seed))
    armies = [decode(army_view, p) for p in DRAFTS]
    assert armies[0] == FIXED
    scores = [play(layout, seed, a) for a in armies]
    best = max(range(len(scores)), key=lambda i: scores[i])

    def example(view, label):
        return dict(messages=prompt(view) + [dict(role="assistant", content=pack(label))])

    labels = [example(army_view, DRAFTS[best])]
    plans = {}
    sides = sorted(range(4), key=lambda s: row["scores"][SIDES[s]], reverse=True)[:2]
    for i in sorted({0, best}):
        rollouts = [play(layout, seed, armies[i], s, v) for v, s in enumerate(sides)]
        plans[i] = rollouts
        label = max(rollouts, key=lambda x: x[0])[1]
        state = StrategicRaid(layout, armies[i], seed).observe()
        labels.append(example(dict(phase="plan", state=state), label))
    return dict(seed=seed, family=row["family"], scores=scores, best=best, plans=plans, labels=labels)


def main(source, out):
    rows = [json.loads(line) for line in source.read_text().splitlines()]
    assert len(rows) == 2000 and all(r["seed"] == 2100000 + i for i, r in enumerate(rows))
    subset = rows[:1920:10]
    path = out / "scored.jsonl"
    done = [json.loads(x) for x in path.read_text().splitlines()] if path.exists() else []
    assert [x["seed"] for x in done] == [r["seed"] for r in subset[: len(done)]]
    with ProcessPoolExecutor(10) as pool, path.open("a") as f:
        for i, x in enumerate(pool.map(generate, subset[len(done) :]), len(done) + 1):
            print(pack(x), file=f, flush=True)
            if i % 12 == 0 or i == 1:
                print(i, flush=True)
    cases = [json.loads(line) for line in path.read_text().splitlines()]
    labels = [pack(x) for r in cases for x in r["labels"]]
    assert len(cases) == 192 and len(set(labels)) == len(labels)
    (out / "train-sft.jsonl").write_text("\n".join(labels) + "\n")
    print(len(labels), "examples")


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
