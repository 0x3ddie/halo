"""Surviving cardinal wall connections, derived from the current tile coordinates."""

# Direction bits shared by the canvas, SVG and terminal views.
N, E, S, W = 1, 2, 4, 8
DIRECTIONS = ((N, 0, -1), (E, 1, 0), (S, 0, 1), (W, -1, 0))


def wall_masks(rows):
    """Map each unique live (x, y) to its north/east/south/west bitmask.

    Source maps supply pairs. Replay snapshots can also supply (x, y, hp)
    triples. A wall with zero HP or absent from the current frame is a gap.
    """
    live = {(r[0], r[1]) for r in rows if len(r) == 2 or r[2] > 0}
    return {(x, y): sum(bit for bit, dx, dy in DIRECTIONS if (x + dx, y + dy) in live) for x, y in live}
