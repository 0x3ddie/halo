"""Local paired audit. No inference, network, test-split access or policy selection."""

import json
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from .expert import FastRaid, published, run, sources
from .expert_export import stats
from .expert_verify import replay
from .robust_cpu import HOLD
from .strategy_rules import RULESET


class Instant(FastRaid):
    dragon_windup = 0


class Short(FastRaid):
    dragon_windup = 1


class Spread(FastRaid):
    """Fixed sensitivity control. Preserve cast times and deploy the main group over three slots."""

    def step(self, a):
        if a.get("type") == "deploy" and a.get("unit") == "electro_dragon" and a["count"] >= 3:
            n = a["count"]
            slots = sorted(range(5), key=lambda i: (abs(i - a["slot"]), i))[:3]
            groups = [
                dict(side=a["side"], slot=slot, count=num)
                for slot, num in zip(slots, [n - 2 * (n // 3), n // 3, n // 3])
            ]
            a = dict(type="deploy_split", unit=a["unit"], groups=groups)
        return super().step(a)


def score(job):
    x, g, s = job
    layout = published(x)
    score, plan = run(layout, g, s)
    replay((x, dict(winner=g, plan=plan), s, score, True))
    return [
        score,
        run(layout, g, s, raid_type=Instant)[0],
        run(layout, g, s, raid_type=Short)[0],
        run(layout, g, s, raid_type=Spread)[0],
    ]


def audit(file):
    dev = sources("dev")
    policies = [json.loads(line) for line in file.read_text().splitlines()]
    assert [p["slug"] for p in policies] == [x["slug"] for x in dev]
    jobs = [(x, p["winner"], s) for x, p in zip(dev, policies, strict=True) for s in HOLD]
    with ProcessPoolExecutor(6) as workers:
        results = list(workers.map(score, jobs))
    report = dict(
        ruleset=RULESET,
        seeds=HOLD,
        layouts=len(dev),
        replayed=len(results),
        previous=stats([y for p in policies for y in p["fresh"]]),
        modes=Counter(
            b["defId"] + "/" + b.get("mode", "unspecified")
            for x in dev
            for b in x["buildings"]
            if b["defId"] in ("guardian-shrine", "x-bow", "inferno-tower", "spell-tower", "hero-banner")
        ),
    )
    for j, key in enumerate(("current", "instant", "one_second", "spread")):
        report[key] = stats([row[j] for row in results])
    return report


if __name__ == "__main__":
    print(json.dumps(audit(Path(sys.argv[1])), indent=2))
