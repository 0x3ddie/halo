"""Exploratory replication of disjoint mean-star leaders, on fresh simulator seeds."""
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from .paired_bases import SIDES, score, variants

FRESH = tuple(range(301, 311))


def leaders(runs):
    stars = {d: sum(row[d][0] for row in runs) for d in SIDES}
    return [d for d in SIDES if stars[d] == max(stars.values())]


def confirm(job):
    board, kind = job
    return {k: [{d: score(layout, d, seed) for d in SIDES} for seed in FRESH]
            for k, layout, _ in variants(board) if k in ("original", kind)}


if __name__ == "__main__":
    data = json.loads(Path(sys.argv[1]).read_text())
    assert not set(data["seeds"]).intersection(FRESH)
    cases = [(i, k) for i, b in enumerate(data["boards"], 1) for k in b
             if set(leaders(b["original"]["runs"])).isdisjoint(leaders(b[k]["runs"]))]
    with ProcessPoolExecutor(6) as pool:
        results = list(pool.map(confirm, cases))
    rows = []
    for (i, k), runs in zip(cases, results):
        b = data["boards"][i-1]
        repeat = set(leaders(runs["original"])).isdisjoint(leaders(runs[k])) and all(
            set(leaders(b[key]["runs"])).intersection(leaders(runs[key])) for key in runs)
        rows.append(dict(board=i, kind=k, runs=runs, repeated=repeat))
    Path(sys.argv[2]).write_text(json.dumps(dict(seeds=FRESH, cases=rows), indent=2) + "\n")
