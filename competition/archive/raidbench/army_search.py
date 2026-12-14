"""Expand composition search with mixed air armies and supervise the strongest rollout."""

import json
from pathlib import Path
import sys
from concurrent.futures import ProcessPoolExecutor
from .army_sft import FAMILIES, DRAFTS, play, pack, decode, prompt, StrategicRaid, strategy_map, SIDES

EXTRA = [
    [9, 10, 7, 9, 6, 0, 0, 0, 1, 2, 5, 2, 5, 7, 6],
    [9, 9, 6, 9, 6, 0, 0, 0, 1, 2, 5, 2, 5, 7, 6],
    [9, 10, 26, 9, 6, 1, 1, 0, 1, 2, 5, 2, 5, 7, 6],
    [9, 11, 3, 9, 6, 1, 0, 0, 1, 2, 5, 2, 5, 7, 6],
]


def expand(row):
    seed = row["seed"]
    assert 2100000 <= seed < 2102000 and row["family"] == FAMILIES[(seed - 2100000) % 3]
    layout = strategy_map(row["family"], seed)
    armies = [decode(dict(phase="army"), p) for p in EXTRA]
    return dict(seed=seed, scores=[play(layout, seed, a) for a in armies])


def merge(job):
    row, base, extra = job
    seed = row["seed"]
    assert 2100000 <= seed < 2102000 and row["family"] == FAMILIES[(seed - 2100000) % 3]
    assert base["seed"] == extra["seed"] == seed
    scores = base["scores"] + extra["scores"]
    best = max(range(len(scores)), key=lambda i: scores[i])
    labels = base["labels"][:2]
    if best >= len(DRAFTS):
        layout = strategy_map(row["family"], seed)
        label = (DRAFTS + EXTRA)[best]
        labels[0]["messages"][-1]["content"] = pack(label)
        army = decode(dict(phase="army"), label)
        sides = sorted(range(4), key=lambda s: row["scores"][SIDES[s]], reverse=True)[:2]
        plans = [play(layout, seed, army, s, v) for v, s in enumerate(sides)]
        base["plans"][str(best)] = plans
        state = StrategicRaid(layout, army, seed).observe()
        labels.append(
            dict(
                messages=prompt(dict(phase="plan", state=state))
                + [dict(role="assistant", content=pack(max(plans, key=lambda x: x[0])[1]))]
            )
        )
    elif best:
        labels = base["labels"]
    return dict(base, scores=scores, best=best, labels=labels)


def main(source, out):
    rows = [json.loads(x) for x in source.read_text().splitlines()][:1920:10]
    assert len(rows) == 192 and all(x["seed"] == 2100000 + i * 10 for i, x in enumerate(rows))

    def read(p):
        return [json.loads(x) for x in (out / p).read_text().splitlines()]

    with ProcessPoolExecutor(8) as pool:
        if not (out / "extra.jsonl").exists():
            extra = []
            for x in pool.map(expand, rows):
                extra.append(x)
                if len(extra) % 24 == 0:
                    print(len(extra), flush=True)
            (out / "extra.jsonl").write_text("".join(pack(x) + "\n" for x in extra))
        jobs = list(zip(rows, read("scored.jsonl"), read("extra.jsonl"), strict=True))
        cases = list(pool.map(merge, jobs))
    labels = [pack(x) for r in cases for x in r["labels"]]
    assert len(set(labels)) == len(labels)
    (out / "final.jsonl").write_text("".join(pack(x) + "\n" for x in cases))
    (out / "train-sft.jsonl").write_text("\n".join(labels) + "\n")
    print(len(labels), "examples")


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
