"""Resolve multi-seed demonstrations and create a compute-matched diversity control."""

import json, sys
from pathlib import Path
from statistics import mean
from concurrent.futures import ProcessPoolExecutor
from .transfer_data import published, play, DRAFTS, decode, pack


def read(out):
    initial = [json.loads(line) for line in (out / "teachers.jsonl").read_text().splitlines()]
    tables = {
        (r["slug"], r["seed"]): r["scores"]
        for r in map(json.loads, (out / "tables.jsonl").read_text().splitlines())
        if r["seed"] in (712, 713)
    }
    src = json.loads((out / "train-maps.json").read_text())
    assert [x["slug"] for x in src] == [r["slug"] for r in initial]
    for x, r in zip(src, initial):
        scores = [r["scores"], tables[x["slug"], 712], tables[x["slug"], 713]]
        yield x, r, [[mean(s[i][j][k] for s in scores) for k in range(2)] for i in range(3) for j in range(4)]


def example(item):
    x, r, values = item
    i, j = divmod(max(range(12), key=lambda a: values[a]), 4)
    army, plan = r["labels"][0], r["labels"][i + 1]
    army["messages"][-1]["content"] = pack(DRAFTS[i])
    p = json.loads(plan["messages"][-1]["content"])
    if p[0] != j:
        _, p = play(published(x), 711, decode(dict(phase="army"), DRAFTS[i]), j)
    plan["messages"][-1]["content"] = pack(p)
    return [army, plan]


if __name__ == "__main__":
    out = Path(sys.argv[1])
    train = list(read(out))
    assert len(train) == 80
    (out / "train-scores.json").write_text(pack({x["slug"]: v for x, r, v in train}))
    with ProcessPoolExecutor(6) as pool:
        labels = list(pool.map(example, train))
    for n in (20, 80):
        folder = out / str(n)
        folder.mkdir(exist_ok=True)
        (folder / "train-sft.jsonl").write_text(
            "".join(pack(r) + "\n" for pair in labels[:n] * (80 // n) for r in pair)
        )
