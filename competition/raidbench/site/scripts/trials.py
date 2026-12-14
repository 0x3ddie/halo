"""Paired legal-token samples at T=1, plus exact expectations under the same policy."""

import csv
import hashlib
import json
import math
from statistics import mean, stdev
from score_choices import DIST, ROOT, NAMES

SEEDS = (17, 29, 53, 71, 97)


def noise(seed, task, board, letter):
    # Same independent Gumbel per legal letter in both arms. No outcome enters the key.
    key = f"clashbench-v1/{seed}/{task}/{board}/{letter}".encode()
    u = (int.from_bytes(hashlib.sha256(key).digest()[:6], "big") + 0.5) / 2**48
    return -math.log(-math.log(u))


def evaluate(raw, task):
    menu = task == "menu"
    letters = "ABCD" if menu else "NESW"
    controls = list(NAMES.values()) if menu else list(letters)
    with (DIST / "downloads" / ("army.csv" if menu else "entry.csv")).open() as f:
        rows = list(csv.DictReader(f))
    boards = range(900000, 900012)
    outcomes = {
        (int(r["battle_seed"]), r["army" if menu else "side"]): (
            int(r["stars"]),
            float(r["destruction_pct"]),
        )
        for r in rows
    }
    assert len(rows) == 48 and set(outcomes) == {
        (b, c) for b in boards for c in controls
    }
    assert all(
        r["battle_seed"] == r.get("map_seed", r.get("development_map_seed"))
        for r in rows
    )
    records = []
    result = {}
    for arm in ["base", "tuned", *controls]:
        expected = []
        per_seed = []
        for seed in SEEDS:
            scores = []
            for i, b in enumerate(boards):
                if arm in controls:
                    pick = arm
                else:
                    logits = raw["scores"][task + "/" + arm][i]
                    options = (
                        [NAMES[x] for x in raw["menus"][i]] if menu else list(letters)
                    )
                    assert (
                        sorted(options) == sorted(controls)
                        and len(logits) == 4
                        and all(map(math.isfinite, logits))
                    )
                    weights = [math.exp(v - max(logits)) for v in logits]
                    if seed == SEEDS[0]:
                        expected.append(
                            [
                                sum(
                                    w * outcomes[b, x][k]
                                    for w, x in zip(weights, options)
                                )
                                / sum(weights)
                                for k in (0, 1)
                            ]
                        )
                    pick = options[
                        max(
                            range(4),
                            key=lambda j: logits[j] + noise(seed, task, b, letters[j]),
                        )
                    ]
                scores.append(outcomes[b, pick])
                records.append([task, arm, seed, b, pick, *scores[-1]])
            per_seed.append([mean(col) for col in zip(*scores)])
        result[arm] = dict(
            trials=per_seed,
            average=list(map(mean, zip(*per_seed))),
            sd=list(map(stdev, zip(*per_seed))),
            exact=list(map(mean, zip(*expected))) if expected else per_seed[0],
        )
    return result, records


def main():
    raw = json.loads((ROOT / "scripts/choices.json").read_text())
    report = dict(
        seeds=SEEDS,
        temperature=1,
        revision=raw["revision"],
        adapter=raw["adapter"],
        prompts_sha256=raw["prompts_sha256"],
    )
    with (DIST / "downloads/trials.csv").open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(
            [
                "task",
                "arm",
                "sampling_seed",
                "map_seed",
                "choice",
                "stars",
                "destruction_pct",
            ]
        )
        for task in ["menu", "direction"]:
            report[task], records = evaluate(raw, task)
            writer.writerows(records)
            for arm, r in report[task].items():
                print(
                    task,
                    arm,
                    *[[round(x, 4) for x in r[k]] for k in ("average", "sd", "exact")],
                )
    (DIST / "downloads/trials.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n"
    )


if __name__ == "__main__":
    main()
