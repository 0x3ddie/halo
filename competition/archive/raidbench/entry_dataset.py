"""Exhaustive fixed-army entry comparisons on training families only."""

import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from .draft_dataset import SPLITS, layout_for
from .strategy_curriculum import CurriculumController
from .strategy_engine import StrategicRaid

START = 2100000
COUNT = 2000
SIDES = "NESW"
KIT = Path(__file__).parent / "site/scripts/choice-kit/entry/prompts.jsonl"
with KIT.open() as f:
    template = json.loads(next(f))["messages"]
reference = json.loads(template[1]["content"])
ARMY = reference["army"]


def score(index):
    if not 0 <= index < COUNT:
        raise ValueError("invalid training index")
    seed = START + index
    family = SPLITS["train"][index % 3]
    layout = layout_for("train", family, seed)
    results = {}
    for side in SIDES:
        ctrl = CurriculumController()
        ctrl.entry = {"side": side, "slot": 2}
        env = StrategicRaid(layout, ARMY, seed)
        obs = env.observe()
        while not obs["done"]:
            action = ctrl(obs)
            if "side" in action and (action["side"], action["slot"]) != (side, 2):
                raise ValueError("controller changed entry")
            obs = env.step(action)
        r = env.result()
        results[side] = [r["stars"], r["destruction_pct"]]
    return dict(seed=seed, family=family, scores=results)


def generate(out):
    out.mkdir(parents=True, exist_ok=True)
    path = out / "scores.jsonl"
    done = path.read_text().splitlines() if path.exists() else []
    for i, line in enumerate(done):
        row = json.loads(line)
        if row["seed"] != START + i or row["family"] != SPLITS["train"][i % 3] or list(row["scores"]) != list(SIDES):
            raise ValueError("mismatched resume data")
    started = time.monotonic()
    with ProcessPoolExecutor(12) as pool, path.open("a") as f:
        for i, row in enumerate(pool.map(score, range(len(done), COUNT)), len(done) + 1):
            print(json.dumps(row), file=f, flush=True)
            if i % 50 == 0 or i == len(done) + 1:
                print(i, round(time.monotonic() - started, 1), flush=True)


if __name__ == "__main__":
    generate(Path(sys.argv[1]))
