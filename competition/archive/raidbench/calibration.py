"""CPU-only event calibration. No benchmark maps, agents or training data."""

import json
from pathlib import Path
from statistics import mean

from .strategy_engine import StrategicRaid
from .strategy_rules import RULESET

SOURCE = Path(__file__).with_name("data") / "th19_replays.json"


def scene(spacing=6):
    parts = [
        ("hall", "town_hall", 36, 36),
        ("mine", "gold_mine", 10, 10),
        ("collector", "elixir_collector", 10 + spacing, 10),
    ]
    m = {
        "id": "calibration",
        "width": 44,
        "height": 44,
        "walls": [],
        "buildings": [{"id": i, "kind": k, "x": x, "y": y, "footprint": [x - 1, y - 1, 3, 3]} for i, k, x, y in parts],
    }
    return StrategicRaid(m, {"heroes": {"grand_warden": None}, "army": {"electro_dragon": 1}}, 0)


def protection():
    e = scene()
    e._spawn("grand_warden", 5, 5)
    u = e._spawn("electro_dragon", 6, 5)[0]
    # Exercise real damage routing at every tick, with movement held fixed.
    e._companions.activate_tome()
    for t in range(20):
        e.ticks = t
        e._companions.check_aura()
        hp = u.hp
        e._hurt(u, 100)
        if u.hp < hp:
            return t
    raise AssertionError("Tome never expired")


def flank(spacing):
    e = scene(spacing)
    u = e._spawn("electro_dragon", 10, 13)[0]
    falls = {}
    for _ in range(15):
        e.step({"type": "wait"})
        for name in ("mine", "collector"):
            if e._buildings[name]["hp"] <= 0 and name not in falls:
                falls[name] = e.ticks
                if name == "mine":
                    first = e._last_release[u.id]
        if len(falls) == 2:
            break
    return {
        "center_spacing_tiles": spacing,
        "first_release_s": first,
        "mine_tick": falls["mine"],
        "next_collapse_gap_s": falls["collector"] - falls["mine"],
    }


def interval(start, end):
    lo, hi = end[0] - start[1], end[1] - start[0]
    if not (start[0] < start[1] < end[0] < end[1]):
        raise ValueError("invalid transition order")
    return [round(x, 4) for x in (lo, (lo + hi) / 2, hi)]


def bounds(r):
    return interval(r["gold_on"], r["gold_off"])


def fit(rows):
    mids = [bounds(r)[1] for r in rows if r["split"] == "fit"]
    return round(mean(mids))


def report():
    data = json.loads(SOURCE.read_text())
    rows = data["raids"]
    fitted = fit(rows)
    measured = protection()

    def score(split):
        rs = [r for r in rows if r["split"] == split]
        b = [bounds(r) for r in rs]
        return {
            "raids": [r["raid"] for r in rs],
            "intervals_low_mid_high_s": b,
            "previous_no_tome_mae_s": round(mean(mid for _, mid, _ in b), 4),
            "engine_midpoint_mae_s": round(mean(abs(measured - mid) for _, mid, _ in b), 4),
            "inside_bounds": sum(lo <= measured <= hi for lo, _, hi in b),
        }

    f = rows[0]["right_flank"]
    return {
        "source": data["source"],
        "ruleset": RULESET,
        "hud_samples": sum(len(r["hud"]) for r in rows),
        "fitted_ticks": fitted,
        "engine_protected_ticks": measured,
        "fit": score("fit"),
        "validation": score("validation"),
        "exploratory_flank": {
            "spawn_to_collapse_s": interval(f["dragon_appears"], f["mine_falls"]),
            "next_collapse_gap_s": interval(f["mine_falls"], f["collector_falls"]),
            "scenarios": [flank(s) for s in (5, 6, 7)],
        },
        "full_raid_parity": None,
    }


if __name__ == "__main__":
    print(json.dumps(report(), indent=2))  # noqa: T201
