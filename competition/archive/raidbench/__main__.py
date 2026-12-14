"""Command-line interface for local raids, model evaluation and replay playback."""

# Command output is the public interface of this terminal application.
# ruff: noqa: T201
import argparse
import gzip
import json
import os
import sys
from pathlib import Path

from .blueprint import render_blueprint
from .engine import RaidEnv
from .layouts import FAMILIES, get_layout
from .model import ModelPolicy, ModelUnavailable
from .roster import ARMY_CAPACITY, DEFAULT_ARMY, ROSTER, validate_army
from .runner import aggregate, play, verify_replay
from .terminal_board import format_board, format_health
from .viewer import render_html


def read_army(path):
    if path is None:
        return None
    army = json.loads(Path(path).read_text())
    validate_army(army)
    return army


def write(path, content):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def seeds(text):
    try:
        values = [int(x) for x in text.split(",")]
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            "pass comma-separated nonnegative integer seeds"
        ) from exc
    if any(x < 0 for x in values) or len(set(values)) != len(values):
        raise argparse.ArgumentTypeError("use distinct nonnegative seeds")
    return values


def select_policy(p):
    p.add_argument("--policy", choices=("west", "search", "model"), default="west")
    p.add_argument(
        "--army",
        metavar="JSON_FILE",
        help="roster of troop counts, up to the housing cap",
    )
    p.add_argument(
        "--draft",
        action="store_true",
        help="let the model select the army after scouting",
    )
    p.add_argument("--legacy-model-rules", action="store_true", help="reproduce the v1 camp-only model interface")
    p.add_argument("--endpoint", default="http://127.0.0.1:8000/v1")
    p.add_argument("--model", help="served model name (required for model policy)")
    p.add_argument("--temperature", type=float, default=0.0)


