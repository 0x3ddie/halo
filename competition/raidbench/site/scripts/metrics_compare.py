"""Create a mismatch control for the ClashBench entry benchmark or compare two submissions."""
import argparse
import json
import random
from pathlib import Path

from score import score

ROOT = Path(__file__).resolve().parent


def controls():
    records = [json.loads(row) for row in (ROOT / "prompts.jsonl").read_text().splitlines()]
    ids = [r["case_id"] for r in records]
    if len(set(ids)) != 12 or len(ids) != 12:
        raise ValueError("Expected 12 different cases")
    # One reproducible 12-cycle. No case receives its own scout.
    order = list(range(12))
    random.Random(247).shuffle(order)
    shifted = dict(zip(order, order[1:] + order[:1]))
    for i, record in enumerate(records):
        yield {"case_id": record["case_id"], "messages": records[shifted[i]]["messages"]}


def compare(correct_file, shuffled_file):
    def read_answers(file):
        return score(ROOT / "entry.csv", ROOT / "prompts.jsonl", file)

    a, b = read_answers(correct_file), read_answers(shuffled_file)
    keys = ("valid", "invalid", "missing", "mean_stars", "mean_destruction_pct")
    return {
        "true_scout": {k: a[k] for k in keys},
        "shuffled_scout": {k: b[k] for k in keys},
        "true_minus_shuffled": {
            "stars": a["mean_stars"] - b["mean_stars"],
            "destruction_points": a["mean_destruction_pct"] - b["mean_destruction_pct"],
        },
        "pairs": [
            {"case_id": u["case_id"], "true_side": u["side"], "shuffled_side": v["side"],
             "star_delta": u["stars"] - v["stars"],
             "destruction_point_delta": u["destruction_pct"] - v["destruction_pct"]}
            for u, v in zip(a["rows"], b["rows"])
        ]
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    modes = cli.add_subparsers(dest="mode", required=True)
    generate = modes.add_parser("shuffle", help="Write blinded mismatched scout prompts")
    generate.add_argument("output", type=Path)
    grade = modes.add_parser("compare", help="Compare true and shuffled submission JSONL files")
    grade.add_argument("correct_file", type=Path)
    grade.add_argument("shuffled_file", type=Path)
    args = cli.parse_args()
    try:
        if args.mode == "shuffle":
            rows = list(controls())
            with args.output.open("x", encoding="utf-8") as file:
                for record in rows:
                    file.write(json.dumps(record, separators=(",", ":")) + "\n")
        else:
            print(json.dumps(compare(args.correct_file, args.shuffled_file), indent=2))
    except (OSError, ValueError) as ex:
        cli.error(str(ex))
