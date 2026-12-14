"""Build a compact, single-token strategy choice. Evaluation returns never enter the worker."""

import json
import sys
from pathlib import Path

from .strategy_training import load_tokenizer
from .transfer_data import pack, published, scouting


def question(x):
    obs = scouting(published(x), 711)
    board = [
        [b["kind"], b["x"], b["y"], b["dps"], b["range"], b["targets"]]
        for b in obs["buildings"]
        if b["dps"] or "town_hall" in b["kind"]
    ]
    return [
        {
            "role": "system",
            "content": "Choose a strategy for a simulated Clash of Clans raid. Maximize stars for taking Town Hall, 50% and 100% destruction. Break ties by destruction. Respond with one integer.",
        },
        {
            "role": "user",
            "content": "IDs 0-3 dragons, 4-7 electro dragons, 8-11 super dragons. Within each group enter from north, east, south, west respectively. Same scripted spell controller. Coordinates 0..43 from top left. Defense kind,x,y,dps,range,targets: "
            + pack(board),
        },
    ]


def prepare(out, tokenizer):
    scores = json.loads((out / "train-scores.json").read_text())
    payload = []
    for split in ["train", "dev", "eval"]:
        for x in json.loads((out / (split + "-maps.json")).read_text()):
            ids = tokenizer.apply_chat_template(
                question(x), tokenize=True, add_generation_prompt=True, return_dict=True
            )["input_ids"]
            ids += [tokenizer.convert_tokens_to_ids(t) for t in ("<|message_model|>", "<|content_text|>")]
            assert (x["slug"] in scores) == (split == "train")
            payload.append(dict(slug=x["slug"], ids=ids, rewards=[s + d / 1000 for s, d in scores.get(x["slug"], [])]))
    assert len({r["slug"] for r in payload}) == 108
    tokens = [tokenizer.encode(str(i), add_special_tokens=False) for i in range(12)]
    assert all(len(t) == 1 for t in tokens)
    print(len(payload), max(len(r["ids"]) for r in payload))
    (out / "menu.json").write_text(
        pack([payload, [t[0] for t in tokens], tokenizer.convert_tokens_to_ids("<|endoftext|>")])
    )


if __name__ == "__main__":
    prepare(Path(sys.argv[1]), load_tokenizer(sys.argv[2] if len(sys.argv) > 2 else None))
