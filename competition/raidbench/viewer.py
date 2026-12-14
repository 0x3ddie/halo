"""A self-contained HTML replay reader. Opening the output makes no network calls."""

import json
from pathlib import Path

from .roster import ROSTER
from .spell_combat import SPELLS
from .wiki_art import embedded_art

_UI = Path(__file__).with_name("replay_ui")


def _safe_json(value):
    # A script end tag terminates even inert JSON in an HTML document.
    encoded = json.dumps(value, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
    return encoded.replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e")


def render_html(replay: dict) -> str:
    """Return an offline canvas viewer for a replay emitted by the runner."""
    if not isinstance(replay, dict) or not isinstance(replay.get("frames"), list) or not replay["frames"]:
        raise ValueError("a replay needs at least one frame")
    if any(not isinstance(f, dict) or not isinstance(f.get("observation"), dict) for f in replay["frames"]):
        raise ValueError("each frame needs an observation object")
    payload = _safe_json(replay)
    page = (_UI / "page.html").read_text(encoding="utf-8")
    script = "\n".join(
        (_UI / name).read_text(encoding="utf-8")
        for name in ("common.js", "wiki.js", "field.js", "health.js", "strategy.js", "player.js")
    )
    radii = {name: card["stats"]["radius_tiles"] for name, card in SPELLS.items()}
    script = script.replace("__SPELL_RADII__", _safe_json(radii))
    capacities = {slug: spec["hp"] for slug, spec in ROSTER.items()}
    script = script.replace("__TROOP_MAX_HP__", json.dumps(capacities))
    script = script.replace("__WIKI_ART__", _safe_json(embedded_art(replay)))
    return (
        page.replace("__STYLE__", (_UI / "style.css").read_text(encoding="utf-8"))
        .replace("__PLAYER__", script)
        .replace("__REPLAY_PAYLOAD__", payload)
    )
