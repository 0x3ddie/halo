"""Grid movement and through-footprint attacks for the three Town Hall-bound siege machines."""

import math

from .combat_catalog import SIEGE_COMBAT

SIEGE_CAPABILITIES = {
    "log_launcher": "Fires a log toward the Town Hall (or its ruins) every 3 s, up to 20 tiles and four intact buildings. Walls take 4x damage and do not consume the building quota. A separate 1-tile point-blank strike occurs at launch. Ground movement stops at intact buildings/walls; projectile width/travel time are approximated.",
    "wall_wrecker": "Rams the first blocking wall or building on its line to the Town Hall, even after the Hall is destroyed. Level 6 deals 871 per hit or 8,710 to walls every 1.3 s. Secondary splash width omitted.",
    "battle_blimp": "Flies straight over walls and buildings, attacks targets under its flight path, and opens over the Hall or its ruins. Level 6 deals 450 per bomb, 1,200 on destruction. Unknown splash radii are not assumed; destruction hits objects directly underneath.",
}
EPS = 1e-9


def _box(b):
    return b.get("footprint", (b["x"], b["y"], 1, 1))


def _inside(cell, b):
    x, y = cell
    left, top, w, h = _box(b)
    return left <= x < left + w and top <= y < top + h


def _edge_distance(x, y, b):
    left, top, w, h = _box(b)
    return math.hypot(max(left - 0.5 - x, x - (left + w - 0.5), 0), max(top - 0.5 - y, y - (top + h - 0.5), 0))


def _ray_entry(x, y, dx, dy, rect, limit):
    """Earliest forward intersection with a tile rectangle. Corner-only grazes miss."""
    left, top, w, h = rect
    low = -math.inf
    high = math.inf
    for pos, vel, start, size in ((x, dx, left - 0.5, w), (y, dy, top - 0.5, h)):
        if abs(vel) < EPS:
            if pos < start or pos > start + size:
                return None
            continue
        a, b = sorted(((start - pos) / vel, (start + size - pos) / vel))
        low = max(low, a)
        high = min(high, b)
    if high - max(0, low) <= EPS or low > limit + EPS:
        return None
    return max(0, low)


def _line(x, y, tx, ty):
    """Integer cells on a fixed Bresenham route; local turns never change the final heading."""
    cells = []
    dx = abs(tx - x)
    dy = -abs(ty - y)
    sx = 1 if x < tx else -1
    sy = 1 if y < ty else -1
    err = dx + dy
    while (x, y) != (tx, ty):
        twice = 2 * err
        if twice >= dy:
            err += dy
            x += sx
        if twice <= dx:
            err += dx
            y += sy
        cells.append((x, y))
    return cells


def _log(env, u, buildings):
    hall = env._buildings[env._hall_id]
    dx = hall["x"] - u.x
    dy = hall["y"] - u.y
    length = math.hypot(dx, dy)
    if length <= EPS:
        return
    dx /= length
    dy /= length
    p = SIEGE_COMBAT["log_launcher"]["wiki_level_stats"]
    # Snapshot the contacts first. A building destroyed by the simultaneous point-blank
    # strike still occupies its place along this particular log's travel path.
    ordered = []
    for b in buildings:
        d = _ray_entry(u.x, u.y, dx, dy, _box(b), 20)
        if d is not None:
            ordered.append((d, env._rank[b["id"]], b))
    ordered.sort(key=lambda t: (t[0], t[1]))
    limit = ordered[3][0] if len(ordered) >= 4 else 20
    for _, _, b in ordered[:4]:
        env._ability_hit(b["id"], p["Damage per Hit"])
    for b in buildings:
        if _edge_distance(u.x, u.y, b) <= 1:
            env._ability_hit(b["id"], p["Point-Blank Damage"])
    for pt in list(env._wall_hp):
        rect = (*pt, 1, 1)
        damage = 0
        if _ray_entry(u.x, u.y, dx, dy, rect, limit) is not None:
            damage += p["Damage per Hit vs. Walls"]
        if math.hypot(max(abs(pt[0] - u.x) - 0.5, 0), max(abs(pt[1] - u.y) - 0.5, 0)) <= 1:
            damage += 4 * p["Point-Blank Damage"]
        if damage:
            env._wall_hit(pt, damage)
    for enemy in env._defenders:
        if enemy.hp <= 0 or env._spec[enemy.unit]["domain"] != "ground":
            continue
        damage = 0
        if _ray_entry(u.x, u.y, dx, dy, (enemy.x, enemy.y, 1, 1), limit) is not None:
            damage += p["Damage per Hit"]
        if math.hypot(enemy.x - u.x, enemy.y - u.y) <= 1:
            damage += p["Point-Blank Damage"]
        if damage:
            env._hurt(enemy, damage)


