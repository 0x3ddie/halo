"""CPU-only strategy search in the same legal action space used by Inkling."""

import hashlib
import json
import random
from pathlib import Path

from .army_search import EXTRA
from .army_sft import DRAFTS, CurriculumController, StrategicRaid, decode
from .published_meta import published
from .site.scripts.suite_policy import COST, TROOPS, groups

ROOT = Path(__file__).with_name("transfer")
SEARCH = 8101
VALID = (8102, 8103)
FRESH = (8211, 8212, 8213)


def sources(split):
    if split not in ("train", "dev"):
        raise ValueError("only train and dev allowed")
    path = ROOT / (split + "-maps.json")
    assert (
        hashlib.sha256(path.read_bytes()).hexdigest() == json.loads((ROOT / "checksums.json").read_text())[path.name]
    )
    rows = json.loads(path.read_text())
    assert len(rows) == (80 if split == "train" else 12)
    return rows


def army(g):
    return decode(dict(phase="army"), g[:15])


def default(d, side):
    first = groups(army(d))[0]["unit"]
    k = int(first in ("minion", "rocket_balloon"))
    return d + [side, 2, side, 2, 7, k, 2, 1 - k, 3, 4, 5, 6, 4, 0]


def baseline():
    return [default(d, s) for d in DRAFTS for s in range(4)]


def draft(r):
    d = r.choice(DRAFTS + EXTRA).copy()
    if r.random() < 0.45:
        a = r.choice([9, 9, 7, 6, 33, 25, 27, 22, 40, 10, 42, 32, 48, 20])
        b = r.choice([k for k in [9, 7, 6, 33, 25, 27, 22, 10, 24, 26, 3, 15, 16, 8] if k != a])
        n = max(1, int((352 - COST[b]) * r.uniform(0.58, 1.0) / COST[a]))
        d[:3] = [a, n, b]
    d[3] = r.choice([9, 9, 6, 7, 18, 25, 33, 22])
    d[4] = r.choice([6, 6, 5, 0, 2, 4, 3])
    d[5] = r.choice([0, 0, 0, 1, 2, 3])
    d[6] = r.choice([0, 0, 1, 2])
    if r.random() < 0.7:
        d[7:] = r.sample(range(6), 4) + r.sample(range(12), 4)
    return d


def sample(r):
    d = draft(r)
    s = r.randrange(4)
    order = r.sample(range(7), 7)
    if r.random() < 0.6:
        k = max(range(2), key=lambda i: COST[TROOPS.index(groups(army(d))[i]["unit"])] * groups(army(d))[i]["count"])
        order.remove(k)
        order.insert(r.randrange(3), k)
    return (
        d
        + [
            s,
            r.randrange(5),
            r.choice([s, s, (s + 1) % 4, (s - 1) % 4, r.randrange(4)]),
            r.randrange(5),
            r.randint(2, 7),
        ]
        + order
        + [r.randint(1, 8), r.randrange(3)]
    )


def mutate(r, parent):
    g = parent.copy()
    for _ in range(r.choice([1, 2, 2, 3, 4])):
        op = r.randrange(11)
        if op == 0:
            g[:3] = draft(r)[:3]
        elif op == 1:
            g[3:7] = draft(r)[3:7]
        elif op == 2:
            g[7:15] = draft(r)[7:]
        elif op == 3:
            g[15] = r.randrange(4)
        elif op == 4:
            g[16] = r.randrange(5)
        elif op == 5:
            g[17:19] = [r.randrange(4), r.randrange(5)]
        elif op == 6:
            g[19] = r.randint(1, 7)
        elif op == 7:
            g[27] = r.randint(1, 8)
        elif op == 8:
            g[28] = r.randrange(3)
        else:
            i, j = r.sample(range(20, 27), 2)
            g[i], g[j] = g[j], g[i]
    return g


class FastRaid(StrategicRaid):
    def observe(self):
        return None


def target(o, spell, mode):
    ctrl = CurriculumController()
    pt = ctrl.spell_target(spell, o) or (22, 22)
    if mode == 0:
        return pt
    units = [u for u in o["units"] if u["hp"] > 0]
    if not units:
        return pt

    def d(a, b):
        return (a["x"] - b["x"]) ** 2 + (a["y"] - b["y"]) ** 2

    core = max(units, key=lambda u: sum(v["hp"] for v in units if d(u, v) <= 25))
    if spell in ("freeze", "lightning", "poison"):
        defs = [b for b in o["buildings"] if b["hp"] > 0 and b["dps"] > 0]
        if not defs:
            return pt
        best = max(
            defs,
            key=lambda b: sum(v["dps"] for v in defs if d(b, v) <= 12) / (1 + d(b, core) / (90 if mode == 2 else 30)),
        )
        return (best["x"], best["y"])
    return tuple(round(core[k] * (1 if mode == 1 else 0.75) + (0 if mode == 1 else 5.5)) for k in ("x", "y"))


def run(layout, g, seed, static=None, *, raid_type=FastRaid):
    load = army(g)
    env = raid_type(layout, load, seed)
    plan = g[15:28] + [22, 22] * 9 if static is None else static.copy()
    actions = decode(dict(phase="plan", state=dict(loadout=load)), plan)["actions"]
    j = 13
    while not env.done:
        a = actions[env.ticks] if env.ticks < len(actions) else {"type": "wait"}
        if a["type"] == "cast" and static is None:
            x, y = target(StrategicRaid.observe(env), a["spell"], g[28])
            a.update(x=x, y=y)
            plan[j : j + 2] = [x, y]
            j += 2
        env.step(a)
    result = env.result()
    return [result["stars"], result["destruction_pct"]], plan


def score_batch(x, genomes, seed=SEARCH):
    layout = published(x)
    return [run(layout, g, seed)[0] for g in genomes]


def initial(x, n=64):
    r = random.Random("cpu-v1/" + x["slug"])
    gs = baseline()
    while len(gs) < n:
        g = sample(r)
        if g not in gs:
            gs.append(g)
    return gs
