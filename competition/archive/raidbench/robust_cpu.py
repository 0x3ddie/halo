"""Multi-seed racing and matched composition controls on the locked CPU simulator."""

import json
import random
import sys
from pathlib import Path

from .expert import published, run, sources
from .expert_export import pool, selection
from .expert_select import features, mean_score, neighbors, top
from .site.scripts.suite_policy import COST

SCREEN = (9011, 9012, 9013)
RANK = (9021, 9022, 9023, 9024, 9025)
HOLD = (9101, 9102, 9103, 9104, 9105)
# Ordinary dragons, super dragons, dragon riders, inferno dragons.
OTHERS = (6, 33, 7, 20)


def replace_main(parent, unit):
    g = parent.copy()
    g[:3] = [unit, (352 - COST[24]) // COST[unit], 24]
    if g[3] == 9:
        g[3] = 6
    if unit == 33:
        # Sorted groups place minions before super dragons, unlike all other controls.
        g[20:27] = [1 - k if k in (0, 1) else k for k in g[20:27]]
    return g


def proposals(old, x, policy):
    k = x["slug"]
    last = selection(old, k)["expert"]["winner"]
    rows = pool(old, k)
    prior = neighbors(policy, k, features(x))
    candidates = [last, *[g for g, y in top(rows, 12)], *prior]
    out = []
    for g in candidates:
        if g not in out:
            out.append(g)
        if len(out) == 16:
            break
    # Four shared attack templates with matched siege, CC, spells, heroes and pets.
    # Only change the main family and residual minions in each block.
    pairs = []
    for g in [last, prior[0], prior[1], prior[2]]:
        # Preserve the original raw block for exact resume. The refine stage
        # replaces super-dragon schedules before comparison or final selection.
        raw = [replace_main(g, unit) for unit in (9, *OTHERS)]
        raw[2][20:27] = g[20:27]
        pairs.extend(raw)
    assert len(out) == 16 and out[0] == last
    return out + pairs


def worker_impl(x, arg):
    seeds, genomes = arg
    layout = published(x)
    return [[run(layout, g, seed)[0] for seed in seeds] for g in genomes]


def jobs(out, name, tasks):
    from .expert_cpu import execute

    execute(out, name, tasks)


def blocks(x, seeds, gs, size=8):
    return [(x["slug"] + "-" + str(i), ("race", x, (seeds, gs[i : i + size]))) for i in range(0, len(gs), size)]


def read(out, phase, x, n, size=8):
    rows = []
    for i in range(0, n, size):
        (seeds, gs), scores = json.loads((out / phase / (x["slug"] + "-" + str(i) + ".json")).read_text())
        assert tuple(seeds) == {"screen": SCREEN, "refine": SCREEN, "rank": RANK, "hold": HOLD}[phase]
        assert len(gs) == len(scores) and all(len(a) == len(seeds) for a in scores)
        rows.extend(zip(gs, scores))
    assert len(rows) == n
    return rows


def quality(scores):
    return (sum(y[0] == 3 for y in scores), *mean_score(scores))


def best(rows, n):
    seen = set()
    out = []
    for g, scores in sorted(rows, key=lambda r: quality(r[1]), reverse=True):
        if tuple(g) not in seen:
            seen.add(tuple(g))
            out.append(g)
        if len(out) == n:
            break
    return out


def refine(x, rows):
    # Correct the four original super-dragon schedules, then search around both
    # the unrestricted and electro-free leaders using the same three screen seeds.
    corrected = [replace_main(g, 33) for g, ys in rows[16::5]]
    filtered = [r for r in rows if r[0][0] != 33 or r in rows[:16]]
    main = best(filtered, 4)
    alts = best([r for r in filtered if 9 not in (r[0][0], r[0][2], r[0][3])], 3)
    rng = random.Random("robust-v1/" + x["slug"])
    seen = {tuple(g) for g, y in rows + [(g, None) for g in corrected]}
    new = []
    for i in range(20):
        parents = main if i < 14 else alts
        while True:
            g = parents[i % len(parents)].copy()
            j = rng.choice([4, 5, 6, 16, 19, 27, 27, 28, 28, 20, 20])
            if j == 20:
                a, b = rng.sample(range(20, 27), 2)
                g[a], g[b] = g[b], g[a]
            else:
                g[j] = rng.choice(
                    {
                        4: [0, 2, 4, 5, 6],
                        5: [0, 1, 2, 3],
                        6: [0, 1, 2],
                        16: list(range(5)),
                        19: list(range(1, 8)),
                        27: list(range(1, 9)),
                        28: [0, 1, 2],
                    }[j]
                )
            if tuple(g) not in seen:
                seen.add(tuple(g))
                new.append(g)
                break
    return corrected + new


def combined(out, x):
    rows = read(out, "screen", x, 36)
    extra = read(out, "refine", x, 24)
    for i in range(4):
        rows[18 + i * 5] = extra[i]
    return rows + extra[4:]


def shortlist(rows):
    main = best(rows, 6)
    others = best([r for r in rows if 9 not in (r[0][0], r[0][2], r[0][3])], 2)
    return main + others


def choose(screen, rank):
    scores = {tuple(g): ys for g, ys in screen}
    joined = [(g, scores[tuple(g)] + ys) for g, ys in rank]
    return [best(joined, 1)[0], screen[0][0], best(joined[6:], 1)[0]]


def main(old, out, phase):
    from .expert_cpu import app
    import modal

    train, dev = sources("train"), sources("dev")
    src = train + dev
    policy = json.loads((old / "policy-4.json").read_text())
    assert set(policy) == {x["slug"] for x in train} and not set(policy) & {x["slug"] for x in dev}
    with modal.enable_output(), app.run():
        if phase == "screen":
            jobs(out, "screen", [t for x in src for t in blocks(x, SCREEN, proposals(old, x, policy))])
        elif phase == "probe":
            jobs(
                out,
                "probe",
                [(x["slug"], ("probe", x, (selection(old, x["slug"])["expert"]["winner"], SCREEN))) for x in src],
            )
        elif phase == "refine":
            jobs(out, "refine", [t for x in src for t in blocks(x, SCREEN, refine(x, read(out, "screen", x, 36)))])
        elif phase == "shared":
            tasks = []
            for x in src:
                g = read(out, "screen", x, 36)[0][0]
                tasks.append((x["slug"], ("shared", x, ([replace_main(g, k) for k in (9, *OTHERS)], SCREEN))))
            jobs(out, "shared", tasks)
        elif phase == "rank":
            jobs(out, "rank", [t for x in src for t in blocks(x, RANK, shortlist(combined(out, x)), 4)])
        elif phase == "hold":
            tasks = []
            for x in src:
                gs = choose(combined(out, x), read(out, "rank", x, 8, 4))
                tasks.extend(blocks(x, HOLD, gs))
            jobs(out, "hold", tasks)
        else:
            raise ValueError(phase)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3])
