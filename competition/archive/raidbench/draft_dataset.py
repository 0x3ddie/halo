"""Build draft SFT labels by comparing legal armies on fresh training or development layouts."""

import argparse
import hashlib
import json
import os
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

from .combat_catalog import TROOP_COMBAT
from .draft_contract import VERSION, assistant_message, draft_messages
from .layouts import FAMILIES
from .strategy_curriculum import _episode, matched_drafts
from .strategy_maps import strategy_map
from .strategy_rules import RULESET, validate_loadout
from .strategy_runner import scouting

MANIFEST = Path(__file__).parent / "experiments/draft-v1/manifest.json"
SPLITS = {"train": tuple(FAMILIES["train"]), "dev": tuple(FAMILIES["dev"])}
BANK = {
    "witch_titan": {"super_witch": 5, "electro_titan": 3, "healer": 4},
    "yeti_bowler": {"super_yeti": 4, "super_bowler": 5, "healer": 4},
    "hybrid": {"hog_rider": 22, "miner": 25, "healer": 5, "ice_golem": 1},
    "riders": {"dragon_rider": 7, "dragon": 6, "balloon": 10},
    "inferno_air": {"inferno_dragon": 12, "lava_hound": 2, "rocket_balloon": 13},
    "root_titan": {"root_rider": 8, "electro_titan": 4, "healer": 4},
    "smash": {"pekka": 5, "super_bowler": 5, "healer": 5},
    "witches": {"golem": 3, "witch": 15, "bowler": 12},
    "electro_air": {"electro_dragon": 9, "balloon": 14, "baby_dragon": 1},
    "balloons": {"lava_hound": 3, "rocket_balloon": 24, "dragon_rider": 2},
    "ranged_ground": {"meteor_golem": 4, "thrower": 7, "healer": 4, "ice_golem": 1},
    "miners": {"super_miner": 10, "hog_rider": 14, "healer": 3},
}


def compact(o):
    return json.dumps(o, sort_keys=True, separators=(",", ":"), allow_nan=False)


def sha(o):
    return hashlib.sha256(compact(o).encode()).hexdigest()


def geometry(layout):
    return sha(
        {
            "size": [layout["width"], layout["height"]],
            "buildings": sorted(
                [b["kind"], *b["footprint"]] for b in layout["buildings"]
            ),
            "walls": sorted(layout["walls"]),
        }
    )


def config():
    return json.loads(MANIFEST.read_text())


def write(p, data):
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(data)
    os.replace(tmp, p)


def safe_assignment(split, family, seed):
    # Check family and seed BEFORE generating the layout, scout or episode.
    if (
        split not in SPLITS
        or family not in SPLITS[split]
        or type(seed) is not int
        or seed < 0
    ):
        raise ValueError(
            "only assigned train and development families may be generated"
        )
    if seed in {a["map_seed"] for a in config()["assignments"]} | {
        0,
        1,
        2,
        3,
        41,
        42,
        43,
    }:
        raise ValueError("reserved test or previous demonstration seed")


def layout_for(split, family, seed):
    safe_assignment(split, family, seed)
    return strategy_map(family, seed)


def candidates(seed):
    """Same predeclared air and ground anchors on every board; rotating alternatives ignore the scout."""
    base = validate_loadout(config()["fixed_air_loadout"])

    def bank(k):
        a = dict(BANK[k])
        remain = 352 - sum(TROOP_COMBAT[u]["housing"] * n for u, n in a.items())
        assert remain >= 0
        if remain:
            a["archer"] = remain
        pack = dict(base, army=a)
        if k not in {"riders", "inferno_air", "electro_air", "balloons"}:
            pack.update(
                siege="log_launcher",
                cc_troops={"yeti": 3, "wizard": 1, "minion": 1},
                spells={"rage": 2, "freeze": 3, "healing": 2},
                cc_spells={"rage": 1, "freeze": 2},
            )
        return validate_loadout(pack)

    universe = sorted(set(BANK) - {"witch_titan"})
    # Hash domain deliberately excludes family, base coordinates, outcomes and training targets.
    order = sorted(universe, key=lambda k: sha(["candidate-v1", seed, k]))
    rotating = int(sha(["full-roster-v1", seed])[:10], 16)
    for offset in range(256):
        prototype = matched_drafts(rotating + offset, "camp")[0]
        # Keep sampled ground armies computationally tractable; every other reserve can vary.
        if sum(prototype["army"].values()) <= 65:
            break
    else:
        raise RuntimeError("could not sample a bounded candidate")
    return {
        "fixed_air": base,
        "witch_titan": bank("witch_titan"),
        **{k: bank(k) for k in order[:2]},
        "full_roster": prototype,
    }


def assign(train_per_family, dev_count):
    out = []
    for i in range(max(train_per_family, dev_count)):
        for f, family in enumerate(SPLITS["train"]):
            if i < train_per_family:
                out.append(("train", family, 10000 + 3 * i + f))
        if i < dev_count:
            out.append(("dev", "split_keep", 900000 + i))
    return out


