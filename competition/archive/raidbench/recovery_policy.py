"""CPU contextual bandit. Train with clean or perturbed entries, then evaluate on creator-disjoint dev."""

from .recovery import trial
from .transfer_report import avg, paired
from pathlib import Path
import json, sys, math, random
from concurrent.futures import ProcessPoolExecutor


def collect(job):
    x, index, offset, seed = job
    # A single fixed strategy, chosen by training average, prevents access to a dev oracle.
    values = [int(i == 5) for i in range(12)]
    return trial((x, values, index), seed=seed, offset=offset, plan_seed=711)


def features(r):
    # Compare only the first live teacher proposal with the scheduled target at t=7.
    first = next((change for change in r["changes"] if change[0] == 7), None)
    dx, dy = (first[4] - first[2], first[5] - first[3]) if first else (0, 0)
    return [1, abs(r["offset"]), math.hypot(dx, dy) / 20, dx / 20, dy / 20]


def prob(w, r):
    return 1 / (1 + math.exp(-sum(a * b for a, b in zip(w, features(r)))))


def fit(rows, seed):
    rng = random.Random(seed)
    w = [0.0] * 5
    rows = list(rows)
    for _ in range(4):
        rng.shuffle(rows)
        for row in rows:
            p = prob(w, row)
            actions = [int(rng.random() < p) for _ in range(16)]
            scores = [row["recovered" if a else "stale"] for a in actions]
            reward = [s + d / 1000 for s, d in scores]
            mu = sum(reward) / 16
            sd = max(0.1, math.sqrt(sum((v - mu) ** 2 for v in reward) / 15))
            grad = sum((v - mu) * (a - p) for a, v in zip(actions, reward)) / (16 * sd)
            w = [v + 0.08 * grad * x for v, x in zip(w, features(row))]
    return w


if __name__ == "__main__":
    d = Path(sys.argv[1])
    train = json.loads((d / "train-maps.json").read_text())
    dev = json.loads((d / "dev-maps.json").read_text())
    assert len(train) == 80 and len(dev) == 12 and not {x["slug"] for x in train} & {x["slug"] for x in dev}
    jobs = [(x, i, off, 714) for i, x in enumerate(train) for off in [0, 1 if i % 2 else -1]]
    jobs.extend((x, i, off, 715) for i, x in enumerate(dev) for off in [0, -1, 1])
    file = d / "recovery-rollouts.jsonl"
    with ProcessPoolExecutor(8) as pool, file.open("w") as f:
        for row in pool.map(collect, jobs):
            print(json.dumps(row), file=f, flush=True)
    rows = list(map(json.loads, file.read_text().splitlines()))
    models = {
        k: [fit(data, s) for s in [17, 29, 53, 71, 97]]
        for k, data in [("clean", rows[:160:2] * 2), ("mixed", rows[:160])]
    }
    report = {}
    for group in ("clean", "perturbed"):
        inputs = [r for r in rows[160:] if bool(r["offset"]) == (group == "perturbed")]
        values = {}
        for k in ["stale", "recovered", *models]:
            values[k] = [
                r[k] if k not in models else avg([r["recovered" if prob(w, r) > 0.5 else "stale"] for w in models[k]])
                for r in inputs
            ]
        diffs = [a[0] - b[0] for a, b in zip(values["mixed"], values["clean"])]
        if group == "perturbed":
            diffs = [(a + b) / 2 for a, b in zip(diffs[::2], diffs[1::2])]
        report[group] = {k: avg(v) for k, v in values.items()}
        report[group]["gain"] = paired(diffs)
        report[group]["react_fraction"] = {
            k: sum(prob(w, r) > 0.5 for r in inputs for w in weights) / (len(inputs) * len(weights))
            for k, weights in models.items()
        }
    print(report)
    (d / "recovery-policy.json").write_text(json.dumps(dict(summary=report, weights=models), indent=2))
