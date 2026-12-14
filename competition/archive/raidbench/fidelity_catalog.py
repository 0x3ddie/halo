"""Cross-check the pinned runtime cards against Goblins Farm's 19.32.5 public tables."""

from pathlib import Path
from collections import Counter
import json
import re
import sys

DATA = Path(__file__).with_name("data")


def compare(snapshot):
    def load(name):
        return json.loads((DATA / (name + "_combat.json")).read_text())

    units = load("troop")["profiles"]
    db = {
        "troops": units,
        "heroes": units,
        "pets": units,
        "buildings": load("building"),
        "traps": load("trap"),
        "squads": load("squad"),
        "spells": load("spell")["cards"],
    }
    aliases = {"builders_hut": "builder_s_hut", "dragons_squad": "dragon_squad"}
    counts = {}
    mismatches = []
    for group, cards in db.items():
        count = Counter()
        for slug, (row, facts) in snapshot[group].items():
            key = aliases.get(slug, slug.removesuffix("_spell"))
            if key not in cards or key in ("crafting_station", "town_hall"):
                count["unmatched"] += 1
                continue
            card = cards[key]
            count["matched"] += 1
            fields = {}
            if group != "troops":
                fields["level"] = row[0]
            if group in ("troops", "heroes", "pets", "buildings"):
                fields["hp"] = row[1]
            if (
                group in ("troops", "heroes", "pets")
                and card.get("dps")
                and card.get("damage_mode") not in ("ramp", "burst")
            ):
                fields["dps"] = row[2]
            if group == "traps":
                fields["trigger_radius"] = facts["Trigger radius"].split()[0]
                if " damage" in row[1]:
                    fields["damage"] = row[1].split()[0]
            if group in ("spells", "troops"):
                fields["housing"] = facts.get("Housing space")
            if group == "squads":
                fields["housing"] = row[3] if row[3].isdigit() else facts["Housing space"]
            for name, value in fields.items():
                if value is None or not re.fullmatch(r"[\d,.]+", value):
                    continue
                expected = float(value.replace(",", ""))
                actual = card.get(name)
                count["compared"] += 1
                if actual != expected:
                    count["differences"] += 1
                    mismatches.append([group, key, name, actual, expected])
        counts[group] = count
    return dict(build="19.32.5", tables=counts, differences=mismatches)


if __name__ == "__main__":
    root = Path(sys.argv[1])
    snap = {}
    for name in ("troops", "heroes", "pets", "buildings", "spells", "traps", "squads"):
        doc = json.loads((root / (name + ".json")).read_text())
        assert doc["game_build"] == "19.32.5"
        snap[name] = {
            e["slug"].replace("-", "_"): (e["tables"][0]["rows"][-1][:4], e["facts"]) for e in doc["entries"]
        }
    print(json.dumps(compare(snap), indent=2))