def manual(family, seed, army):
    env = RaidEnv(get_layout(family, seed), ROSTER, army or DEFAULT_ARMY, seed)
    obs = env.observe()
    prev = None
    color = sys.stdout.isatty() and "NO_COLOR" not in os.environ
    while not obs["done"]:
        print(format_board(obs, prev, color=color))
        print(
            "tick",
            obs["ticks"],
            "stars",
            obs["stars"],
            "reserve",
            {k: v for k, v in obs["remaining"].items() if v},
        )
        if not any(obs["remaining"].values()):
            print("All troops deployed. Resolving combat…")
            while not obs["done"]:
                prev, obs = obs, env.step({"type": "wait"})
                if not obs["done"]:
                    changes = format_health(obs, prev, color=color)
                    if changes:
                        print(changes)
            break
        line = input("unit count N/E/S/W slot(0–4), wait, or quit > ").split()
        if line == ["quit"]:
            return
        try:
            if line == ["wait"]:
                action = {"type": "wait"}
            else:
                unit, count, side, slot = line
                action = {
                    "type": "deploy",
                    "unit": unit,
                    "count": int(count),
                    "side": side.upper(),
                    "slot": int(slot),
                }
            prev, obs = obs, env.step(action)
        except ValueError as exc:
            print(exc)
    print(format_board(obs, prev, color=color))
    print(json.dumps(env.result()))


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="python3 -m competition.raidbench", description=__doc__
    )
    cmd = parser.add_subparsers(dest="cmd", required=True)
    cmd.add_parser("roster", help="list all selectable troop profiles")
    p = cmd.add_parser("play", help="manually play the simulator in your terminal")
    p.add_argument("--army", metavar="JSON_FILE")
    demo = cmd.add_parser(
        "demo", help="generate a standalone HTML replay and its JSON trace"
    )
    for scenario in (p, demo):
        scenario.add_argument(
            "--family", choices=sum(FAMILIES.values(), []), default="reference"
        )
        scenario.add_argument("--seed", type=int, default=0)
    p = demo
    select_policy(p)
    p.add_argument("--sampling-seed", type=int, default=0)
    p.add_argument("--out", type=Path, default=Path("/tmp/raidbench-demo"))
    p = cmd.add_parser(
        "eval",
        help="score the same policy across specified seeds and every family in a split",
    )
    select_policy(p)
    p.add_argument("--split", choices=FAMILIES, default="dev")
    p.add_argument("--seeds", type=seeds, default=[0, 1, 2])
    p.add_argument(
        "--sampling-seeds",
        type=seeds,
        default=[0],
        help="model sampling seeds for EACH map, independently of map seeds",
    )
    p.add_argument(
        "--out", type=Path, help="save configuration and results for each episode"
    )
    q = cmd.add_parser("strategy", help="run the TH19 composition benchmark with wiki combat rules")
    q.add_argument("--family", choices=sum(FAMILIES.values(), []), default="central_cc_longshot")
    q.add_argument("--seed", type=int, default=0)
    q.add_argument("--loadout", type=Path)
    q.add_argument("--model", help="served model ID; enabling this lets the model draft and play")
    q.add_argument("--endpoint", default="http://127.0.0.1:8000/v1")
    q.add_argument("--out", type=Path, default=Path("/tmp/raidbench-strategy"))
    p = cmd.add_parser(
        "verify", help="re-simulate a JSON replay and verify every public frame"
    )
    p.add_argument("replay", type=Path)
    p = cmd.add_parser("render", help="export an existing recording as an offline HTML player")
    p.add_argument("replay", type=Path)
    p.add_argument("--out", type=Path, help="default: replay path with .html extension")
    p = cmd.add_parser(
        "examples",
        help="export train-family-only simulator demonstrations as chat JSONL",
    )
    p.add_argument("--seeds", type=seeds, default=[0])
    p.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.cmd == "strategy":
        from .strategy_runner import run_strategy  # noqa: PLC0415
        client = ModelPolicy(args.endpoint, args.model, seed=args.seed) if args.model else None
        loadout = json.loads(args.loadout.read_text()) if args.loadout else None
        r = run_strategy(args.family,args.seed,loadout=loadout,model=client,draft=bool(client and loadout is None))
        if client:
            r["model"] = args.model
        verify_replay(r)
        write(args.out / "replay.json", json.dumps(r, separators=(",", ":")))
        write(args.out / "replay.html", render_html(r))
        print(json.dumps({"result":r["result"],"loadout":r["loadout"],"replay":str(args.out / "replay.html")}))
        return
    if args.cmd == "roster":
        print(json.dumps({"housing_cap": ARMY_CAPACITY, "troops": ROSTER}, indent=2))
        return
    if args.cmd == "verify":
        print(json.dumps(verify_replay(json.loads(args.replay.read_text()))))
        return
    if args.cmd == "render":
        compressed = args.replay.suffix == ".gz"
        source = args.replay.with_suffix("") if compressed else args.replay
        dest = args.out or source.with_suffix(".html")
        if dest.resolve() == args.replay.resolve():
            parser.error("choose an HTML output different from the recording")
        opener = gzip.open if compressed else open
        with opener(args.replay, "rt", encoding="utf-8") as src:
            write(dest, render_html(json.load(src)))
        print(dest)
        return
    if args.cmd == "play":
        return manual(args.family, args.seed, read_army(args.army))
    if args.cmd == "examples":
        rows = []
        for family in FAMILIES["train"]:
            for seed in args.seeds:
                play(family, seed, "search", examples=rows)
        write(
            args.out,
            "".join(json.dumps(row, separators=(",", ":")) + "\n" for row in rows),
        )
        print(
            json.dumps(
                {
                    "rows": len(rows),
                    "families": FAMILIES["train"],
                    "seeds": args.seeds,
                    "out": str(args.out),
                }
            )
        )
        return
    if args.policy == "model" and not args.model:
        parser.error("--model is required with --policy model")
    if args.draft and (args.policy != "model" or args.army):
        parser.error(
            "--draft requires --policy model and cannot be combined with --army"
        )
    army = read_army(args.army)

    def run(family, seed, frames=False, sampling_seed=0):
        client = (
            ModelPolicy(
                args.endpoint,
                args.model,
                temperature=args.temperature,
                seed=sampling_seed,
            )
            if args.policy == "model"
            else None
        )
        if client is not None and not args.legacy_model_rules:
            from .strategy_runner import run_strategy  # noqa: PLC0415
            episode = run_strategy(family,seed,model=client,draft=args.draft,loadout={"army":army} if army is not None else None,frames=frames)
            episode["model"] = args.model
            episode["sampling"] = {"temperature": args.temperature, "seed": sampling_seed}
            return episode
        episode = play(
            family,
            seed,
            args.policy,
            army=army,
            model=client,
            draft=args.draft,
            frames=frames,
        )
        if client is not None:
            episode["model"] = args.model
            episode["sampling"] = {
                "temperature": args.temperature,
                "seed": sampling_seed,
            }
        return episode

    if args.cmd == "demo":
        replay = run(
            args.family, args.seed, frames=True, sampling_seed=args.sampling_seed
        )
        verify_replay(replay)
        write(args.out / "replay.json", json.dumps(replay, separators=(",", ":")))
        write(args.out / "replay.html", render_html(replay))
        if args.family in FAMILIES["published"]:
            write(
                args.out / "map.svg",
                render_blueprint(get_layout(args.family, args.seed)),
            )
        print(
            json.dumps(
                {
                    "result": replay["result"],
                    "verified": True,
                    "replay": str(args.out / "replay.html"),
                }
            )
        )
        return
    if args.policy != "model" and args.sampling_seeds != [0]:
        parser.error("--sampling-seeds applies to model policies only")
    episodes = [
        run(family, seed, sampling_seed=s)
        for family in FAMILIES[args.split]
        for seed in args.seeds
        for s in args.sampling_seeds
    ]
    report = {
        "split": args.split,
        "seeds": args.seeds,
        "policy": args.policy,
        "model": args.model,
        "temperature": args.temperature if args.policy == "model" else None,
        "army_mode": "draft" if args.draft else "fixed",
        "summary": aggregate(episodes),
        "episodes": [{k: v for k, v in e.items() if k != "frames"} for e in episodes],
    }
    if args.out:
        write(args.out, json.dumps(report, indent=2) + "\n")
    print(json.dumps(report["summary"], indent=2))


if __name__ == "__main__":
    try:
        main()
    except (ModelUnavailable, ValueError, OSError, KeyError) as err:
        sys.exit(f"raidbench: {err}")
