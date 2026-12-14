"""A compact, optional-color terminal view of a simulated raid state."""

from collections import defaultdict
from itertools import groupby

from .roster import ROSTER
from .wall_topology import wall_masks

# N/E/S/W bit order. Keep the familiar # for a genuinely isolated post.
_WALL_GLYPHS = "#╵╶└╷│┌├╴┘─┴┐┤┬┼"

# Eight-bit ANSI colors support both dark and light terminal backgrounds.
_INK = {
    ".": "38;5;65",
    "#": "38;5;246",
    "H": "1;38;5;214",
    "C": "1;38;5;230",
    "L": "1;38;5;209",
    "D": "38;5;173",
    "$": "38;5;207",
    "b": "38;5;143",
    "@": "1;38;5;51",
    "*": "1;38;5;87",
    "entry": "1;30;48;5;118",
    "good": "38;5;118",
    "warning": "38;5;221",
    "critical": "38;5;203",
    "lost": "38;5;215",
}


def _colored(value, ink, enabled):
    return f"\x1b[{_INK[ink]}m{value}\x1b[0m" if enabled else value


def _structure(b):
    kind = b["kind"]
    if kind in ("town_hall", "clan_castle", "guardian_shrine_longshot"):
        return {"town_hall": "H", "clan_castle": "C", "guardian_shrine_longshot": "L"}[
            kind
        ]
    if any(term in kind for term in ("storage", "collector", "mine", "drill")):
        return "$"
    return "D" if b.get("dps", 0) else "b"


def _health_changes(obs, prev):
    if not prev:
        return []
    sides = []
    for key, category in (("buildings", "building"), ("units", "troop")):

        def identity(actor):
            return actor.get(
                "id", (actor.get("kind") or actor.get("unit"), actor["x"], actor["y"])
            )

        past = {identity(a): a for a in prev.get(key, [])}
        changes = []
        for actor in obs.get(key, []):
            before = past.pop(identity(actor), None)
            cap = actor.get("max_hp") or ROSTER.get(actor.get("unit"), {}).get("hp")
            old = before["hp"] if before else (cap if category == "troop" else None)
            new = actor["hp"]
            if old is not None and abs(old - new) > 1e-6:
                changes.append((category, actor, old, new, cap))
        if category == "troop":
            for actor in past.values():
                if actor["hp"] > 0:
                    cap = actor.get("max_hp") or ROSTER.get(actor["unit"], {}).get("hp")
                    changes.append((category, actor, actor["hp"], 0, cap))
        # Include the largest loss in both categories before showing other changes.
        sides.append(sorted(changes, key=lambda r: -abs(r[2] - r[3])))
    first = [s[0] for s in sides if s]
    return first + sorted(sides[0][1:] + sides[1][1:], key=lambda r: -abs(r[2] - r[3]))


def _health_row(change, color):
    category, actor, old, hp, cap = change
    name = (actor.get("kind") or actor.get("unit") or category).replace("_", " ")
    if category == "troop":
        name += f" #{actor['id']}"

    def num(n):
        return f"{n:.2f}".rstrip("0").rstrip(".")

    bar = ""
    if cap and cap > 0:

        def cells(v):
            return min(12, max(0, round(12 * v / cap), int(v > 0)))

        n = cells(hp)
        lost = max(0, cells(old) - n)
        ink = (
            "critical" if hp / cap <= 0.25 else "warning" if hp / cap <= 0.5 else "good"
        )
        bar = (
            "["
            + _colored("#" * n, ink, color)
            + _colored("-" * lost, "lost", color)
            + "." * (12 - n - lost)
            + "] "
        )
    detail = (
        f"{num(old)} -> {num(hp)}"
        + (f" / {num(cap)}" if cap and cap > 0 else "")
        + " HP"
    )
    return f"  {bar}{detail}  {name} ({actor['x']},{actor['y']})"


def format_board(obs, prev=None, *, color=False):
    """Render one state. prev must be the immediately preceding simulation tick."""
    width, height = obs["width"], obs["height"]
    board = [["." for _ in range(width)] for _ in range(height)]
    walls = wall_masks(obs.get("wall_health", obs.get("walls", [])))
    for (x, y), mask in walls.items():
        board[y][x] = _WALL_GLYPHS[mask]
    for b in obs.get("buildings", []):
        if b["hp"] <= 0:
            continue
        x, y, w, h = b.get("footprint", (b["x"], b["y"], 1, 1))
        glyph = _structure(b)
        for y0 in range(y, y + h):
            board[y0][x : x + w] = [glyph] * w
    zones = obs.get("zones", {})
    entries = defaultdict(list)
    for slots in zones.values():
        for i, (x, y) in enumerate(slots):
            entries[x, y].append(str(i))
    for (x, y), slots in entries.items():
        board[y][x] = slots[0] if len(set(slots)) == 1 else "+"
    for u in obs.get("units", []):
        x, y = u["x"], u["y"]
        board[y][x] = "*" if board[y][x] in ("@", "*") else "@"
    lines = [
        "H Town Hall   C Castle   L Longshot   D Defense   $ Resource   b Building",
        "─ │ ┼ Walls   # Isolated wall   @ Troop   * Troop stack   0–4 Deployment slots   North is up",
    ]
    for y, row in enumerate(board):
        groups = groupby(
            enumerate(row),
            key=lambda pair, y=y: "entry" if (pair[0], y) in entries else "#" if pair[1] in _WALL_GLYPHS else pair[1],
        )
        lines.append(
            "".join(
                _colored("".join(ch for _, ch in cells), ink, color)
                for ink, cells in groups
            )
        )
    for side in "NESW":
        if side in zones:
            lines.append(
                "  ".join(
                    f"{side}{i}=({x},{y})" for i, (x, y) in enumerate(zones[side])
                )
            )
    damage = format_health(obs, prev, color=color)
    if damage:
        lines.append(damage)
    return "\n".join(lines)


def format_health(obs, prev, *, color=False):
    """Only the changes on this tick, for use while the manual raid resolves."""
    lines = []
    changes = _health_changes(obs, prev)
    if changes:
        lines.append(f"HP changes at {obs['ticks']} s   # remaining   - just lost")
        lines.extend(_health_row(c, color) for c in changes[:4])
        if len(changes) > 4:
            lines.append(f"  +{len(changes) - 4} other changes")
    return "\n".join(lines)
