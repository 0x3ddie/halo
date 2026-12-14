"""A numerical, constrained action grammar for base Inkling. No simulator outcomes in model inputs."""

import hashlib, json, math
from collections import Counter
from competition.raidbench.strategy_policy import CATEGORIES
from competition.raidbench.unified import Episode as Episode, TASKS as TASKS, SIDES

SEEDS = (17, 29, 53, 71, 97)
TROOPS = sorted(CATEGORIES["troops"])
COST = [CATEGORIES["troops"][k]["housing"] for k in TROOPS]
SIEGE = sorted(CATEGORIES["siege"])
HEROES = sorted(CATEGORIES["heroes"])
PETS = sorted(CATEGORIES["pets"])
HOME = [
    ["freeze"] * 3 + ["rage"] * 4,
    ["freeze"] * 3 + ["healing"] * 2 + ["rage"] * 2,
    ["lightning"] * 3 + ["rage"] * 4,
    ["freeze", "poison", "haste"] + ["rage", "healing"] * 2,
]
DONATED = [["rage", "rage"], ["healing", "rage"], ["healing", "healing"]]


def spells(load):
    return [
        (src, k)
        for src in ("spells", "cc_spells")
        for k, n in sorted(load[src].items())
        for _ in range(n)
    ]


def groups(load):
    return (
        [dict(type="deploy", unit=k, count=n) for k, n in sorted(load["army"].items())]
        + [dict(type="deploy_siege")]
        + [dict(type="deploy_hero", hero=k) for k in sorted(load["heroes"])]
    )


def pack(x):
    return json.dumps(x, separators=(",", ":"), ensure_ascii=False)


def menu(x):
    return dict(enumerate(x))


def prompt(v, *, paired=False):
    o = v["state"]
    phase = v["phase"]
    board = dict(
        size=[44, 44],
        buildings_columns="kind,x,y,hp,dps,range,targets",
        buildings=[
            [b[k] for k in ("kind", "x", "y", "hp", "dps", "range", "targets")]
            for b in o["buildings"]
            if b["hp"] > 0
        ],
        zones=o["zones"],
        traps=o["revealed_traps"],
    )
    if o.get("defending_heroes"):
        board["hero_banners"]=[[h["x"],h["y"],h.get("mode")] for h in o["defending_heroes"]]
    if any(b.get("mode") for b in o["buildings"]):
        board["defense_modes"]=[[b["x"],b["y"],b["mode"]] for b in o["buildings"] if b.get("mode") and b["hp"]>0]
    if phase in ("army", "plan") or paired:
        board["walls"] = o["walls"]
    if phase in ("adapt", "act"):
        board.update(
            tick=o["ticks"],
            units=[[u["unit"], u["x"], u["y"], round(u["hp"])] for u in o["units"]],
            defenders=o["defenders"],
            reserves=o["strategic_reserves"],
            effects=o["spell_state"],
        )
    if phase == "army":
        board.update(
            troop_and_housing=menu(list(zip(TROOPS, COST))),
            siege=menu(SIEGE),
            hero=menu(HEROES),
            pet=menu(PETS),
            home_spells=menu(HOME),
            cc_spells=menu(DONATED),
        )
        spec = "Draft your army. Output 15 integers in order: first troop ID, count of that troop, second distinct troop ID (fills remaining 352 camp capacity), donated troop ID (fills 60), siege ID, home spell pack ID, donated spell pack ID, four distinct hero IDs, then four distinct pet IDs paired in hero order."
    elif phase == "scout":
        board["probes"] = v["probes"]
        if paired:
            board["loadout"] = o["loadout"]
        spec = "Report Town Hall center x,y, then four defense counts in N,E,S,W order, then the best entry side ID. Count positive DPS buildings with targets air or both within their listed range of each probe (Euclidean center distance inclusive)."
    elif phase == "plan":
        board.update(
            loadout=o["loadout"],
            deployment_groups=menu(groups(o["loadout"])),
            casts=spells(o["loadout"]),
        )
        spec = "Plan the timed raid. Output main side ID, slot (0..4), flank side ID, flank slot, number of groups using main (1..7), then seven different group IDs in deployment order, one per second. Then seconds between spell casts (1..8), followed by nine x,y pairs, one target per listed cast in order. First cast at second 7."
    elif phase == "adapt":
        spec = (
            "Choose x,y for a Freeze spell now. Disable defenses threatening your army."
        )
    else:
        board["scheduled"] = v["scheduled"]
        spec = "Choose whether to keep the scheduled spell target (0) or retarget (1), then output x,y for a new target. Coordinates ignored if keeping."
    return [
        {
            "role": "system",
            "content": "Play a simulated Clash of Clans raid. Earn a star each for Town Hall, 50% and 100%. Maximize stars then destruction. Coordinates 0..43 from top left. Sides 0=N 1=E 2=S 3=W. Respond as one integer array with no prose.",
        },
        {"role": "user", "content": pack(board) + "\n" + spec},
    ]


