"""Rebuild the private site from verified local replay records and CPU rewards."""

from pathlib import Path
from statistics import mean
import json, sys, random
from .transfer_data import pack, scouting, published


def avg(rows):
    return [mean(v) for v in zip(*rows, strict=True)]


def paired(values):
    rng = random.Random(222)
    dist = sorted(mean(rng.choices(values, k=len(values))) for _ in range(10000))
    return [mean(values), dist[249], dist[9749]]


def report(out, dst):
    src = json.loads((out / "eval-maps.json").read_text())
    slugs = [x["slug"] for x in src]
    tables = {
        (r["slug"], r["seed"]): sum(r["scores"], [])
        for r in map(json.loads, (out / "tables.jsonl").read_text().splitlines())
    }
    scores = {k: [avg([tables[k, s][i] for s in [17, 29, 53]]) for i in range(12)] for k in slugs}
    train = json.loads((out / "train-scores.json").read_text())
    fixed = max(range(12), key=lambda i: avg([v[i] for v in train.values()]))

    def returns(choices):
        return [scores[k][a][0] if a is not None else 0 for k, a in zip(slugs, choices, strict=True)]

    def menu(choices):
        vals = [scores[k][a] if a is not None else [0, 0] for k, a in zip(slugs, choices, strict=True)]
        return dict(
            mean=avg(vals),
            actions=choices,
            other_maps=mean(
                mean(scores[k][a][0] if a is not None else 0 for j, a in enumerate(choices) if i != j)
                for i, k in enumerate(slugs)
            ),
            paired=paired([v[0] - scores[k][fixed][0] for k, v in zip(slugs, vals)]),
        )

    menus = {"Fixed from training": menu([fixed] * len(src))}
    for file in ("cold", "warm"):
        p = out / (file + ".json")
        if not p.exists():
            continue
        for name, r in json.loads(p.read_text()).items():
            probs = r["predictions"]
            choices = [max(range(12), key=probs[k].__getitem__) for k in slugs]
            menus[name] = menu(choices)
            menus[name]["expected"] = mean(sum(p * v[0] for p, v in zip(probs[k], scores[k])) for k in slugs)
    remote = out / "remote.jsonl"
    if remote.exists():
        records = list(map(json.loads, remote.read_text().splitlines()))
        for m in sorted({r["model"] for r in records}):
            choices = {r["slug"]: r["choice"] for r in records if r["model"] == m}
            if set(choices) == set(slugs):
                menus[m] = menu([choices[k] for k in slugs])
    menus["Best in hindsight"] = menu([max(range(12), key=scores[k].__getitem__) for k in slugs])
    models = {}
    films = {}
    highlights = {}
    by_board = {}
    for name, path in [
        ("Base Inkling", "primary/base"),
        ("SFT 142", "primary/sft"),
        ("SFT 20", "20/eval/transfer"),
        ("SFT 80", "80/eval/transfer"),
    ]:
        f = out / (path + ".verified.json")
        if not f.exists():
            continue
        runs = json.loads(f.read_text())
        assert len(runs) == 48 and {r["slug"] for r in runs} == set(slugs)
        films[name] = {r["slug"]: r for r in runs if r["seed"] == 17}

        for r in runs:
            if r["frames"] and r["seed"] != 17:
                highlights.setdefault(r["slug"], {})[name + " / seed " + str(r["seed"])] = r

        def boards(key):
            return [avg([r[key] for r in runs if r["slug"] == k]) for k in slugs]

        by_board[name] = boards("raid")
        models[name] = dict(
            raid=avg(boards("raid")),
            plan=avg(boards("plan")),
            shuffled=avg(boards("shuffled")),
            delta=paired([a[0] - b[0] for a, b in zip(boards("plan"), boards("shuffled"))]),
            per_seed=[avg([r["raid"] for r in runs if r["seed"] == s]) for s in [17, 29, 53]],
        )
    contrasts = {
        a + " vs " + b: paired([x[0] - y[0] for x, y in zip(by_board[a], by_board[b])])
        for a, b in [
            ("SFT 142", "Base Inkling"),
            ("SFT 80", "Base Inkling"),
            ("SFT 80", "SFT 20"),
            ("SFT 80", "SFT 142"),
        ]
        if a in models and b in models
    }
    strategy_contrasts = {}
    for a, b in [("sft-grpo", "sft"), ("sft-ppo", "sft"), ("sft-grpo", "sft-ppo"), ("grpo", "ppo")]:
        if a in menus and b in menus:
            strategy_contrasts[a + " vs " + b] = paired(
                [x - y for x, y in zip(returns(menus[a]["actions"]), returns(menus[b]["actions"]))]
            )
    summary = dict(models=models, menus=menus, contrasts=contrasts, strategy_contrasts=strategy_contrasts, fixed=fixed)
    (out / "summary.json").write_text(json.dumps(summary, indent=2))
    maps = []
    for x in src:
        k = x["slug"]
        obs = scouting(published(x), 17)
        maps.append(
            dict(
                slug=k,
                name=x["name"],
                author=x["source"]["authorHandle"],
                url=x["source"]["url"],
                buildings=[[b["kind"], *b["footprint"]] for b in obs["buildings"]],
                walls=obs["walls"],
                scores=scores[k],
                films={**{n: r[k] for n, r in films.items()}, **highlights.get(k, {})},
            )
        )
    (dst / "data/transfer.js").write_text("window.transfer=" + pack(dict(**summary, maps=maps)) + ";\n")


if __name__ == "__main__":
    report(*map(Path, sys.argv[1:]))
