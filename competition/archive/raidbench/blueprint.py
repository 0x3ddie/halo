"""Render the native footprints from an adapted RaidBench layout as accessible, offline SVG."""

from collections import Counter
from xml.etree.ElementTree import Element, SubElement, tostring

from .wall_topology import DIRECTIONS, wall_masks

# A palette plus distinct in-cell glyphs allows reading a monochrome copy.
_STYLE = {
    "landmark": ("#225b54", "#173e39", "Landmark"),
    "defense": ("#b9cddd", "#526f84", "Defense"),
    "building": ("#e6dfca", "#95896a", "Other building"),
    "trap": ("#fae7dc", "#ab6348", "Trap"),
    "hero_banner": ("#e3d8e8", "#876493", "Hero banner"),
    "wall": ("#505e58", "#505e58", "Wall tile"),
}
# Source editor catalog's defense group. Incidental firing or proxy damage in
# the simulator does not change an object's category on this native blueprint.
_DEFENSES = {
    "air-defense",
    "air-sweeper",
    "bomb-tower",
    "crafting-station",
    "firecracker-tower",
    "firespitter",
    "hidden-tesla",
    "inferno-tower",
    "monolith",
    "mortar",
    "multi-archer-tower",
    "multi-gear-tower",
    "revenge-tower",
    "ricochet-cannon",
    "spell-tower",
    "spiky-tower",
    "super-wizard-tower",
    "wizard-tower",
    "x-bow",
}
_MAJOR = {
    "town-hall": ("TH", "Town Hall"),
    "clan-castle": ("CC", "Clan Castle"),
    "guardian-shrine": ("GS", "Guardian Shrine"),
}


