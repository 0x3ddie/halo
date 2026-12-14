"""Replay each model decision locally and compare with the frozen scripted traces."""

import csv
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import mean
from suite_policy import Episode, TASKS, SEEDS, advance, decode
from competition.raidbench.unified_run import play, StrategicRaid, FIXED

OUT = Path(__file__).resolve().parents[1] / "dist/downloads"


def replay(r):
    b, t = r["board"], r["task"]
    e = Episode(t, b)
    for p in r["choices"]:
        advance(e, decode(e.observe(), p))
    if e.result != r["result"] or not e.result:
        raise ValueError(
            ("decision replay mismatch", b, t, r["seed"], e.result, r["result"])
        )
    if e.result["valid"]:
        env = StrategicRaid(
            e.layout, e.inputs[0] if t in ("army", "full") else FIXED, 899999 + b
        )
        for a in e.actions:
            env.step(a)
        if not env.done or any(e.result[k] != v for k, v in env.result().items()):
            raise ValueError(("primitive replay mismatch", b, t, r["seed"]))
    return dict(r, inputs=e.inputs, actions=e.actions)


def stats(rows):
    return dict(
        n=len(rows),
        valid=sum(x["valid"] for x in rows),
        stars=mean(x["stars"] for x in rows),
        destruction_pct=mean(x["destruction_pct"] for x in rows),
        triples=sum(x["stars"] == 3 for x in rows),
    )


def check_refs():
    frozen = [
        json.loads(line)
        for line in (OUT / "suite-episodes.jsonl").read_text().splitlines()
    ]
    refs = {(r["task"], r["board"]): r["result"] for r in frozen}
    assert len(frozen) == len(refs) == 60
    with ProcessPoolExecutor(6) as pool:
        for old, new in zip(frozen, pool.map(play, refs), strict=True):
            if old != new:
                raise ValueError(("script changed", old["task"], old["board"]))
    print("Verified 60 scripted episodes", flush=True)
    return refs


def main(path, prefix="inkling"):
    refs = check_refs()
    if path == "--scripts-only":
        return
    source = Path(path)
    from_traces = source.suffix == ".jsonl"
    raw = (
        [json.loads(line) for line in source.read_text().splitlines()]
        if from_traces
        else json.loads(source.read_text())
    )
    assert len(raw) == 300 and {(r["task"], r["board"], r["seed"]) for r in raw} == {
        (t, b, s) for t, b in refs for s in SEEDS
    }
    with ProcessPoolExecutor(8) as pool:
        rows = list(pool.map(replay, raw))
    if from_traces:
        if rows != raw:
            raise ValueError("saved actions or agent inputs diverged")
        print("Verified all 300 model traces")
        return
    summary = {}
    for t in TASKS:
        group = [r for r in rows if r["task"] == t]
        model = [r["result"] for r in group]
        baseline = [refs[t, b] for b in range(1, 13)]
        d = summary[t] = dict(
            inkling=stats(model),
            script=stats(baseline),
            seeds={
                s: stats([r["result"] for r in group if r["seed"] == s]) for s in SEEDS
            },
            boards={
                b: dict(
                    inkling=stats([r["result"] for r in group if r["board"] == b]),
                    script=refs[t, b],
                )
                for b in range(1, 13)
            },
        )
        gaps = [r["result"]["stars"] - refs[t, r["board"]]["stars"] for r in group]
        d["paired_stars"] = dict(
            higher=sum(g > 0 for g in gaps),
            equal=gaps.count(0),
            lower=sum(g < 0 for g in gaps),
        )
        if t == "scout":
            for key, data in [("inkling", model), ("script", baseline)]:
                d[key].update(
                    hall=sum(x.get("hall_correct", 0) for x in data),
                    coverage=sum(x.get("coverage_correct", 0) for x in data),
                )
        if t == "full":
            d["inkling"].update(
                overrides=sum(x.get("overrides", 0) for x in model),
                casts=sum(max(0, len(r["choices"]) - 2) for r in group),
            )
        print(t, d["inkling"], d["script"])
    (OUT / f"{prefix}-suite.json").write_text(json.dumps(summary, indent=2) + "\n")
    (OUT / f"{prefix}-episodes.jsonl").write_text(
        "".join(json.dumps(r, separators=(",", ":")) + "\n" for r in rows)
    )
    with (OUT / f"{prefix}-suite.csv").open("w", newline="") as f:
        w = csv.DictWriter(
            f,
            "board task seed valid stars destruction_pct script_stars script_destruction_pct ticks camp_used cc_used spell_used cc_spell_used plan_length hall_correct coverage_correct overrides error".split(),
            extrasaction="ignore",
            lineterminator="\n",
        )
        w.writeheader()
        for r in rows:
            s = refs[r["task"], r["board"]]
            w.writerow(
                dict(
                    r["result"],
                    board=r["board"],
                    seed=r["seed"],
                    script_stars=s["stars"],
                    script_destruction_pct=s["destruction_pct"],
                )
            )


if __name__ == "__main__":
    main(*sys.argv[1:])
