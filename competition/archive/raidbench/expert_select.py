"""Alternate train-only nearest-neighbor policy fitting and rollout improvement."""

import json
import random
from statistics import mean

from .expert import FRESH, SEARCH, VALID, baseline, mutate, published, run, sample
from .site.scripts.suite_policy import pack


def features(x):
    buildings = published(x)["buildings"]
    hall = next(b for b in buildings if b["kind"] == "town_hall")
    result = [hall["x"] / 22, hall["y"] / 22]
    for x, y in [(22, 4), (39, 22), (22, 39), (4, 22), (22, 22)]:
        result.extend(
            sum(
                b["dps"]
                for b in buildings
                if b["targets"] in (domain, "both") and (x - b["x"]) ** 2 + (y - b["y"]) ** 2 <= (b["range"] + 3) ** 2
            )
            / 3000
            for domain in ["air", "ground"]
        )
    return result


def previous(out, slug, phase, n=64):
    result = []
    for j in range(0, n, 32):
        gs, ys = json.loads((out / phase / (slug + "-" + str(j) + ".json")).read_text())
        assert len(gs) == len(ys) == 32
        result.extend(zip(gs, ys))
    return result


def top(rows, n):
    return sorted(rows, key=lambda pair: pair[1], reverse=True)[:n]


def policy(train, bank, features_by_id):
    # Nonparametric apprentice. Only training search winners can enter the index.
    return {x["slug"]: (features_by_id[x["slug"]], top(bank[x["slug"]], 1)[0][0]) for x in train}


def neighbors(model, slug, vector):
    keys = sorted(
        (k for k in model if k != slug), key=lambda k: sum((a - b) ** 2 for a, b in zip(vector, model[k][0]))
    )
    return [model[k][1] for k in keys[:12]]


def proposals(slug, rows, prior, round_id):
    rng = random.Random(f"improve-v1/{slug}/{round_id}")
    local = [g for g, y in top(rows, 10)]
    seen = {tuple(g) for g, y in rows}
    new = []

    def add(g):
        if tuple(g) not in seen:
            seen.add(tuple(g))
            new.append(g)

    for g in prior:
        add(g)
    while len(new) < 64:
        p = rng.random()
        if p < 0.1:
            g = sample(rng)
        elif p < 0.33:
            g = mutate(rng, rng.choice(prior))
        elif p < 0.55:
            g = rng.choice(prior)[:15] + rng.choice(local)[15:]
        else:
            g = mutate(rng, rng.choice(local))
        add(g)
    return new


def mean_score(scores):
    return [mean(vals) for vals in zip(*scores, strict=True)]


def select(x, arms):
    layout = published(x)
    cache = {}

    def test(g, s):
        key = (tuple(g), s)
        if key not in cache:
            cache[key] = run(layout, g, s)
        return cache[key]

    result = {}
    for name, options in arms.items():
        trials = []
        for g, first in options:
            valid = [first] + [test(g, s)[0] for s in VALID] if first else []
            trials.append([g, valid])
        winner, vals = max(trials, key=lambda item: mean_score(item[1]))
        score, plan = test(winner, SEARCH)
        if vals:
            assert vals[0] == score
        result[name] = dict(
            winner=winner, plan=plan, shortlist=trials, search=score, fresh=[test(winner, s)[0] for s in FRESH]
        )
        if name == "expert":
            result[name]["static"] = [run(layout, winner, s, plan)[0] for s in FRESH]
    return result


def drive(out, train, dev, phase, execute, blocks):
    if phase == "branch":
        tasks = []
        for x in train:
            k = x["slug"]
            row = json.loads((out / "select" / (k + ".json")).read_text())[1]["expert"]
            tasks.append((k, ("branch", x, row)))
        execute(out, "branch", tasks)
        return
    assert phase == "improve"
    src = train + dev
    vectors = {x["slug"]: features(x) for x in src}
    bank = {k: previous(out, k, "initial") for k in vectors}
    for step in range(1, 4):
        model = policy(train, bank, vectors)
        (out / f"policy-{step}.json").write_text(pack(model))
        tasks = []
        for x in src:
            k = x["slug"]
            prior = neighbors(model, k, vectors[k])
            tasks.extend(blocks(x, proposals(k, bank[k], prior, step)))
        phase = f"round-{step}"
        execute(out, phase, tasks)
        for k in bank:
            bank[k].extend(previous(out, k, phase))
    final = policy(train, bank, vectors)
    (out / "policy-4.json").write_text(pack(final))
    tasks = []
    for x in src:
        k = x["slug"]
        rows = bank[k]
        assert len(set(tuple(g) for g, y in rows)) == 256
        arms = {"expert": top(rows, 6)}
        if k not in final:
            arms.update(
                fixed=[(baseline()[5], None)],
                legacy=top(rows[:12], 6),
                random=top(rows[:64] + previous(out, k, "random", 192), 6),
                apprentice=[(neighbors(final, k, vectors[k])[0], None)],
            )
        tasks.append((k, ("select", x, arms)))
    execute(out, "select", tasks)
