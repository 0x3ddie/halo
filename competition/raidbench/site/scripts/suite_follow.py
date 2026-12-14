"""Replay the same drafts and plans with spell overrides disabled."""

from suite_policy import Episode, decode
from suite_score import OUT
from collections import Counter
import json
from concurrent.futures import ProcessPoolExecutor
from statistics import mean
import csv


def run(r):
    e = Episode("full", r["board"])
    for p in r["choices"][:2]:
        e.step(decode(e.observe(), p))
    out = e.step({"type": "finish"})
    assert out["valid"]
    return [
        r["board"],
        r["seed"],
        out["stars"],
        out["destruction_pct"],
        r["result"]["stars"],
        r["result"]["destruction_pct"],
    ]


if __name__ == "__main__":
    with ProcessPoolExecutor(5) as pool:
        rows = list(
            pool.map(
                run,
                [
                    r
                    for r in map(
                        json.loads,
                        (OUT / "inkling-episodes.jsonl").read_text().splitlines(),
                    )
                    if r["task"] == "full"
                ],
            )
        )
    print(
        [mean(r[i] for r in rows) for i in range(2, 6)],
        Counter(r[4] - r[2] for r in rows),
    )
    with open(OUT / "suite-follow.csv", "w") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(
            [
                "board",
                "seed",
                "planned_stars",
                "planned_destruction_pct",
                "live_stars",
                "live_destruction_pct",
            ]
        )
        w.writerows(rows)
