"""Check scored training exports and their canonical SFT conversations without opening the frozen test maps."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from collections import Counter
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path

from .layouts import FAMILIES
from .strategy_maps import strategy_map
from .strategy_rules import RULESET, validate_loadout
from .strategy_runner import scouting

MANIFEST = Path(__file__).parent / "experiments" / "draft-v1" / "manifest.json"
MANIFEST_SHA256 = "488060a8e499cddc192c51d065d8c9dd38a0c88113dd51bebfdc48dd08028a7a"
DEMO_SEEDS = {0, 1, 2, 3, 41, 42, 43}
CONTROLLER = "CurriculumController"
NEAR_BUILDING_FRACTION = 0.9


def require(ok, explanation):
    if not ok:
        raise ValueError(explanation)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def sha(value):
    return hashlib.sha256(value).hexdigest()


def read_rows(path):
    with path.open() as stream:
        for line_no, line in enumerate(stream, 1):
            try:
                yield json.loads(line)
            except ValueError as exc:
                raise ValueError(f"{path.name} line {line_no}: {exc}") from exc


def public_geometry(layout):
    return {
        "size": [layout["width"], layout["height"]],
        "buildings": sorted([b["kind"], *b["footprint"]] for b in layout["buildings"]),
        "walls": sorted(layout["walls"]),
    }


def transform_buildings(buildings, width, height):
    """Eight square-grid symmetries, using footprint rectangles rather than just centers."""
    forms = [set() for _ in range(8)]
    for kind, x0, y0, w0, h0 in buildings:
        for mirror in range(2):
            x, y = (width - x0 - w0 if mirror else x0), y0
            w, h, W, H = w0, h0, width, height
            for turn in range(4):
                forms[mirror * 4 + turn].add((kind, x, y, w, h))
                x, y, w, h, W, H = H - y - h, x, h, w, H, W
    return tuple(frozenset(s) for s in forms)


@dataclass
class Board:
    label: str
    split: str
    geometry_hash: str
    forms: tuple


def compare_geometry(boards):
    """Fraction of identical typed footprints after the best rotation or reflection.

    Shared family wall templates alone cannot trigger a near match. Walls are included
    in the independent exact-duplicate test. No alignment by free translation is used.
    """
    seen = set()
    for board in boards:
        require(
            board.geometry_hash not in seen,
            f"duplicate public geometry at {board.label}",
        )
        seen.add(board.geometry_hash)
    peak, closest, counts = {}, {}, Counter()
    for a, b in combinations(boards, 2):
        group = "/".join(sorted([a.split, b.split]))
        denom = max(len(a.forms[0]), len(b.forms[0]))
        fraction = max(len(a.forms[0] & f) for f in b.forms) / denom
        counts[group] += 1
        if group not in peak or fraction > peak[group]:
            peak[group], closest[group] = fraction, [a.label, b.label]
        require(
            fraction < NEAR_BUILDING_FRACTION,
            f"near-duplicate boards {a.label} and {b.label}: {fraction:.1%}",
        )
    return {
        "public_geometry_hashes": len(seen),
        "definition": "Matching building kinds and footprint rectangles / larger building count, maximized over all 8 square symmetries. Walls are included in the exact hash.",
        "near_duplicate_threshold": NEAR_BUILDING_FRACTION,
        "near_duplicates": 0,
        "comparisons": {
            k: {
                "pairs": counts[k],
                "highest_similarity": round(v, 5),
                "closest_boards": closest[k],
            }
            for k, v in sorted(peak.items())
        },
    }


def reserved():
    raw = MANIFEST.read_bytes()
    require(
        sha(raw) == MANIFEST_SHA256,
        "frozen 40-board manifest no longer has its original digest",
    )
    data = json.loads(raw)
    rows = data["assignments"]
    seeds, families = {r["map_seed"] for r in rows}, {r["family"] for r in rows}
    require(
        len(seeds) == len(rows) == 40 and families == set(FAMILIES["test"]),
        "invalid frozen assignments",
    )
    return seeds, families


def guard_assignment(row, frozen_seeds, frozen_families):
    split, family, seed = row["split"], row["family"], row["seed"]
    require(split in ("train", "dev"), f"forbidden split {split}")
    require(
        family in FAMILIES[split] and family not in frozen_families,
        f"forbidden family {family} for {split}",
    )
    require(
        type(seed) is int and seed not in DEMO_SEEDS and seed not in frozen_seeds,
        f"reserved or invalid seed {seed}",
    )
    require(
        row["controller"] == CONTROLLER and row["ruleset"] == RULESET,
        "unexpected controller or ruleset",
    )
    return split, family, seed


def checked_winner(row, building_count):
    candidates = row["candidates"]
    require(
        isinstance(candidates, list) and len(candidates) > 1,
        "at least two distinct candidates required",
    )
    ids, drafts, ranks = {}, set(), []
    for c in candidates:
        cid, result, draft = c["id"], c["result"], c["draft"]
        require(
            isinstance(cid, str) and cid and cid not in ids,
            "candidate id is missing or duplicated",
        )
        require(
            validate_loadout(draft) == draft,
            f"candidate {cid} not a normalized legal loadout",
        )
        signature = canonical(draft)
        require(
            signature not in drafts,
            "candidate draft was submitted twice in the same comparison",
        )
        drafts.add(signature)
        stars, n, total = (
            result["stars"],
            result["destroyed"],
            result["total_buildings"],
        )
        require(type(stars) is int and 0 <= stars <= 3, f"invalid star count for {cid}")
        require(
            type(n) is int and type(total) is int and total == building_count and 0 <= n <= total and total > 0,
            f"invalid destroyed/total for {cid}",
        )
        require(result["done"] is True, f"unfinished candidate {cid}")
        require(
            math.isclose(result["destruction_pct"], 100 * n / total, abs_tol=0.00051),
            f"inconsistent percentage for {cid}",
        )
        require(
            0 <= stars - int(2 * n >= total) - int(n == total) <= 1
            and (n > 0 or stars == 0)
            and (n != total or stars == 3),
            f"inconsistent star score for {cid}",
        )
        ids[cid] = draft
        ranks.append(((stars, n), cid))
    top = [cid for score, cid in ranks if score == max(v for v, _ in ranks)]
    expected = top[0] if len(top) == 1 else None
    require(
        row["winner"] == expected,
        "label does not match strict highest-ranked candidate",
    )
    return ids[expected] if expected is not None else None


def audit(folder):
    # Imported lazily so leakage guard and geometry checks also run independently of the wire adapter.
    from . import draft_dataset  # noqa: PLC0415
    from .draft_contract import VERSION, assistant_message, draft_messages, parse_draft  # noqa: PLC0415

    folder = Path(folder)
    frozen_seeds, frozen_families = reserved()
    records = list(read_rows(folder / "scores.jsonl"))
    by_split = {s: iter(read_rows(folder / f"{s}-sft.jsonl")) for s in ["train", "dev"]}
    for row in records:
        # Validate every assignment before any board is instantiated (also rejects contaminated exports).
        guard_assignment(row, frozen_seeds, frozen_families)
    generation = json.loads((folder / "generation.json").read_text())
    require(
        generation["generation_signature"] == draft_dataset.signature(),
        "generation sources differ from current checkout",
    )
    require(
        generation["holdout_manifest_sha256"] == MANIFEST_SHA256
        and generation["contract"] == VERSION
        and generation["controller"] == CONTROLLER,
        "export provenance mismatch",
    )
    declared_origins = list(read_rows(folder / "origins.jsonl"))
    expected_origins = []
    boards, assignments, prompts = [], set(), set()
    winners = {s: Counter() for s in by_split}
    camps = {s: Counter() for s in by_split}
    support = {s: Counter() for s in by_split}
    played, ties, by_family, winner_ids = (
        Counter(),
        Counter(),
        Counter(),
        {s: Counter() for s in by_split},
    )
    for row in records:
        split, family, seed = row["split"], row["family"], row["seed"]
        key, keystr = (family, seed), f"{family}/{seed}"
        try:
            require(key not in assignments, "duplicate assignment")
            assignments.add(key)
            layout = strategy_map(family, seed)
            geometry = public_geometry(layout)
            geom_hash = sha(canonical(geometry).encode())
            require(row["geometry_sha256"] == geom_hash, "published-geometry hash mismatch")
            require(
                geometry["size"][0] == geometry["size"][1],
                "layout must be square for eight-symmetry test",
            )
            boards.append(
                Board(
                    keystr,
                    split,
                    geom_hash,
                    transform_buildings(geometry["buildings"], *geometry["size"]),
                )
            )
            winner = checked_winner(row, len(geometry["buildings"]))
            require(
                {c["id"]: c["draft"] for c in row["candidates"]} == draft_dataset.candidates(seed),
                "candidate set differs from frozen generator",
            )
            played[split] += len(row["candidates"])
            by_family[family] += 1
            if winner is None:
                ties[split] += 1
                continue
            expected_prompt = draft_messages(scouting(layout, seed))
            target = assistant_message(winner)
            label = next(by_split[split], None)
            require(
                label == {"messages": [*expected_prompt, target]},
                "SFT row differs from the canonical public prompt or winner",
            )
            require(
                parse_draft(target["content"]) == winner,
                "assistant answer fails the evaluator decoder",
            )
            prompt_key = sha(canonical(expected_prompt).encode())
            require(prompt_key not in prompts, "duplicate conversation prompt")
            prompts.add(prompt_key)
            winners[split][canonical(winner)] += 1
            camps[split][canonical([winner["army"], winner["squads"]])] += 1
            support[split][canonical({k: v for k, v in winner.items() if k not in ("army", "squads")})] += 1
            winner_ids[split][row["winner"]] += 1
            expected_origins.append(
                {
                    "split": split,
                    "line": sum(winners[split].values()),
                    "family": family,
                    "seed": seed,
                    "geometry_sha256": geom_hash,
                    "winner": row["winner"],
                }
            )
        except (ValueError, TypeError, KeyError) as exc:
            raise ValueError(f"{split} {keystr}: {exc}") from exc
    require(expected_origins == declared_origins, "origin records differ from SFT rows")
    require(
        generation["assignments"] == len(records)
        and generation["scored_raids"] == sum(played.values())
        and generation["ties_omitted"] == sum(ties.values())
        and generation["strict_labels"] == {s: sum(c.values()) for s, c in winners.items()},
        "generation totals mismatch",
    )
    for split, stream in by_split.items():
        require(next(stream, None) is None, f"extra or tied SFT rows in {split}")
        require(sum(winners[split].values()) > 0, f"no strict winners in {split}")
    require(len(winners["train"]) >= 2, "training dataset contains only one unique draft")
    return {
        "controller": CONTROLLER,
        "ruleset": RULESET,
        "generation_signature": generation["generation_signature"],
        "draft_contract": VERSION,
        "verification": "All candidate results checked for score consistency and unique best labels. All canonical prompts rebuilt from permitted scouts and answers round-tripped through the evaluation decoder. This audit does not rerun the recorded teacher raids.",
        "frozen_test": {
            "manifest_sha256": MANIFEST_SHA256,
            "reserved_assignments": len(frozen_seeds),
            "family_overlap": 0,
            "seed_overlap": 0,
            "test_layouts_opened_by_audit": 0,
            "test_geometry_similarity": "Not measured. Only the frozen manifest identifiers were read, so near duplicates with unopened test layouts cannot be ruled out geometrically.",
        },
        "geometry": compare_geometry(boards),
        "map_counts_by_family": dict(sorted(by_family.items())),
        "splits": {
            split: {
                "scored_maps": sum(winners[split].values()) + ties[split],
                "scored_raids": played[split],
                "supervised_rows": sum(winners[split].values()),
                "tied_maps_omitted": ties[split],
                "unique_drafts": len(winners[split]),
                "unique_camp_compositions": len(camps[split]),
                "unique_support_compositions": len(support[split]),
                "most_frequent_full_answer": max(winners[split].values()),
                "winners_by_candidate": dict(winner_ids[split]),
            }
            for split in by_split
        },
        "files_sha256": {
            f: sha((folder / f).read_bytes())
            for f in ("train-sft.jsonl", "dev-sft.jsonl", "scores.jsonl", "origins.jsonl", "generation.json")
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--out", type=Path, help="Write the final verification report as JSON")
    args = parser.parse_args()
    report = audit(args.folder)
    if args.out:
        args.out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(json.dumps({s: [r["supervised_rows"], r["unique_drafts"]] for s, r in report["splits"].items()}))  # noqa: T201


if __name__ == "__main__":
    main()