def _path(env, u, hall):
    if not hasattr(env, "_siege_routes"):
        env._siege_routes = {}
    # The actor object distinguishes reused IDs after a reset.
    state = env._siege_routes.get(u.id)
    if state is None or state[0] is not u:
        state = (u, _line(u.x, u.y, hall["x"], hall["y"]))
        env._siege_routes[u.id] = state
    return state[1]


def siege_destroyed(env, u):
    """Apply the known direct death damage once, called by the normal death dispatcher."""
    if u.unit != "battle_blimp":
        return
    amount = SIEGE_COMBAT["battle_blimp"]["wiki_level_stats"]["Damage when Destroyed"]
    for b in env._buildings.values():
        if b["hp"] > 0 and _inside((u.x, u.y), b):
            env._ability_hit(b["id"], amount)
    for enemy in env._defenders:
        if enemy.hp > 0 and (u.x, u.y) == (enemy.x, enemy.y) and env._spec[enemy.unit]["domain"] == "ground":
            env._hurt(enemy, amount)


def siege_advance(env, u, visible_buildings, _ignore, speed):
    """Handle movement/attacks only for the three delivery machines. Return whether handled."""
    if u.unit not in SIEGE_CAPABILITIES:
        return False
    kind = u.unit
    hall = env._buildings[env._hall_id]
    route = _path(env, u, hall)
    if _inside((u.x, u.y), hall) or not route:
        u.hp = 0
        return True
    p = SIEGE_COMBAT[kind]
    # Walls and invisible/Overgrown structures are still physical obstacles.
    occupied = [b for b in env._buildings.values() if b["hp"] > 0]
    visible = {b["id"] for b in visible_buildings}
    if kind == "log_launcher":
        for _ in range(env._shots(("siege", u.id), p["attack_interval_s"])):
            _log(env, u, occupied)
    u.credit += speed
    swept = [(u.x, u.y)]
    while route:
        pt = route[0]
        cost = math.hypot(pt[0] - u.x, pt[1] - u.y)
        blocked_wall = pt in env._wall_hp
        blocker = next((b for b in occupied if b["hp"] > 0 and b is not hall and _inside(pt, b)), None)
        if kind != "battle_blimp" and (blocked_wall or blocker):
            if kind == "wall_wrecker" and (blocked_wall or blocker["id"] in visible):
                for _ in range(env._shots(("siege", u.id), p["attack_interval_s"])):
                    if blocked_wall:
                        env._wall_hit(pt, p["wiki_level_stats"]["Damage vs. Walls"])
                    else:
                        env._ability_hit(blocker["id"], p["damage_per_attack"])
            u.credit = 0  # time spent fighting cannot accumulate into a later burst of movement
            break
        if cost > u.credit + EPS:
            break
        u.credit -= cost
        u.x, u.y = pt
        route.pop(0)
        swept.append(pt)
        if _inside(pt, hall):
            break
    if kind == "battle_blimp":
        # Use a swept route so a fast-moving blimp does not skip an object beneath it.
        targets = [
            (min(_edge_distance(x, y, b) for x, y in swept), env._rank[b["id"]], b)
            for b in visible_buildings
            if b["hp"] > 0
        ]
        candidates = [entry for entry in targets if entry[0] <= p["range_tiles"]]
        if candidates:
            victim = min(candidates, key=lambda t: (t[0], t[1]))[2]
            for _ in range(env._shots(("siege", u.id), p["attack_interval_s"])):
                env._ability_hit(victim["id"], p["damage_per_attack"])
    if _inside((u.x, u.y), hall):
        u.hp = 0
    return True
