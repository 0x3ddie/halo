"""Paired evaluation of base and tuned draft-only Inkling using the identical scout and deployer."""

import argparse
import hashlib
import json
import random
import statistics
from collections import defaultdict
from pathlib import Path

from .draft_contract import (
    MAX_CORRECTIONS,
    MAX_INSPECTIONS,
    VERSION,
    draft_messages,
    run_draft,
)
from .layouts import FAMILIES
from .model import InvalidReply, ModelPolicy
from .strategy_curriculum import _episode
from .strategy_maps import strategy_map
from .strategy_rules import RULESET, validate_loadout
from .strategy_runner import scouting

MANIFEST = Path(__file__).parent / "experiments/draft-v1/manifest.json"


def stable_hash(item):
    return hashlib.sha256(json.dumps(item, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def assignments(manifest, split, dev_seeds):
    if split == "frozen":
        items = manifest["assignments"]
        if len(items) != 40 or any(a["family"] not in FAMILIES["test"] for a in items):
            raise ValueError("expected the frozen 40-board test manifest")
    elif split == "dev":
        if not dev_seeds or len(dev_seeds) != len(set(dev_seeds)):
            raise ValueError("provide distinct development seeds")
        items = [
            {"id": f"dev-{seed}", "family": "split_keep", "map_seed": seed, "battle_seed": seed} for seed in dev_seeds
        ]
        if set(dev_seeds) & {a["map_seed"] for a in manifest["assignments"]}:
            raise ValueError("reserved seed is unavailable during development")
    else:
        raise ValueError("unknown evaluation split")
    if len({(a["family"], a["map_seed"]) for a in items}) != len(items):
        raise ValueError("duplicate evaluation board")
    return items


def evaluate_board(assignment, manifest, sender_for):
    """sender_for(arm, decoding_seed, public_obs) returns send(chat). No evaluator side effects."""
    layout = strategy_map(assignment["family"], assignment["map_seed"])
    battle_seed = assignment["battle_seed"]
    obs = scouting(layout, battle_seed)
    prompt_digest = stable_hash(draft_messages(obs))
    params = manifest["sampling"]
    if params["max_completion_tokens"] != 4096 or params["top_p"] != 1.0:
        raise ValueError("sampling settings differ from the frozen model transport")
    fixed = validate_loadout(manifest["fixed_air_loadout"])
    results = {"fixed_air": _episode(layout, battle_seed, fixed)["result"]}
    zero = {"stars": 0, "destruction_pct": 0.0}
    for metric in ("base", "tuned"):
        rows = []
        for seed in params["seeds"]:
            send = sender_for(metric, seed, obs)
            trace = []
            try:
                draft = run_draft(
                    obs,
                    send,
                    max_inspections=params["max_inspections"],
                    max_corrections=params["max_validation_corrections"],
                    trace=trace,
                )
            except InvalidReply as ex:
                rows.append(
                    {
                        "seed": seed,
                        "valid": False,
                        "error": str(ex),
                        "trace": trace,
                        "result": dict(zero),
                    }
                )
            else:
                episode = _episode(layout, battle_seed, draft)
                rows.append(
                    {
                        "seed": seed,
                        "valid": True,
                        "trace": trace,
                        "draft": draft,
                        "result": episode["result"],
                        "cast": episode["cast"],
                        "unspent": episode["unspent"],
                    }
                )
        results[metric] = rows
    return dict(**assignment, public_prompt_sha256=prompt_digest, results=results)


def _interval(groups, rng, repeats=10_000):
    draws = sorted(
        statistics.mean(statistics.mean(rng.choices(vals, k=len(vals))) for vals in groups.values())
        for _ in range(repeats)
    )
    return [draws[int(0.025 * repeats)], draws[min(repeats - 1, int(0.975 * repeats))]]


def summarize(boards):
    """Board is the unit of pairing; equal family weights also apply to bootstrap draws."""
    if not boards:
        raise ValueError("no complete boards to report")
    out = {}
    for arm in ("base", "tuned", "fixed_air"):
        by_family = defaultdict(list)
        for b in boards:
            rows = [{"result": b["results"][arm], "valid": True}] if arm == "fixed_air" else b["results"][arm]
            by_family[b["family"]].append(
                {k: statistics.mean(r["result"][k] for r in rows) for k in ["stars", "destruction_pct"]}
                | {"invalid_draft_rate": statistics.mean(not r["valid"] for r in rows)}
            )
        families = {f: {k: statistics.mean(v[k] for v in vals) for k in vals[0]} for f, vals in by_family.items()}
        out[arm] = {
            "families": families,
            **{k: statistics.mean(v[k] for v in families.values()) for k in next(iter(families.values()))},
        }
    rng = random.Random(17)
    for comparator in ("base", "fixed_air"):
        diff = {}
        for metric in ("stars", "destruction_pct"):
            grouped = defaultdict(list)
            for b in boards:
                vals = b["results"]
                baseline = (
                    vals[comparator][metric]
                    if comparator == "fixed_air"
                    else statistics.mean(r["result"][metric] for r in vals[comparator])
                )
                grouped[b["family"]].append(statistics.mean(r["result"][metric] for r in vals["tuned"]) - baseline)
            diff[metric] = {
                "paired_mean": statistics.mean(statistics.mean(v) for v in grouped.values()),
                "interval_95": _interval(grouped, rng),
            }
        out[f"tuned_minus_{comparator}"] = diff
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=["dev", "frozen"], default="dev")
    parser.add_argument("--dev-seeds", nargs="+", type=int, default=[900000])
    parser.add_argument("--base-model", required=True, help="Base checkpoint served model ID")
    parser.add_argument("--tuned-model", required=True, help="Tuned adapter served model ID")
    parser.add_argument(
        "--endpoint",
        required=True,
        help="The same chat-completions server for both arms",
    )
    parser.add_argument(
        "--out",
        required=True,
        type=Path,
        help="New or matching resumable output directory",
    )
    args = parser.parse_args(argv)
    if args.base_model == args.tuned_model:
        parser.error("base and tuned IDs must refer to distinct served weights")
    manifest_bytes = MANIFEST.read_bytes()
    manifest_digest = hashlib.sha256(manifest_bytes).hexdigest()
    if manifest_digest != "488060a8e499cddc192c51d065d8c9dd38a0c88113dd51bebfdc48dd08028a7a":
        parser.error("the frozen evaluation manifest has changed")
    manifest = json.loads(manifest_bytes)
    assert manifest["ruleset"] == RULESET
    assert manifest["sampling"]["max_inspections"] == MAX_INSPECTIONS
    assert manifest["sampling"]["max_validation_corrections"] == MAX_CORRECTIONS
    boards = assignments(manifest, args.split, args.dev_seeds)
    # Validate endpoint without touching network and only persist its URL after validation.
    validated = ModelPolicy(args.endpoint, args.base_model)
    code_hashes = {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(Path(__file__).parent.glob("*.py"))
        if not p.name.startswith("test_")
    }
    metadata = {
        "contract": VERSION,
        "split": args.split,
        "assignments": boards,
        "manifest_sha256": manifest_digest,
        "base": args.base_model,
        "tuned": args.tuned_model,
        "endpoint": validated.endpoint,
        "benchmark_sha256": stable_hash(code_hashes),
    }
    args.out.mkdir(parents=True, exist_ok=True)
    meta_file = args.out / "run.json"
    if meta_file.exists() and json.loads(meta_file.read_text()) != metadata:
        parser.error("output already belongs to a different run")
    meta_file.write_text(json.dumps(metadata, indent=2) + "\n")

    def sender(arm, seed, obs):
        client = ModelPolicy(
            args.endpoint,
            metadata[arm],
            manifest["sampling"]["temperature"],
            seed=seed,
            timeout=180,
        )
        return lambda chat: client._reply(obs, True, messages=chat)

    results = []
    for b in boards:
        dest = args.out / (b["id"] + ".json")
        if dest.is_file():
            item = json.loads(dest.read_text())
            if any(item.get(k) != val for k, val in b.items()):
                raise ValueError("cached board does not match this assignment")
        else:
            # No model/runtime error becomes a negative label. Invalid final drafts score zero.
            item = evaluate_board(b, manifest, sender)
            temp = dest.with_suffix(".tmp")
            temp.write_text(json.dumps(item, sort_keys=True) + "\n")
            temp.replace(dest)
        results.append(item)
    report = {
        "boards": len(boards),
        "split": args.split,
        "contract": VERSION,
        "metrics": summarize(results),
    }
    (args.out / "summary.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
