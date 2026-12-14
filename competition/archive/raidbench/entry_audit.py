"""Verify joins, rewards, action labels and train-only split without generating any evaluation maps."""

import hashlib
import json
import sys
from collections import Counter
from pathlib import Path
from .entry_dataset import COUNT, SIDES, START, SPLITS
from .draft_dataset import safe_assignment


def check(folder):
    summary = json.loads((folder / "generation.json").read_text())
    for name, digest in summary["sha256"].items():
        if hashlib.sha256((folder / name).read_bytes()).hexdigest() != digest:
            raise ValueError(f"checksum mismatch in {name}")

    def rows(name):
        with (folder / (name + ".jsonl")).open() as stream:
            for line in stream:
                yield json.loads(line)

    matched = iter(rows("train-grpo-matched"))
    seen = set()
    sft = iter(rows("train-sft"))
    labels = Counter()
    for i, (score, origin, g) in enumerate(zip(rows("scores"), rows("origins"), rows("train-grpo"), strict=True)):
        seed = START + i
        family = SPLITS["train"][i % 3]
        safe_assignment("train", family, seed)
        assert score["seed"] == origin["seed"] == seed and score["family"] == origin["family"] == family
        assert origin["grpo_line"] == i + 1 and set(g) == {"prompt", "completions", "rewards"}
        assert [x["role"] for x in g["prompt"]] == ["system", "user"]
        text = json.dumps(g["prompt"], separators=(",", ":"), ensure_ascii=False)
        digest = hashlib.sha256(text.encode()).hexdigest()
        assert digest == origin["scout_sha256"] and digest not in seen
        seen.add(digest)
        user = json.loads(g["prompt"][1]["content"])
        assert set(user) == {"coordinates", "scout", "army", "entry_tiles"}
        assert len(g["rewards"]) == len(g["completions"]) == 4
        for side, completion, reward in zip(SIDES, g["completions"], g["rewards"], strict=True):
            assert completion == [{"role": "assistant", "content": side}]
            stars, pct = score["scores"][side]
            assert abs(reward - stars - pct / 101) < 1e-12
            assert user["entry_tiles"][side] == user["scout"]["deployment_zones"][side][2]
        winners = [s for s in SIDES if score["scores"][s] == max(score["scores"].values())]
        assert winners == origin["winners"]
        if len(winners) == 1:
            assert next(matched) == g
            answer = winners[0]
            assert next(sft)["messages"] == g["prompt"] + [{"role": "assistant", "content": answer}]
            labels[answer] += 1
            assert origin["sft_line"] == sum(labels.values())
        else:
            assert origin["sft_line"] is None
    assert next(matched, None) is None
    assert next(sft, None) is None and len(seen) == COUNT and labels == summary["sft_labels"]
    print(
        "Verified",
        len(seen),
        "unique training scouts,",
        len(seen) * 4,
        "rewards,",
        sum(labels.values()),
        "strict labels",
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("audit requires assertions")
    check(Path(sys.argv[1]))
