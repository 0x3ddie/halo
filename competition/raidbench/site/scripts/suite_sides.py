"""Measure the exact uniform-entry expectation using the suite's fixed army."""

from concurrent.futures import ProcessPoolExecutor
from itertools import product
from statistics import mean
import csv
from suite_score import OUT
from competition.raidbench.unified import Episode, SIDES, analysis


def score(pair):
    board, side = pair
    e = Episode("scout", board)
    hall, coverage = analysis(e.obs)
    result = e.step(dict(hall=hall, coverage=coverage, side=side))
    assert result["valid"]
    return board, side, result["stars"], result["destruction_pct"]


if __name__ == "__main__":
    with ProcessPoolExecutor(6) as pool:
        rows = list(pool.map(score, product(range(1, 13), SIDES)))
    with (OUT / "suite-sides.csv").open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["board", "side", "stars", "destruction_pct"])
        w.writerows(rows)
    for s in [*SIDES, None]:
        subset = [r for r in rows if s is None or r[1] == s]
        print(s, mean(r[2] for r in subset), mean(r[3] for r in subset))
