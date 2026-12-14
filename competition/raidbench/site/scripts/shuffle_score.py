"""Pair checkpoint 142 decisions, preserving the target and simulator seed."""

import csv
import json
from statistics import mean
from suite_policy import TASKS, SEEDS
from suite_score import OUT


def read(name):
    rows = [
        json.loads(line)
        for line in (OUT / f"{name}-episodes.jsonl").read_text().splitlines()
    ]
    indexed = {(r["task"], r["board"], r["seed"]): r for r in rows}
    assert len(rows) == 300 and set(indexed) == {
        (t, b, s) for t in TASKS for b in range(1, 13) for s in SEEDS
    }
    return indexed


def signature(t, r):
    p = r["choices"]
    if t == "army":
        return p[0]
    if t == "scout":
        return p[0][-1]
    if t == "plan":
        return p[0]
    if t == "adapt":
        return p[0]
    return p[:2]


def report():
    correct = read("army142")
    wrong = read("shuffle142")
    order = json.loads((OUT / "entry239.json").read_text())["scout_for_target"]
    assert sorted(order) == list(range(1, 13)) and all(
        b != d for b, d in enumerate(order, 1)
    )

    def head(r):
        t = r["task"]
        out = dict(stars=r["result"]["stars"], damage=r["result"]["destruction_pct"])
        if t in ("army", "full"):
            out["army"] = r["inputs"][0]["army"]
            out["draft"] = r["inputs"][0]
        if t == "scout":
            out.update(r["inputs"][0])
        if t == "adapt":
            out["freeze"] = r["choices"][0]
        if t in ("plan", "full"):
            out["plan"] = r["choices"][int(t == "full")]
        return out

    paired = []
    examples = []
    for key in sorted(correct):
        t, b, s = key
        a, z = correct[key], wrong[key]
        assert (
            z["shown_board"] == order[b - 1]
            and a["result"]["valid"]
            and z["result"]["valid"]
        )
        x, y = head(a), head(z)
        change = signature(t, a) != signature(t, z)
        if t == "scout":
            assert (
                y["hall"] == correct[t, z["shown_board"], s]["result"]["answer"]["hall"]
            )
        if not change:
            assert a["actions"] == z["actions"] and (x["stars"], x["damage"]) == (
                y["stars"],
                y["damage"],
            )
        paired.append(
            dict(
                task=t,
                board=b,
                seed=s,
                shown_board=z["shown_board"],
                correct_stars=x["stars"],
                shuffled_stars=y["stars"],
                correct_pct=x["damage"],
                shuffled_pct=y["damage"],
                changed=change,
                army_changed=a["inputs"][0] != z["inputs"][0]
                if t in ("army", "full")
                else None,
                opening_changed=x["plan"][:13] != y["plan"][:13]
                if "plan" in x
                else None,
            )
        )
        examples.append(
            dict(task=t, b=b, seed=s, shown=z["shown_board"], correct=x, shuffled=y)
        )

    def summarize(rows):
        delta = [x["correct_stars"] - x["shuffled_stars"] for x in rows]
        out = {
            k: mean(x[k] for x in rows)
            for k in ("correct_stars", "correct_pct", "shuffled_stars", "shuffled_pct")
        }
        out.update(
            pairs=len(rows),
            changed=sum(x["changed"] for x in rows),
            wins=sum(d > 0 for d in delta),
            ties=delta.count(0),
            losses=sum(d < 0 for d in delta),
        )
        for k in ("army_changed", "opening_changed"):
            if rows[0][k] is not None:
                out[k] = sum(x[k] for x in rows)
        return out

    stats = {}
    for t in TASKS:
        rows = [r for r in paired if r["task"] == t]
        stats[t] = dict(
            overall=summarize(rows),
            boards={
                b: summarize([r for r in rows if r["board"] == b]) for b in range(1, 13)
            },
            seeds={s: summarize([r for r in rows if r["seed"] == s]) for s in SEEDS},
        )
        print(t, stats[t]["overall"])
    with (OUT / "shuffle142-pairs.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(paired[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(paired)
    (OUT / "shuffle142-paired.json").write_text(json.dumps(stats, indent=2) + "\n")
    (OUT.parent / "data/shuffle142.js").write_text(
        "window.shuffleTrials=" + json.dumps(examples, separators=(",", ":")) + ";\n"
    )


if __name__ == "__main__":
    report()
