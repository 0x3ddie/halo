"""Run the five dev tasks against a scripted policy or an independent JSONL agent."""

import argparse
import csv
import json
import subprocess
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import mean

from .strategy_curriculum import CurriculumController
from .strategy_engine import StrategicRaid
from .unified import FIXED, SIDES, TASKS, Episode, analysis, evaluate


def opening(o):
    hall, counts = analysis(o)
    side = min(SIDES, key=lambda s: counts[s])
    at = dict(side=side, slot=2)
    loadout = o["loadout"]
    orders = [dict(type="deploy", unit=u, count=n, **at) for u, n in loadout["army"].items()]
    if loadout["siege"]:
        orders.insert(min(len(orders), 1), dict(type="deploy_siege", **at))
    elif loadout["cc_troops"]:
        orders.append(dict(type="deploy_cc", **at))
    for squad, n in loadout["squads"].items():
        orders.extend(dict(type="deploy_squad", squad=squad, **at) for _ in range(n))
    for hero in sorted(o["loadout"]["heroes"]):
        orders.append(dict(type="deploy_hero", hero=hero, **at))
    for source in ("spells", "cc_spells"):
        for spell, n in o["loadout"][source].items():
            for _ in range(n):
                orders.append(dict(type="cast", spell=spell, source=source, x=hall[0], y=hall[1]))
                orders.extend([{"type": "wait"}] * 4)
    return orders


def scripted(view):
    phase = view["phase"]
    o = view["state"]
    if phase == "army":
        return FIXED
    if phase == "scout":
        hall, counts = analysis(o)
        return dict(hall=hall, coverage=counts, side=min(SIDES, key=lambda s: counts[s]))
    if phase == "plan":
        return {"actions": opening(o)}
    if phase == "adapt":
        live = [b for b in o["buildings"] if b["hp"] > 0 and b["dps"] > 0 and b["targets"] in ("air", "both")]
        target = min(live, key=lambda b: min((b["x"] - u["x"]) ** 2 + (b["y"] - u["y"]) ** 2 for u in o["units"]))
        return {"x": target["x"], "y": target["y"]}
    if view["scheduled"]["type"] == "cast":
        a = view["scheduled"]
        pt = CurriculumController().spell_target(a["spell"], o)
        if pt:
            return dict(a, x=pt[0], y=pt[1])
    return {"type": "follow", "seconds": 1} if o["ticks"] < 42 else {"type": "finish"}


def play(job):
    task, board = job
    result, inputs, actions = evaluate(scripted, task, board)
    if not result["valid"]:
        raise RuntimeError((job, result))
    # Replay primitive actions from the actual starting loadout, with no controller.
    env = StrategicRaid(Episode(task, board).layout, inputs[0] if task in ("army", "full") else FIXED, 899999 + board)
    for a in actions:
        env.step(a)
    if not env.done or any(result[k] != v for k, v in env.result().items()):
        raise RuntimeError("replay diverged")
    return dict(board=board, task=task, result=result, inputs=inputs, actions=actions)


def summarize(rows):
    summary = {}
    for task in TASKS:
        group = [r["result"] for r in rows if r["task"] == task]
        if len(group) != 12:
            raise ValueError("expected 12 results per task")
        summary[task] = dict(
            valid=sum(x["valid"] for x in group),
            stars=mean(x["stars"] for x in group),
            destruction_pct=mean(x["destruction_pct"] for x in group),
        )
        if task == "scout":
            summary[task].update(
                hall_accuracy=mean(int(x.get("hall_correct", False)) for x in group),
                coverage_accuracy=mean(x.get("coverage_correct", 0) / 4 for x in group),
            )
        if task in ("army", "full"):
            summary[task]["mean_camp_fraction"] = mean(x.get("camp_used", 0) / 352 for x in group)
        if task == "full":
            summary[task]["mean_overrides"] = mean(x.get("overrides", 0) for x in group)
    return summary


def external(job, cmd):
    task, board = job
    with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as proc:

        def ask(view):
            print(json.dumps(view, allow_nan=False), file=proc.stdin, flush=True)
            line = proc.stdout.readline()
            if not line:
                raise RuntimeError("agent exited before responding")
            return line

        try:
            result, inputs, actions = evaluate(ask, task, board)
            return dict(board=board, task=task, result=result, inputs=inputs, actions=actions)
        finally:
            if proc.poll() is None:
                proc.terminate()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--workers", type=int, default=6)
    p.add_argument("--agent", nargs=argparse.REMAINDER)
    args = p.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    jobs = [(task, b) for task in TASKS for b in range(1, 13)]
    if args.agent is None:
        with ProcessPoolExecutor(args.workers) as pool:
            rows = list(pool.map(play, jobs))
    else:
        if not args.agent:
            p.error("--agent requires a command")
        rows = [external(job, args.agent) for job in jobs]
    summary = summarize(rows)
    (args.out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    with (args.out / "episodes.jsonl").open("w") as f, (args.out / "scores.csv").open("w", newline="") as g:
        keys = [
            "valid",
            "stars",
            "destruction_pct",
            "ticks",
            "camp_used",
            "cc_used",
            "spell_used",
            "cc_spell_used",
            "plan_length",
            "hall_correct",
            "coverage_correct",
            "overrides",
            "error",
        ]
        writer = csv.writer(g, lineterminator="\n")
        writer.writerow(["board", "task", *keys])
        for r in rows:
            print(json.dumps(r, separators=(",", ":")), file=f)
            writer.writerow([r["board"], r["task"], *(r["result"].get(k, "") for k in keys)])
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
