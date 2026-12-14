"""Export aligned training rows and check against the public development scouts."""

import hashlib
import json
import sys
from collections import Counter
from pathlib import Path
from .entry_dataset import ARMY, COUNT, KIT, SIDES, START, SPLITS, layout_for, reference, template
from .strategy_runner import scouting

FIELDS = "kind x y hp max_hp dps range targets footprint splash_radius splash_fraction".split()


def pack(o):
    return json.dumps(o, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def prompt(obs):
    buildings = []
    for b in obs["buildings"]:
        item = {k: b[k] for k in FIELDS if k in b}
        if b["id"] in obs["defense_state"]["facings"]:
            item["facing_degrees"] = obs["defense_state"]["facings"][b["id"]]
        buildings.append(item)
    scout = dict(
        width=obs["width"],
        height=obs["height"],
        buildings=buildings,
        walls=obs["walls"],
        wall_max_hp=obs["wall_max_hp"],
        deployment_zones=obs["zones"],
        visible_traps=[{k: t[k] for k in ("kind", "x", "y", "status") if k in t} for t in obs["revealed_traps"]],
    )
    user = dict(
        coordinates=reference["coordinates"],
        scout=scout,
        army=ARMY,
        entry_tiles={s: obs["zones"][s][2] for s in SIDES},
    )
    return [template[0], dict(role="user", content=pack(user))]


def geometry(messages):
    scout = json.loads(messages[1]["content"])["scout"]
    return frozenset((b["kind"], *b["footprint"]) for b in scout["buildings"])


def targets(scores):
    if list(scores) != list(SIDES) or not all(s in range(4) and 0 <= d <= 100 for s, d in scores.values()):
        raise ValueError("expected four legal raid outcomes")
    best = max(scores.values())
    winners = [s for s in SIDES if scores[s] == best]
    return winners, [stars + damage / 101 for stars, damage in scores.values()]


def export(out):
    rows = [json.loads(line) for line in (out / "scores.jsonl").read_text().splitlines()]
    if len(rows) != COUNT:
        raise ValueError("incomplete simulation matrix")
    boards = [geometry(json.loads(row)["messages"]) for row in KIT.read_text().splitlines()]
    if len(boards) != 12:
        raise ValueError("expected development scouts")
    labels = Counter()
    families = Counter()
    highest = 0
    completions = [[dict(role="assistant", content=s)] for s in SIDES]
    with (
        (out / "train-sft.jsonl").open("w") as sft,
        (out / "train-grpo.jsonl").open("w") as grpo,
        (out / "origins.jsonl").open("w") as origins,
        (out / "train-grpo-matched.jsonl").open("w") as matched,
    ):
        for i, r in enumerate(rows):
            seed = START + i
            family = SPLITS["train"][i % 3]
            if (r["seed"], r["family"]) != (seed, family):
                raise ValueError("unexpected assignment")
            messages = prompt(scouting(layout_for("train", family, seed), seed))
            geo = geometry(messages)
            if len(geo) != 91:
                raise ValueError("incomplete geometry")
            overlap = max(len(geo & prev) for prev in boards)
            if overlap >= 82:
                raise ValueError("near duplicate layout")
            highest = max(highest, overlap)
            boards.append(geo)
            winners, rewards = targets(r["scores"])
            families[family] += 1
            group = pack(dict(prompt=messages, completions=completions, rewards=rewards))
            print(group, file=grpo)
            line = None
            if len(winners) == 1:
                print(group, file=matched)
                winner = winners[0]
                labels[winner] += 1
                print(pack(dict(messages=messages + completions[SIDES.index(winner)])), file=sft)
                line = sum(labels.values())
            print(
                pack(
                    dict(
                        seed=seed,
                        family=family,
                        grpo_line=i + 1,
                        sft_line=line,
                        winners=winners,
                        scout_sha256=hashlib.sha256(pack(messages).encode()).hexdigest(),
                    )
                ),
                file=origins,
            )
    files = ["train-grpo-matched.jsonl", "train-sft.jsonl", "train-grpo.jsonl", "origins.jsonl", "scores.jsonl"]
    info = dict(
        families=families,
        boards=COUNT,
        raids=COUNT * 4,
        grpo_groups=COUNT,
        sft_examples=sum(labels.values()),
        sft_labels=labels,
        tied_boards=COUNT - sum(labels.values()),
        max_matching_buildings=highest,
        sha256={k: hashlib.sha256((out / k).read_bytes()).hexdigest() for k in files},
    )
    (out / "generation.json").write_text(json.dumps(info, indent=2) + "\n")
    print(info)


if __name__ == "__main__":
    export(Path(sys.argv[1]))