LENGTH = dict(army=15, scout=7, plan=31, adapt=2, act=3)


def legal(phase, p):
    i = len(p)
    if phase == "army":
        if i == 0:
            return range(len(TROOPS))
        if i == 1:
            return range(1, 351 // COST[p[0]] + 1)
        if i == 2:
            return [
                k
                for k, c in enumerate(COST)
                if k != p[0] and c <= 352 - p[1] * COST[p[0]]
            ]
        if i == 3:
            return [k for k, c in enumerate(COST) if c <= 60]
        if i < 7:
            return range(len([SIEGE, HOME, DONATED][i - 4]))
        if i < 11:
            return [k for k in range(len(HEROES)) if k not in p[7:]]
        return [k for k in range(len(PETS)) if k not in p[11:]]
    if phase == "scout":
        return range(44 if i < 2 else 92 if i < 6 else 4)
    if phase == "plan":
        if i < 4:
            return range(4 + i % 2)
        if i == 4:
            return range(1, 8)
        if i < 12:
            return [k for k in range(7) if k not in p[5:]]
        if i == 12:
            return range(1, 9)
    if phase == "act" and i == 0:
        return range(2)
    return range(44)


def decode(v, p):
    phase = v["phase"]
    assert len(p) == LENGTH[phase] and all(
        x in legal(phase, p[:i]) for i, x in enumerate(p)
    )
    if phase == "army":
        a, n, b, c, s, h, d = p[:7]
        return dict(
            army={TROOPS[a]: n, TROOPS[b]: (352 - COST[a] * n) // COST[b]},
            squads={},
            cc_troops={TROOPS[c]: 60 // COST[c]},
            siege=SIEGE[s],
            spells=dict(Counter(HOME[h])),
            cc_spells=dict(Counter(DONATED[d])),
            heroes={HEROES[k]: PETS[t] for k, t in zip(p[7:11], p[11:])},
        )
    if phase == "scout":
        return dict(hall=p[:2], coverage=dict(zip(SIDES, p[2:6])), side=SIDES[p[6]])
    if phase == "adapt":
        return dict(x=p[0], y=p[1])
    if phase == "act":
        return (
            dict(v["scheduled"], x=p[1], y=p[2])
            if p[0]
            else {"type": "follow", "seconds": 1}
        )
    load = v["state"]["loadout"]
    g = groups(load)
    actions = []
    for i, k in enumerate(p[5:12]):
        j = 0 if i < p[4] else 2
        actions.append(dict(g[k], side=SIDES[p[j]], slot=p[j + 1]))
    for i, (src, name) in enumerate(spells(load)):
        if i:
            actions.extend([{"type": "wait"}] * (p[12] - 1))
        actions.append(
            dict(type="cast", source=src, spell=name, x=p[13 + 2 * i], y=p[14 + 2 * i])
        )
    return dict(actions=actions)


def advance(e, answer):
    v = e.step(answer)
    while not v["done"] and v["phase"] == "act" and v["scheduled"]["type"] != "cast":
        remaining = e.plan[e.obs["ticks"] :]
        gap = next((i for i, x in enumerate(remaining) if x["type"] == "cast"), None)
        v = e.step(
            {"type": "finish"} if gap is None else {"type": "follow", "seconds": gap}
        )
    return v


def draw(seed, task, board, turn, field, options, logits):
    def score(j):
        key = (
            f"base-suite-v1/{seed}/{task}/{board}/{turn}/{field}/{options[j]}".encode()
        )
        u = (int.from_bytes(hashlib.sha256(key).digest()[:6], "big") + 0.5) / 2**48
        return logits[j] - math.log(-math.log(u))

    return options[max(range(len(options)), key=score)]
