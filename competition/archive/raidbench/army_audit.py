"""Verify train-only provenance, public observations, legal choices and winning labels."""

import json
import sys
from collections import Counter
from pathlib import Path
from .army_search import DRAFTS, EXTRA, FAMILIES
from .army_sft import pack, prompt, decode, strategy_map, StrategicRaid, scouting
from .unified import Episode


def geometry(messages):
    buildings = json.loads(messages[1]["content"].splitlines()[0])["buildings"]
    return frozenset(tuple(x[:3]) for x in buildings)


def audit(root):
    dev = [geometry(prompt(Episode("army", i).observe())) for i in range(1, 13)]
    rows = [json.loads(line) for line in (root / "final.jsonl").read_text().splitlines()]
    assert len(rows) == 192
    seen = set()
    overlap = 0
    data = []
    for i, r in enumerate(rows):
        seed = 2100000 + 10 * i
        assert r["seed"] == seed and r["family"] == FAMILIES[i % 3]
        layout = strategy_map(r["family"], seed)
        assert len(r["scores"]) == 7
        winner = max(range(7), key=lambda j: r["scores"][j])
        assert winner == r["best"]
        choices = DRAFTS + EXTRA
        targets = [(dict(phase="army", state=scouting(layout, seed)), choices[winner])]
        for k in sorted({0, winner}):
            army = decode(dict(phase="army"), choices[k])
            plans = r["plans"][str(k)]
            assert len(plans) == 2
            targets.append(
                (
                    dict(phase="plan", state=StrategicRaid(layout, army, seed).observe()),
                    max(plans, key=lambda x: x[0])[1],
                )
            )
        for (v, label), row in zip(targets, r["labels"], strict=True):
            decode(v, label)
            assert row["messages"] == prompt(v) + [dict(role="assistant", content=pack(label))]
            data.append(pack(row))
        g = geometry(r["labels"][0]["messages"])
        assert g not in seen
        seen.add(g)
        overlap = max(overlap, max(len(g & d) / len(g | d) for d in dev))
    assert overlap < 0.8 and (root / "train-sft.jsonl").read_text() == "\n".join(data) + "\n"
    stats = dict(
        boards=len(seen),
        examples=len(data),
        families=Counter(x["family"] for x in rows),
        winners=Counter(x["best"] for x in rows),
        max_dev_geometry_jaccard=overlap,
    )
    print(stats)
    (root / "checks.json").write_text(json.dumps(stats, indent=2) + "\n")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("enable assertions")
    audit(Path(sys.argv[1]))
