"""External TH19 diagnostic. Source geometry is independent of the synthetic splits."""

from copy import deepcopy
from pathlib import Path
import json
from .extract_goofygoblins import placement_digest
from .goofy_layout import to_raid_layout, _MODES, TRAPS
from .layouts import PROFILES

PACK = Path(__file__).with_name("data") / "published_th19.json"


def published(source):
    if source["source"]["placementDigestSha256"] != placement_digest(source["buildings"]):
        raise ValueError("placement digest mismatch")
    normalized = deepcopy(source)
    changes = []
    for idx, p in enumerate(normalized["buildings"]):
        k = p["defId"]
        if k in TRAPS or k == "hero-banner":
            continue
        old = p.pop("mode", None)
        new = next(iter(_MODES.get(k, (None,))))
        if new:
            p["mode"] = new
        if old != new:
            changes.append([idx, k, old, new])
    layout = to_raid_layout(normalized, PROFILES)
    if len(layout["walls"]) != 350 or len(layout["placements"]) != 500:
        raise ValueError("expected complete TH19 inventory")
    # The legacy geometry converter accepts a single preset per type. Restore
    # the unmodified records before any scouting or strategic combat takes place.
    for item, raw in zip(layout["placements"], source["buildings"], strict=True):
        item["source"] = deepcopy(raw)
    for b in layout["buildings"]:
        raw = source["buildings"][b["source_index"]]
        if raw.get("mode"):
            b["mode"] = raw["mode"]
            if b["source_type"] == "guardian-shrine":
                b["kind"] = "guardian_shrine_" + raw["mode"]
    layout["audit"]["standardized_modes"] = [v for v in changes if v[2] is None]
    layout["audit"]["unmodeled_modes"] = [
        v for v in changes if v[2] is not None and v[1] in ("crafting-station", "town-hall", "mortar")
    ]
    layout["source_metadata"] = {k: v for k, v in source.items() if k != "buildings"}
    return layout


def layouts():
    sources = json.loads(PACK.read_text())
    result = [published(x) for x in sources]
    if len(result) != 12 or len({tuple(sorted(map(tuple, x["walls"]))) for x in result}) != 12:
        raise ValueError("expected 12 distinct wall layouts")
    return result
