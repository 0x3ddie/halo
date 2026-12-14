"""Approximate replay probes only. This module never loads a benchmark map."""

import json
from pathlib import Path
from random import Random
from statistics import mean

from .strategy_engine import StrategicRaid
from .strategy_traps import generated_traps

DATA = json.loads(Path(__file__).with_name("data").joinpath("friendly_th19.json").read_text())
SEEDS = (101, 102, 103, 104, 105)


def tile(x, y):
    a, b = (x - 510) / 18, (y - 332) / 13.5
    return round(21.5 + b + a), round(21.5 + b - a)


def reconstruct(seed, traps=True):
    occupied = set()
    buildings = []
    for k, points in DATA["centers"].items():
        size = (
            4
            if k in ("town_hall", "army_camp", "hero_hall", "workshop")
            else 2
            if k in ("hidden_tesla", "air_sweeper", "builder_s_hut", "b_o_b_s_hut", "spell_tower", "inferno_tower")
            else 3
        )
        for i, p in enumerate(points):
            x, y = tile(*p)
            # Snap to the nearest unused footprint and leave an edge for deployment.
            offsets = sorted((dx * dx + dy * dy, dx, dy) for dx in range(-12, 13) for dy in range(-12, 13))
            for _, dx, dy in offsets:
                left, t = x + dx - size // 2, y + dy - size // 2
                if min(left, t) < 1 or max(left, t) + size > 43:
                    continue
                cells = {(left + m, t + n) for m in range(size) for n in range(size)}
                if not cells & occupied:
                    occupied.update(cells)
                    buildings.append(
                        {"id": f"{k}_{i}", "kind": k, "x": x + dx, "y": y + dy, "footprint": [left, t, size, size]}
                    )
                    break
            else:
                raise ValueError(k)
    walls = set()
    for path in DATA["wall_paths"]:
        x, y = tile(*path[0])
        for p in path[1:]:
            u, v = tile(*p)
            while (x, y) != (u, v):
                if (x, y) not in occupied and 0 < x < 43 and 0 < y < 43:
                    walls.add((x, y))
                if abs(u - x) >= abs(v - y):
                    x += 1 if x < u else -1
                else:
                    y += 1 if y < v else -1
    placements = [{"source_type": "clan-castle", "source": {"troops": "2x58-2x15-6x1"}}]
    for hero, p in zip(
        ["archer_queen", "dragon_duke", "minion_prince", "barbarian_king"],
        [(417, 196), (334, 245), (682, 350), (550, 448)],
        strict=True,
    ):
        x, y = tile(*p)
        placements.append({"source_type": "hero-banner", "source": {"mode": hero, "x": x, "y": y}})
    if traps:
        placements.extend(generated_traps(44, 44, occupied | walls, Random(seed)))
    return {
        "id": "adda_visual_proxy",
        "width": 44,
        "height": 44,
        "walls": sorted(walls),
        "buildings": buildings,
        "placements": placements,
    }


def plan(name):
    events = {}

    def add(t, k, **kw):
        if t in events:
            raise ValueError(t)
        events[t] = dict(type=k, **kw)

    def drop(t, k, n, port):
        location = {"side": port[0], "slot": int(port[1])}
        if k in army["heroes"]:
            add(t, "deploy_hero", hero=k, **location)
        elif k == "siege":
            add(t, "deploy_siege", **location)
        elif k == "balloon_squad":
            add(t, "deploy_squad", squad=k, **location)
        else:
            add(t, "deploy", unit=k, count=n, **location)

    def spell(t, k, x, y):
        add(t, "cast", spell=k, source="cc_spells" if k in army["cc_spells"] else "spells", x=x, y=y)

    if name == "self":
        army = {
            "army": {"ice_hound": 1, "inferno_dragon": 3, "archer": 3, "minion": 4},
            "squads": {"balloon_squad": 16},
            "heroes": {
                "dragon_duke": "phoenix",
                "archer_queen": "unicorn",
                "grand_warden": "sneezy",
                "minion_prince": "greedy_raven",
            },
            "siege": "sky_wagon",
            "spells": {"earthquake": 3, "haste": 4, "freeze": 3, "poison": 1},
            "cc_spells": {"totem": 2, "overgrowth": 1},
        }
        drop(0, "dragon_duke", 1, "N1")
        drop(5, "archer_queen", 1, "N0")
        for t in [7, 8, 9]:
            spell(t, "earthquake", 15, 10)
        drop(23, "ice_hound", 1, "W0")
        for t, port in zip(
            [24, 25, 28, 29, 30, 31, 48, 57, 58, 59, 60, 61, 62, 70, 75, 77],
            ["N0", "W0", "W1", "W1", "W2", "W0", "W3", "W2", "W3", "W4", "S0", "S0", "S1", "S1", "S2", "S2"],
            strict=True,
        ):
            drop(t, "balloon_squad", 1, port)
        drop(26, "minion_prince", 1, "W0")
        drop(27, "grand_warden", 1, "W0")
        drop(32, "inferno_dragon", 3, "W1")
        spell(36, "haste", 7, 12)
        spell(44, "totem", 11, 17)
        spell(45, "totem", 10, 21)
        add(49, "eternal_tome")
        spell(53, "freeze", 13, 21)
        spell(55, "poison", 18, 21)
        spell(63, "haste", 12, 28)
        spell(65, "freeze", 19, 26)
        spell(74, "haste", 19, 31)
        spell(78, "freeze", 28, 27)
        spell(81, "overgrowth", 29, 19)
        spell(83, "haste", 27, 31)
        drop(86, "siege", 1, "S3")
        drop(105, "minion", 4, "E1")
        drop(106, "archer", 3, "N3")
    elif name == "tony":
        army = {
            "army": {
                "archer": 3,
                "wall_breaker": 1,
                "balloon": 3,
                "healer": 5,
                "baby_dragon": 1,
                "super_wall_breaker": 2,
                "ice_golem": 2,
                "super_bowler": 6,
                "headhunter": 1,
                "apprentice_warden": 1,
            },
            "heroes": {
                "barbarian_king": "phoenix",
                "archer_queen": "unicorn",
                "grand_warden": "sneezy",
                "dragon_duke": "electro_owl",
            },
            "siege": "troop_launcher",
            "spells": {"invisibility": 5, "overgrowth": 2, "totem": 2},
            "cc_spells": {"rage": 2},
        }
        drop(0, "dragon_duke", 1, "S1")
        drop(2, "ice_golem", 1, "S1")
        for t in [5, 9, 13, 17, 21]:
            spell(t, "invisibility", 13, 34)
        drop(45, "apprentice_warden", 1, "S1")
        drop(58, "barbarian_king", 1, "E1")
        drop(59, "balloon", 2, "E4")
        drop(60, "ice_golem", 1, "E4")
        drop(61, "super_wall_breaker", 1, "E4")
        drop(62, "archer_queen", 1, "E4")
        drop(63, "super_bowler", 6, "E4")
        drop(64, "grand_warden", 1, "E4")
        drop(65, "healer", 5, "E4")
        drop(66, "siege", 1, "E4")
        drop(67, "balloon", 1, "S4")
        drop(73, "super_wall_breaker", 1, "E3")
        spell(77, "totem", 35, 33)
        spell(89, "rage", 30, 31)
        spell(92, "overgrowth", 20, 28)
        add(94, "eternal_tome")
        spell(96, "totem", 25, 25)
        spell(100, "rage", 23, 24)
        spell(103, "overgrowth", 15, 20)
        drop(104, "headhunter", 1, "E3")
        drop(110, "baby_dragon", 1, "N4")
        drop(112, "wall_breaker", 1, "E2")
        drop(115, "archer", 3, "N3")
    else:
        raise ValueError(name)
    return army, events


