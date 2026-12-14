"""Attach legal choices to premeasured raids only after both models finish."""

import csv
import json
import math
from pathlib import Path
from statistics import mean
from collections import Counter

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
NAMES = {
    "dragons": "fixed_air",
    "electro-dragons": "electro_air",
    "dragon-riders": "riders",
    "witches-and-titans": "witch_titan",
}


def build(raw):
    result = {}
    for task, letters, file, key, controls in [
        ("menu", "ABCD", "army", "army", ["fixed_air", "electro_air"]),
        ("direction", "NESW", "entry", "side", ["S", "E"]),
    ]:
        with (DIST / "downloads" / f"{file}.csv").open() as f:
            records = list(csv.DictReader(f))
        matrix = {
            (int(r["battle_seed"]), r[key]): (
                int(r["stars"]),
                float(r["destruction_pct"]),
            )
            for r in records
        }
        choices = set(NAMES.values()) if task == "menu" else set(letters)
        assert len(records) == 48 and set(matrix) == {
            (i, x) for i in range(900000, 900012) for x in choices
        }
        assert all(
            r["battle_seed"] == r.get("map_seed", r.get("development_map_seed"))
            for r in records
        )
        result[task] = {}
        with (DIST / "downloads" / f"{task}.csv").open("w", newline="") as f:
            out = csv.writer(f, lineterminator="\n")
            out.writerow(["map_seed", "arm", "choice", "stars", "destruction_pct"])
            for arm in ["base", "tuned", *controls]:
                boards = []
                picks = []
                for i in range(12):
                    pick = arm
                    if arm not in controls:
                        vals = raw["scores"][task + "/" + arm]
                        assert (
                            len(vals) == 12
                            and len(vals[i]) == 4
                            and all(map(math.isfinite, vals[i]))
                        )
                        j = max(range(4), key=vals[i].__getitem__)
                        pick = (
                            NAMES[raw["menus"][i][j]] if task == "menu" else letters[j]
                        )
                    pair = matrix[900000 + i, pick]
                    boards.append([*pair, 1])
                    picks.append(pick)
                    out.writerow([900000 + i, arm, pick, *pair])
                row = dict(
                    stars=mean(b[0] for b in boards),
                    damage=mean(b[1] for b in boards),
                    boards=boards,
                    picks=picks,
                )
                result[task][arm] = row
                print(
                    task,
                    arm,
                    round(row["stars"], 3),
                    round(row["damage"], 3),
                    Counter(picks),
                )
    (DIST / "data/choices.js").write_text(
        "Object.assign(window.CLASH_RESULTS,"
        + json.dumps(result, separators=(",", ":"))
        + ");\n"
    )


if __name__ == "__main__":
    build(json.loads((ROOT / "scripts/choices.json").read_text()))
