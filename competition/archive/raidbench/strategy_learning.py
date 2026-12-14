"""Matched composition preferences. Keeping layout, resources and controller fixed isolates the draft."""

import argparse
import json
from itertools import combinations
from pathlib import Path

from .layouts import FAMILIES
from .strategy_maps import strategy_map
from .draft_contract import assistant_message, draft_messages
from .strategy_runner import candidate_loadouts, run_strategy, scouting


def compare(family, seed):
    choices = candidate_loadouts()
    return {name: run_strategy(family, seed, loadout=pack, frames=False)["result"] for name, pack in choices.items()}


def preferences(family, seed, scores):
    if family not in FAMILIES["train"]:
        raise ValueError("only training families may produce training labels")
    drafts = candidate_loadouts()
    prompt = draft_messages(scouting(strategy_map(family, seed), seed))
    pairs = []
    for a, b in combinations(sorted(scores), 2):

        def score(k):
            return (scores[k]["stars"], scores[k]["destruction_pct"])

        if score(a) == score(b):
            continue
        best, worst = (a, b) if score(a) > score(b) else (b, a)

        def answer(k):
            return [assistant_message(drafts[k])]

        pairs.append({"prompt": prompt, "chosen": answer(best), "rejected": answer(worst)})
    return pairs


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--seeds", type=int, nargs="+", default=[0])
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    report = []
    pairs = []
    sft = []
    for split in ["train", "dev", "test"]:
        for family in FAMILIES[split]:
            for seed in args.seeds:
                results = compare(family, seed)
                report.append({"split": split, "family": family, "seed": seed, "results": results})
                if split == "train":
                    rows = preferences(family, seed, results)
                    pairs.extend(rows)
                    ranked = sorted(
                        results, key=lambda k: (results[k]["stars"], results[k]["destruction_pct"]), reverse=True
                    )
                    best = ranked[0]
                    if rows and (results[best]["stars"], results[best]["destruction_pct"]) != (
                        results[ranked[1]]["stars"],
                        results[ranked[1]]["destruction_pct"],
                    ):
                        sft.append(
                            {
                                "messages": rows[0]["prompt"]
                                + [assistant_message(candidate_loadouts()[best])]
                            }
                        )
    for name, rows in [("train-preferences.jsonl", pairs), ("train-sft.jsonl", sft)]:
        (args.out / name).write_text("".join(json.dumps(r, separators=(",", ":")) + "\n" for r in rows))
    (args.out / "scores.json").write_text(json.dumps(report, indent=2) + "\n")
    print(  # noqa: T201 - CLI output
        f"{len(report)} matched map/seed comparisons; {len(pairs)} strict training preferences; {len(sft)} unique-best demonstrations"
    )


if __name__ == "__main__":
    main()
