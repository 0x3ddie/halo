"""Post-hoc control. Replay the modal complete draft on every development base."""

import json
import csv
import sys
from pathlib import Path
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from statistics import mean
from suite_policy import Episode, decode


def run(job):
    board, choices = job
    episode = Episode("army", board)
    army = decode(episode.observe(), choices)
    result = episode.step(army)
    assert result["valid"]
    return board, result["stars"], result["destruction_pct"]


def main(folder):
    rows = [
        x for x in json.loads((folder / "raw.json").read_text()) if x["task"] == "army"
    ]
    assert len(rows) == 60 and {r["board"] for r in rows} == set(range(1, 13))
    choices, count = Counter(tuple(x["choices"][0]) for x in rows).most_common(1)[0]
    print(count, decode(dict(phase="army"), list(choices)))
    with ProcessPoolExecutor(6) as pool:
        fixed = list(pool.map(run, [(b, list(choices)) for b in range(1, 13)]))
    print(mean(x[1] for x in fixed), mean(x[2] for x in fixed))
    with (folder / "fixed-draft.csv").open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["board", "stars", "destruction_pct", "choices"])
        writer.writerows([*x, json.dumps(choices)] for x in fixed)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