def signature():
    # Cache lifetime follows the sources that determine maps, controller, combat and candidate selection.
    root = Path(__file__).parent
    names = [
        "draft_dataset.py",
        "layouts.py",
        "engine.py",
        "goofy_layout.py",
        "strategy_runner.py",
        "strategy_curriculum.py",
        "roster.py",
        "squad_combat.py",
        "spell_combat.py",
        "combat_catalog.py",
    ]
    files = sorted(
        {root / n for n in names}
        | set(root.glob("strategy_*.py"))
        - {
            root / "strategy_training.py",
            root / "strategy_policy.py",
            root / "strategy_learning.py",
        }
        | set((root / "data").glob("*.json"))
        | set((root / "data").glob("*.json.gz"))
        | {root / "draft_contract.py", root / "strategy_policy.py", MANIFEST}
    )
    h = hashlib.sha256()
    for f in files:
        h.update(f.name.encode() + b"\0" + f.read_bytes())
    return h.hexdigest()


def score_one(split, family, seed):
    layout = layout_for(split, family, seed)
    choices = candidates(seed)
    rows = []
    for k, draft in choices.items():
        r = _episode(layout, seed, draft)
        rows.append({"id": k, "draft": draft, "result": r["result"]})

    def rank(c):
        return c["result"]["stars"], c["result"]["destroyed"]

    best = max(map(rank, rows))
    w = [r["id"] for r in rows if rank(r) == best]
    return {
        "split": split,
        "family": family,
        "seed": seed,
        "geometry_sha256": geometry(layout),
        "controller": "CurriculumController",
        "ruleset": RULESET,
        "candidates": rows,
        "winner": w[0] if len(w) == 1 else None,
    }


def job(args):
    split, family, seed, path, sig = args
    safe_assignment(split, family, seed)
    cache = Path(path) / f"{split}-{family}-{seed}.json"
    if cache.exists():
        row = json.loads(cache.read_text())
        if row["signature"] != sig:
            raise ValueError("generation source changed; use a new cache directory")
        return False
    write(
        cache, compact({"signature": sig, "row": score_one(split, family, seed)}) + "\n"
    )
    return True


def export(root, assignments, sig):
    sf = {"train": [], "dev": []}
    records = []
    origins = []
    for split, family, seed in assignments:
        safe_assignment(split, family, seed)
        item = json.loads(
            (root / "cache" / f"{split}-{family}-{seed}.json").read_text()
        )
        if item["signature"] != sig:
            raise ValueError("stale score cache")
        row = item["row"]
        records.append(row)
        if row["winner"] is None:
            continue
        winner = next(c for c in row["candidates"] if c["id"] == row["winner"])
        obs = scouting(layout_for(split, family, seed), seed)
        example = {
            "messages": draft_messages(obs) + [assistant_message(winner["draft"])]
        }
        sf[split].append(example)
        origins.append(
            {
                "split": split,
                "line": len(sf[split]),
                "family": family,
                "seed": seed,
                "geometry_sha256": row["geometry_sha256"],
                "winner": row["winner"],
            }
        )
    for n, data in [
        ("scores", records),
        ("origins", origins),
        ("train-sft", sf["train"]),
        ("dev-sft", sf["dev"]),
    ]:
        write(root / (n + ".jsonl"), "".join(compact(r) + "\n" for r in data))
    write(
        root / "generation.json",
        json.dumps(
            {
                "contract": VERSION,
                "generation_signature": sig,
                "holdout_manifest_sha256": hashlib.sha256(
                    MANIFEST.read_bytes()
                ).hexdigest(),
                "assignments": len(records),
                "scored_raids": sum(len(x["candidates"]) for x in records),
                "strict_labels": {s: len(a) for s, a in sf.items()},
                "ties_omitted": sum(r["winner"] is None for r in records),
                "controller": "CurriculumController",
            },
            indent=2,
        )
        + "\n",
    )


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--train-per-family", type=int, default=80)
    p.add_argument("--dev-count", type=int, default=12)
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--export-only", action="store_true")
    args = p.parse_args(argv)
    if min(args.workers, args.train_per_family, args.dev_count) < 1:
        p.error("positive workers and split sizes required")
    cache = args.out / "cache"
    cache.mkdir(parents=True, exist_ok=True)
    sig = signature()
    jobs = assign(args.train_per_family, args.dev_count)
    if not args.export_only:
        with ProcessPoolExecutor(max_workers=args.workers) as pool:
            futures = [pool.submit(job, (*a, str(cache), sig)) for a in jobs]
            for n, r in enumerate(as_completed(futures), 1):
                r.result()
                if n == 1 or n % 10 == 0:
                    print(f"Scored {n}/{len(jobs)} boards", flush=True)  # noqa: T201
    export(args.out, jobs, sig)
    print((args.out / "generation.json").read_text(), flush=True)  # noqa: T201


if __name__ == "__main__":
    main()