def render_blueprint(layout):
    """Return a standalone SVG. Input is to_raid_layout's unrotated target board.

    Draw source footprint origins directly. Each indexed placement has a tooltip
    with its type, coordinates and dimensions. No combat abstraction is drawn.
    """
    width, height = layout["width"], layout["height"]
    if not all(type(v) is int and 1 <= v <= 100 for v in (width, height)):
        raise ValueError("invalid board dimensions")
    placements = layout["placements"]
    meta = layout.get("source_metadata", {})
    name = str(meta.get("name") or layout.get("id") or "Raid layout")
    source = meta.get("source") or {}
    author = source.get("authorHandle")
    # A grid with square tiles. The legend sits outside of it, with enough
    # room for coordinate pairs at full map scale.
    tile = min(650 / width, 650 / height)
    left, top = 47, 114
    side = left + width * tile + 42
    bottom = max(top + height * tile, 640)
    right = int(side + 255)
    page_height = int(bottom + 48)

    svg = Element(
        "svg",
        {
            "xmlns": "http://www.w3.org/2000/svg",
            "viewBox": f"0 0 {right} {page_height}",
            "width": str(right),
            "height": str(page_height),
            "role": "img",
            "aria-labelledby": "blueprint-title blueprint-desc",
        },
    )

    def node(parent, tag, **attrs):
        return SubElement(
            parent, tag, {k.replace("_", "-"): str(v) for k, v in attrs.items()}
        )

    def text(
        x,
        y,
        value,
        *,
        size=13,
        weight=400,
        color="#28362f",
        anchor="start",
        parent=svg,
        **attrs,
    ):
        tx = node(
            parent,
            "text",
            x=f"{x:.2f}",
            y=f"{y:.2f}",
            fill=color,
            font_size=size,
            font_weight=weight,
            text_anchor=anchor,
            font_family="system-ui, sans-serif",
            **attrs,
        )
        tx.text = str(value)
        return tx

    def rectangle(parent, x, y, w, h, fill, stroke="none", **attrs):
        return node(
            parent,
            "rect",
            x=f"{x:.2f}",
            y=f"{y:.2f}",
            width=f"{w:.2f}",
            height=f"{h:.2f}",
            fill=fill,
            stroke=stroke,
            **attrs,
        )

    def line(x1, y1, x2, y2, color, sw=1, **attrs):
        return node(
            svg,
            "line",
            x1=f"{x1:.2f}",
            y1=f"{y1:.2f}",
            x2=f"{x2:.2f}",
            y2=f"{y2:.2f}",
            stroke=color,
            stroke_width=sw,
            **attrs,
        )

    node(svg, "title", id="blueprint-title").text = name
    node(svg, "desc", id="blueprint-desc").text = (
        f"{width} by {height} tile map with {len(placements)} source placements. "
        "The upper left is tile zero, zero. X increases to the right and Y increases downward. "
        "Markers in the grid correspond to the landmark list."
    )
    rectangle(svg, 0, 0, right, page_height, "#f8f7f1")
    text(left, 47, name, size=29, weight=720)
    metadata = [
        f"Town Hall {meta['thLevel']}" if "thLevel" in meta else "Raid layout",
        f"{width} × {height} tiles",
        f"{len(placements)} placements",
    ]
    if author:
        metadata.append("@" + str(author).lstrip("@"))
    text(left, 73, "   ·   ".join(metadata), size=14, color="#4d6157")
    rectangle(svg, left, top, width * tile, height * tile, "#fffef9")
    for limit, axis in ((width, "x"), (height, "y")):
        for i in range(limit + 1):
            c = "#bbc5b9" if i % 5 == 0 or i == limit else "#e2e6dc"
            if axis == "x":
                line(
                    left + i * tile,
                    top,
                    left + i * tile,
                    top + height * tile,
                    c,
                    0.85 if i % 5 == 0 else 0.5,
                )
                if i < limit and (i % 5 == 0 or i == limit - 1 and i % 5 >= 2):
                    text(
                        left + (i + 0.5) * tile,
                        top - 8,
                        str(i),
                        size=10,
                        anchor="middle",
                        color="#536359",
                    )
            else:
                line(
                    left,
                    top + i * tile,
                    left + width * tile,
                    top + i * tile,
                    c,
                    0.85 if i % 5 == 0 else 0.5,
                )
                if i < limit and (i % 5 == 0 or i == limit - 1 and i % 5 >= 2):
                    text(
                        left - 8,
                        top + (i + 0.5) * tile + 3.5,
                        str(i),
                        size=10,
                        anchor="end",
                        color="#536359",
                    )

    tallies, landmarks = Counter(), {}
    board = node(svg, "g", id="placements")
    masks = wall_masks(
        p["footprint"][:2] for p in placements if p["category"] == "wall"
    )
    for n, p in enumerate(placements):
        kind, category = p["source_type"], p["category"]
        x, y, w, h = p["footprint"]
        if (
            not all(type(v) is int for v in (x, y, w, h))
            or min(w, h) < 1
            or min(x, y) < 0
            or x + w > width
            or y + h > height
        ):
            raise ValueError(f"invalid footprint at source index {n}")
        i = p.get("source_index", n)
        mode = p.get("source", {}).get("mode")
        major = _MAJOR.get(kind)
        if kind == "guardian-shrine" and mode == "longshot":
            major = ("LS", "Longshot")
        key = "landmark" if major else category
        if key == "target":
            key = "defense" if kind in _DEFENSES else "building"
        if key not in _STYLE:
            raise ValueError(f"unknown placement category {category}")
        fill, stroke, _ = _STYLE[key]
        tallies[key] += 1
        obj = node(board, "g", data_source_index=i, data_kind=kind, data_category=key)
        full_name = major[1] if major else kind.replace("-", " ").capitalize()
        note = (
            f" ({mode})"
            if mode and not (kind == "guardian-shrine" and mode == "longshot")
            else ""
        )
        node(obj, "title").text = f"{full_name}{note} · ({x}, {y}) · {w} × {h} tiles"
        px, py = left + x * tile, top + y * tile
        if key == "wall":
            mask = masks[x, y]
            obj.set("data-wall-mask", str(mask))
            cx, cy = px + tile / 2, py + tile / 2
            for bit, dx, dy in DIRECTIONS:
                if mask & bit:
                    node(obj, "path",
                         d=f"M{cx:.3f},{cy:.3f} l{dx * tile / 2:.3f},{dy * tile / 2:.3f}",
                         fill="none", stroke=fill, stroke_width=f"{tile * 0.62:.3f}",
                         stroke_linecap="butt")
            # A single title and a filled junction block per original placement.
            r = tile * 0.31
            rectangle(obj, cx - r, cy - r, 2 * r, 2 * r, fill)
            continue
        pad = 0.9
        rectangle(
            obj,
            px + pad,
            py + pad,
            w * tile - 2 * pad,
            h * tile - 2 * pad,
            fill,
            stroke,
            stroke_width=0.7,
            rx=1.6,
        )
        cx, cy = px + w * tile / 2, py + h * tile / 2
        if major:
            if kind in landmarks:
                raise ValueError(f"duplicate landmark {kind}")
            landmarks[kind] = (*major, x, y, w, h)
            text(
                cx,
                cy,
                major[0],
                size=min(w * tile * 0.50, 16),
                weight=760,
                color="#fff",
                anchor="middle",
                parent=obj,
                dominant_baseline="central",
            )
        elif key == "trap":
            node(
                obj,
                "path",
                d=f"M{cx - 2.3:.2f},{cy - 2.3:.2f}l4.6,4.6m0,-4.6l-4.6,4.6",
                stroke=stroke,
                stroke_width=1.4,
                fill="none",
            )
        elif key == "hero_banner":
            node(
                obj,
                "path",
                d=f"M{cx - 2:.2f},{cy + 4:.2f}v-8l5,2l-5,2",
                stroke=stroke,
                stroke_width=1.2,
                fill="none",
            )
    line(side - 18, top - 8, side - 18, bottom, "#c7cec3")
    text(side, top + 4, "Landmarks", size=19, weight=680)
    yp = top + 36
    for kind in _MAJOR:
        item = landmarks.get(kind)
        if not item:
            continue
        code, label, x, y, w, h = item
        rectangle(svg, side, yp - 13, 30, 22, *_STYLE["landmark"][:2], rx=3)
        text(
            side + 15, yp + 3, code, size=12, weight=700, color="#fff", anchor="middle"
        )
        text(side + 39, yp + 2, label, size=15, weight=640)
        text(
            side + 39,
            yp + 23,
            f"({x}, {y})   ·   {w} × {h} tiles",
            size=12,
            color="#58685d",
        )
        yp += 61
    yp += 18
    text(side, yp, "Map key", size=19, weight=680)
    yp += 30
    for key, (fill, stroke, label) in _STYLE.items():
        if not tallies[key]:
            continue
        rectangle(
            svg, side + 1, yp - 11, 14, 14, fill, stroke, rx=1.3, stroke_width=0.85
        )
        if key == "trap":
            text(side + 8, yp, "×", size=12, weight=680, color=stroke, anchor="middle")
        if key == "hero_banner":
            node(
                svg,
                "path",
                d=f"M{side + 6:.2f},{yp + 0.5:.2f}v-8l5,2l-5,2",
                stroke=stroke,
                stroke_width=1.2,
                fill="none",
            )
        text(side + 26, yp + 1, label, size=13)
        text(right - 32, yp + 1, str(tallies[key]), size=13, weight=600, anchor="end")
        yp += 27
    text(side, yp + 25, "Coordinates", size=15, weight=640)
    for e, label in enumerate(
        ("(x, y) marks the top-left tile.", "X grows right. Y grows down.")
    ):
        text(side, yp + 47 + e * 18, label, size=12, color="#58685d")
    slug = meta.get("slug")
    if slug:
        text(left, bottom + 28, f"Goofy Goblins  ·  {slug}", size=12, color="#58685d")
    return tostring(svg, encoding="unicode", short_empty_elements=True)
