"""Pair scouts with the benchmark's fixed derangement, then sample with the original target's random numbers."""

import csv, hashlib, json, math, random
from collections import Counter
from statistics import mean
from trials import SEEDS, noise, DIST, ROOT

sides = "NESW"


def avg(pairs):
    return [mean(xs) for xs in zip(*pairs)]


def run():
    source = ROOT / "scripts"
    raw = json.loads((source / "entry239.json").read_text())
    prompts = [
        json.loads(line)
        for line in (source / "choice-kit/entry/prompts.jsonl").read_text().splitlines()
    ]
    assert [p["case_id"] for p in prompts] == [f"b{i:02}" for i in range(1, 13)]
    assert (
        raw["prompts_sha256"]
        == hashlib.sha256(
            json.dumps(
                {"direction": [p["messages"] for p in prompts]}, sort_keys=True
            ).encode()
        ).hexdigest()
    )
    assert (
        raw["adapter"]
        == "3ef0c1b0a66713477b158e92425b3f77a06915b8ffbff8dd903526df1768c7db"
    )
    assert (
        raw["revision"] == json.loads((source / "choices.json").read_text())["revision"]
    )
    with (DIST / "downloads/entry.csv").open() as f:
        records = list(csv.DictReader(f))
    assert len(records) == 48 and all(
        r["map_seed"] == r["battle_seed"] and r["slot"] == "2" for r in records
    )
    matrix = {
        (int(r["map_seed"]), r["side"]): (int(r["stars"]), float(r["destruction_pct"]))
        for r in records
    }
    assert set(matrix) == {(b, s) for b in range(900000, 900012) for s in sides}
    order = list(range(12))
    random.Random(247).shuffle(order)
    shift = dict(zip(order, order[1:] + order[:1]))
    assert set(shift.values()) == set(order) and all(i != shift[i] for i in order)
    summary = dict(
        seeds=SEEDS,
        temperature=1,
        shuffle_seed=247,
        scout_for_target=[shift[i] + 1 for i in range(12)],
        adapter=raw["adapter"],
        revision=raw["revision"],
        prompts_sha256=raw["prompts_sha256"],
    )
    rows = []
    for arm in ["base", "tuned"]:
        logits = raw["scores"]["direction/" + arm]
        assert len(logits) == 12 and all(
            len(v) == 4 and all(map(math.isfinite, v)) for v in logits
        )
        group = {}
        for condition in ["correct", "shuffled"]:
            results = []
            picks = []
            expectations = []
            for seed in SEEDS:
                trial = []
                for i in range(12):
                    b = 900000 + i
                    j = i if condition == "correct" else shift[i]
                    l = logits[j]
                    side = max(
                        sides,
                        key=lambda s: (
                            l[sides.index(s)] + noise(seed, "direction", b, s)
                        ),
                    )
                    if seed == SEEDS[0]:
                        w = [math.exp(v - max(l)) for v in l]
                        expectations.append(
                            [
                                sum(
                                    weight * matrix[b, s][k]
                                    for weight, s in zip(w, sides)
                                )
                                / sum(w)
                                for k in (0, 1)
                            ]
                        )
                    pair = matrix[b, side]
                    trial.append(pair)
                    picks.append(side)
                    rows.append(
                        [
                            arm if arm == "base" else "checkpoint-239",
                            condition,
                            seed,
                            b,
                            900000 + j,
                            side,
                            *pair,
                        ]
                    )
                results.append(trial)
            group[condition] = dict(
                average=avg([x for t in results for x in t]),
                by_seed=[avg(t) for t in results],
                by_board=[avg(t) for t in zip(*results)],
                exact=avg(expectations),
                picks=Counter(picks),
                responses=picks,
            )
        group["changed"] = sum(
            a != b
            for a, b in zip(
                group["correct"]["responses"], group["shuffled"]["responses"]
            )
        )
        group["lift"] = [
            a - b
            for a, b in zip(group["correct"]["average"], group["shuffled"]["average"])
        ]
        summary[arm] = group
        print(arm, group["lift"], group["changed"])
        for k in ["correct", "shuffled"]:
            print(k, group[k]["average"], group[k]["exact"], group[k]["picks"])
    assert len(rows) == len(set(tuple(r[:4]) for r in rows)) == 240
    with (DIST / "downloads/entry239.csv").open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(
            [
                "model",
                "condition",
                "sampling_seed",
                "target_seed",
                "scout_seed",
                "choice",
                "stars",
                "destruction_pct",
            ]
        )
        writer.writerows(rows)
    (DIST / "downloads/entry239.json").write_text(
        json.dumps(summary, indent=2, allow_nan=False) + "\n"
    )


if __name__ == "__main__":
    run()