def run(r, seed, offset, traps=True):
    army, events = plan(r["name"])
    e = StrategicRaid(reconstruct(seed, traps), army, seed)
    # Timing uncertainty for spells and Tome. Resolve collisions in original order.
    schedule = {}
    for t, a in sorted(events.items()):
        at = t + offset if a["type"] in ("cast", "eternal_tome") else t
        at = max(at, max(schedule, default=-1) + 1)
        schedule[at] = a
    trace = {0: 0}
    skipped = []
    while not e.done:
        a = schedule.get(e.ticks, {"type": "wait"})
        if a["type"] == "eternal_tome" and not e.observe()["eternal_tome"]["available"]:
            skipped.append("eternal_tome")
            a = {"type": "wait"}
        e.step(a)
        trace[e.ticks] = e.result()["destruction_pct"]
    result = e.result()
    errors = [abs(trace.get(t, result["destruction_pct"]) - d) for t, d in r["hud"]]
    return {
        "seed": seed,
        "stars": result["stars"],
        "damage": result["destruction_pct"],
        "ticks": e.ticks,
        "skipped": skipped,
        "unplayed": sum(t >= e.ticks for t in schedule),
        "checkpoint_mae": round(mean(errors), 3),
        "checkpoint_damage": [trace.get(t, result["destruction_pct"]) for t, _ in r["hud"]],
    }


def measure(r, offset, traps=True):
    runs = [run(r, s, offset, traps) for s in SEEDS]
    stars, pct = r["outcome"]
    return {
        "attack": r["name"],
        "target": r["outcome"],
        "offset": offset,
        "generated_traps": traps,
        "mean_stars": mean(v["stars"] for v in runs),
        "mean_destruction": round(mean(v["damage"] for v in runs), 3),
        "exact_star_fraction": mean(v["stars"] == stars for v in runs),
        "star_mae": round(mean(abs(stars - v["stars"]) for v in runs), 3),
        "destruction_mae_pp": round(mean(abs(pct - v["damage"]) for v in runs), 3),
        "checkpoint_mae_pp": round(mean(v["checkpoint_mae"] for v in runs), 3),
        "runs": runs,
    }


def report():
    fit, validation = DATA["raids"]
    assert fit["split"] == "fit" and validation["split"] == "validation"
    grid = [measure(fit, offset) for offset in (0, -2, 2)]
    choice = min(grid, key=lambda row: row["checkpoint_mae_pp"])
    offset = choice["offset"]
    return {
        "status": "visual reconstruction only",
        "verified_link_pairs": 0,
        "wall_cells": len(reconstruct(101)["walls"]),
        "fit_grid": grid,
        "chosen_offset_s": offset,
        "validation": measure(validation, offset),
        "validation_unadjusted": measure(validation, 0) if offset else None,
        "no_trap_sensitivity": [measure(r, offset, False) for r in DATA["raids"]],
    }


if __name__ == "__main__":
    print(json.dumps(report(), indent=2))  # noqa: T201
