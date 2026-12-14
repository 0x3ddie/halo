"""Summarize each split separately and verify fresh development raids via Episode."""

from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import mean
import json
import sys

from .expert import army, sources
from .expert_export import stats
from .expert_verify import replay
from .robust_cpu import HOLD, OTHERS, RANK, SCREEN, choose, combined, read, shortlist
from .site.scripts.suite_policy import TROOPS, COST, groups, pack
from .transfer_report import paired


def signature(g):
    load = army(g)
    gr = groups(load)
    order = [gr[i]["unit"] == "minion" if i < 2 else gr[i] for i in g[20:27]]
    return (g[3:20], order, g[27:])


def summarize(out, split):
    data = defaultdict(list)
    winners = Counter()
    counts = Counter()
    gains = []
    star_gains = []
    records = []
    checks = []
    for x in sources(split):
        k = x["slug"]
        screening = combined(out, x)
        ranked = read(out, "rank", x, 8, 4)
        assert [g for g, v in ranked] == shortlist(screening)
        final = read(out, "hold", x, 3)
        assert [g for g, v in final] == choose(screening, ranked)
        for name, (g, ys) in zip(["expert", "previous", "electro_free"], final, strict=True):
            data[name].extend(ys)
            assert len(ys) == len(HOLD)
            if name == "electro_free":
                assert 9 not in (g[0], g[2], g[3])
        (winner, fresh), (prev, control), _ = final
        troops = army(winner)["army"]
        winners[max(troops, key=lambda t: troops[t] * COST[TROOPS.index(t)])] += 1
        counts[sum(y[0] == 3 for y in fresh)] += 1
        gains.append(mean(int(a[0] == 3) - int(b[0] == 3) for a, b in zip(fresh, control)))
        star_gains.append(mean(a[0] - b[0] for a, b in zip(fresh, control)))
        rows = {tuple(g): ys for g, ys in screening}
        score = rows[tuple(winner)] + next(ys for g, ys in ranked if g == winner)
        data["selection"].extend(score)
        records.append(
            dict(slug=k, winner=winner, selection=score, fresh=fresh, previous=control, electro_free=final[2][1])
        )
        if split == "dev":
            for seed, y in zip(HOLD, fresh, strict=True):
                checks.append((x, dict(winner=winner, plan=winner[15:28] + [22, 22] * 9), seed, y, True))
        for i in range(16, 36, 5):
            matched = screening[i : i + 5]
            assert [g[0] for g, y in matched] == [9, *OTHERS]
            assert all(signature(g) == signature(matched[0][0]) for g, y in matched)
            for g, ys in matched:
                data["matched/" + TROOPS[g[0]]].extend(ys)
        (g, seeds), probes = json.loads((out / "probe" / (k + ".json")).read_text())
        assert tuple(seeds) == SCREEN and g == prev and probes["same"] == screening[0][1]
        for name, ys in probes.items():
            data["probe/" + name].extend(ys)
        (gs, seeds), results = json.loads((out / "shared" / (k + ".json")).read_text())
        assert tuple(seeds) == SCREEN and gs == [g for g, y in screening[16:21]]
        for (g, ys), delayed in zip(screening[16:21], results, strict=True):
            data["template/" + TROOPS[g[0]]].extend(ys)
            data["shared/" + TROOPS[g[0]]].extend(delayed)
    (out / (split + "-strategies.jsonl")).write_text("".join(pack(r) + "\n" for r in records))
    return dict(
        scores={k: stats(v) for k, v in data.items()},
        families=winners,
        triples_per_map=counts,
        per_seed=[stats([r["fresh"][i] for r in records]) for i in range(len(HOLD))],
        triple_rate=paired([mean(y[0] == 3 for y in r["fresh"]) for r in records]),
        paired_triple_gain=paired(gains),
        paired_star_gain=paired(star_gains),
    ), checks


if __name__ == "__main__":
    out = Path(sys.argv[1])
    report = {"screen": SCREEN, "rank": RANK, "fresh": HOLD}
    for split in ["train", "dev"]:
        report[split], checks = summarize(out, split)
        print(split, report[split]["scores"]["expert"], report[split]["scores"]["previous"])
    (out / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    with ProcessPoolExecutor(6) as workers:
        print(sum(workers.map(replay, checks)), "fresh dev raids replayed")
