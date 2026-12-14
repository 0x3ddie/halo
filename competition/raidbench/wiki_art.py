"""Local artwork for the passive replay viewer. The simulator never reads this cache."""

import argparse
import base64
import json
import re
from io import BytesIO
from pathlib import Path
from urllib.request import Request, urlopen

_UI = Path(__file__).with_name("replay_ui")
CATALOG = _UI / "wiki-art.json"
CACHE = _UI / "wiki-cache"


def read_catalog():
    return json.loads(CATALOG.read_text(encoding="utf-8"))


def replay_kinds(replay):
    kinds = set(replay.get("army", {}))
    for frame in replay["frames"]:
        obs = frame["observation"]
        if obs.get("walls") or obs.get("wall_health"):
            kinds.add("wall")
        kinds.update(b.get("kind") for b in obs.get("buildings", []))
        kinds.update(u.get("unit") for u in obs.get("units", []))
        kinds.update(u.get("unit") for u in obs.get("defenders", []))
        kinds.update(obs.get("remaining", {}))
    return kinds


def embedded_art(replay, cache=CACHE, catalog=None):
    """Include only verified local image files for the actual actors in this raid."""
    catalog = read_catalog() if catalog is None else catalog
    result = {}
    for kind in sorted(k for k in replay_kinds(replay) if isinstance(k, str)):
        entry = catalog.get(kind)
        if not entry or not re.fullmatch(r"[a-z0-9_]+", kind):
            continue
        file = cache / (kind + ".webp")
        if not file.is_file():
            continue
        data = file.read_bytes()
        if data[:4] != b"RIFF" or data[8:12] != b"WEBP":
            continue
        result[kind] = {
            "data": "data:image/webp;base64," + base64.b64encode(data).decode("ascii"),
            "page": entry["page"],
            "variant": entry["variant"],
            "layers": [
                {"page": layer["page"], "variant": layer["variant"]} for layer in entry.get("additional_sources", [])
            ],
        }
    return result


def fetch_assets(kinds=()):
    """Explicit network operation, only for rebuilding the local viewer cache."""
    from PIL import Image  # noqa: PLC0415 - only the optional downloader needs Pillow

    def read_image(url):
        request = Request(url, headers={"User-Agent": "Raidbench-Replay/1.0"})
        with urlopen(request, timeout=20) as response:
            data = response.read(16_000_001)
        if len(data) > 16_000_000:
            raise ValueError("source image exceeds 16 MB")
        with Image.open(BytesIO(data)) as source:
            return source.convert("RGBA")

    def trimmed(image, threshold):
        alpha = image.getchannel("A").point(lambda a: 255 if a > threshold else 0)
        bounds = alpha.getbbox()
        if not bounds:
            raise ValueError("source image is empty")
        return image.crop(bounds)

    def compose(base, layer, recipe):
        backing = Image.new("RGBA", tuple(recipe["canvas"]))
        threshold = recipe["alpha_trim_threshold"]
        base, layer = trimmed(base, threshold), trimmed(layer, threshold)
        base.thumbnail(tuple(recipe["background_fit"]), Image.Resampling.LANCZOS)
        layer.thumbnail(tuple(recipe["overlay_fit"]), Image.Resampling.LANCZOS)
        x = (backing.width - base.width) // 2
        y = backing.height - base.height
        backing.alpha_composite(base, (x, y))
        cx, cy = recipe["overlay_feet_in_background"]
        backing.alpha_composite(
            layer,
            (
                x + round(cx * base.width) - layer.width // 2,
                y + round(cy * base.height) - layer.height,
            ),
        )
        return backing

    catalog = read_catalog()
    unknown = set(kinds) - catalog.keys()
    if unknown:
        raise SystemExit("Unknown artwork: " + ", ".join(sorted(unknown)))
    CACHE.mkdir(exist_ok=True)
    failures = []
    for kind in sorted(kinds or catalog):
        entry = catalog[kind]
        dest = CACHE / (kind + ".webp")
        if dest.is_file():
            continue
        try:
            sprite = read_image(entry["image"])
            if "composition" in entry:
                overlay = read_image(entry["additional_sources"][0]["image"])
                sprite = compose(sprite, overlay, entry["composition"])
            size, threshold, quality = {
                "troops": ((144, 144), 0, 92),
                "defenses": ((172, 180), 5, 88),
                "village": ((152, 152), 0, 91),
            }[entry["group"]]
            sprite = trimmed(sprite, threshold)
            sprite.thumbnail(size, Image.Resampling.LANCZOS)
            buf = BytesIO()
            sprite.save(buf, "WEBP", quality=quality, method=6, exact=bool(threshold))
            dest.write_bytes(buf.getvalue())
        except (OSError, ValueError) as exc:
            failures.append(f"{kind}: {exc}")
    if failures:
        raise SystemExit("\n".join(failures))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kinds", nargs="*", help="Artwork to cache (default: all)")
    fetch_assets(parser.parse_args().kinds)
