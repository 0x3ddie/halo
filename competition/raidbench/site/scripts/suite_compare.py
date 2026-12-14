"""Join two scored policies strictly by task, dev board and sampling seed."""

import csv
import json
import sys
from collections import Counter
from pathlib import Path
from statistics import mean
from suite_score import OUT
from suite_policy import SEEDS, TASKS


def load(prefix):
    rows = [
        json.loads(line)
        for line in (OUT / f"{prefix}-episodes.jsonl").read_text().splitlines()
    ]
    keyed = {(r["task"], r["board"], r["seed"]): r for r in rows}
    if len(rows) != 300 or set(keyed) != {
        (t, b, s) for t in TASKS for b in range(1, 13) for s in SEEDS
    }:
        raise ValueError("expected exactly 300 distinct development episodes")
    return keyed


def compare(prefix, folder):
    base = load("inkling")
    sft = load(prefix)
    scripts = {
        (r["task"], r["board"]): r["result"]
        for r in map(
            json.loads, (OUT / "suite-episodes.jsonl").read_text().splitlines()
        )
    }
    assert len(scripts) == 60
    rows = []
    summary = {}
    for t in TASKS:
        for b in range(1, 13):
            for s in SEEDS:
                a = base[t, b, s]["result"]
                z = sft[t, b, s]["result"]
                c = scripts[t, b]
                record = dict(task=t, board=b, seed=s)
                for key, res in [("base", a), ("sft", z), ("script", c)]:
                    record.update(
                        {
                            key + "_" + metric: res[metric]
                            for metric in ("valid", "stars", "destruction_pct")
                        }
                    )
                rows.append(record)
        subset = [r for r in rows if r["task"] == t]
        stats = summary[t] = {}
        for k in ("base", "sft", "script"):
            stats[k] = {
                m: mean(r[k + "_" + m] for r in subset)
                for m in ("stars", "destruction_pct", "valid")
            }
        deltas = [r["sft_stars"] - r["base_stars"] for r in subset]
        stats["paired"] = dict(
            wins=sum(x > 0 for x in deltas),
            ties=deltas.count(0),
            losses=sum(x < 0 for x in deltas),
        )
        stats["seed_star_deltas"] = {
            s: mean(r["sft_stars"] - r["base_stars"] for r in subset if r["seed"] == s)
            for s in SEEDS
        }
        stats["board_star_deltas"] = {
            b: mean(r["sft_stars"] - r["base_stars"] for r in subset if r["board"] == b)
            for b in range(1, 13)
        }
        if t == "scout":
            for name, policy in [("base", base), ("sft", sft)]:
                for metric in ("hall_correct", "coverage_correct"):
                    stats[name][metric] = sum(
                        x["result"].get(metric, 0)
                        for key, x in policy.items()
                        if key[0] == t
                    )
        if t in ("army", "full"):
            for name, policy in [("base", base), ("sft", sft)]:
                group = [x for key, x in policy.items() if key[0] == t]
                stats[name]["triples"] = sum(x["result"]["stars"] == 3 for x in group)
                stats[name]["armies"] = Counter(
                    json.dumps(x["inputs"][0]["army"], sort_keys=True)
                    for x in group
                    if x["result"]["valid"]
                )
        print(
            t,
            round(stats["base"]["stars"], 3),
            round(stats["sft"]["stars"], 3),
            round(stats["sft"]["destruction_pct"], 3),
            stats["paired"],
        )
    with (folder / "paired.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    (folder / "comparison.json").write_text(json.dumps(summary, indent=2) + "\n")


if __name__ == "__main__":
    compare(sys.argv[1], Path(sys.argv[2]))
