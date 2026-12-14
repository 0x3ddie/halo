"""Build the max-TH19 squad catalog from revision-pinned Fandom tables (optional bs4)."""

import argparse
import json
import re
from pathlib import Path

PAGES = {
    "barch_squad": ("Barch Squad", 626857),
    "giant_wizard_squad": ("Giant Wizard Squad", 626861),
    "wall_breaker_squad": ("Wall Breaker Squad", 626860),
    "minion_squad": ("Minion Squad", 626862),
    "balloon_squad": ("Balloon Squad", 626863),
    "golem_witch_squad": ("Golem Witch Squad", 626864),
    "hog_rider_squad": ("Hog Rider Squad", 626865),
    "miner_squad": ("Miner Squad", 626866),
    "healer_squad": ("Healer Squad", 626867),
    "pekka_titan_squad": ("P.E.K.K.A Titan Squad", 626868),
    "dragon_squad": ("Dragons Squad", 626869),
    "baby_dragon_squad": ("Baby Dragon Squad", 626870),
}
OFFICIAL = "https://supercell.com/en/games/clashofclans/blog/release-notes/the-clash-of-titans-update-is-rolling-out/"
DESCRIPTIONS = {
    "splash_resistance": "Limits the number of members of this deployed squad hit by the same area strike.",
    "stealthy_start": "Members start invisible to direct targeting. Nearby area hits may still damage them.",
    "trap_sense": "Reduces damage only from damaging traps. It does not reduce ordinary defense damage.",
    "shielded_start": "Members cannot take damage for the opening seconds after deployment.",
    "focus_attack": "Members share a target when both could attack it.",
    "tantrum": "Other members of this same squad do not suppress the Baby Dragon's isolation bonus.",
}


def article(title, revision):
    from bs4 import BeautifulSoup  # noqa: PLC0415 - optional rebuild dependency

    import requests  # noqa: PLC0415 - optional rebuild dependency

    response = requests.get(
        "https://clashofclans.fandom.com/api.php",
        params={"action": "parse", "page": title, "prop": "text|revid", "redirects": 1, "format": "json"},
        timeout=25,
    )
    response.raise_for_status()
    page = response.json()["parse"]
    if page["title"] != title or page["revid"] != revision:
        raise ValueError("unexpected Fandom revision")
    soup = BeautifulSoup(page["text"]["*"], "html.parser")
    tables = []
    for table in soup.select("table.wikitable"):
        rows = []
        for tr in table.select("tr"):
            if tr.find_parent("table") is table:
                rows.append([" ".join(c.stripped_strings) for c in tr.find_all(("td", "th"), recursive=False)])
        tables.append(rows)
    return tables


def parse(title, revision, tables):
    facts = dict(zip(tables[0][0], tables[0][1], strict=True))
    last = dict(zip(tables[1][0], tables[1][-1], strict=True))
    assert last["Level"] == "3"
    housing = int((facts.get("Housing Space") or last["Housing Space"]).split()[0])
    troops = {}
    for name, count in re.findall(r"([A-Za-z. ]+?)\s+x(\d+)", facts["Units Deployed"]):
        troops[name.strip().lower().replace(".", "").replace(" ", "_")] = int(count)
    ability = facts["Special Ability"].lower().replace(" ", "_")
    value_key = {
        "splash_resistance": "Splash Resistance (Troop Limit)",
        "stealthy_start": "Invisibility Duration",
        "trap_sense": "Trap Damage Reduction",
        "shielded_start": "Invulnerability Duration",
    }
    value = int(re.search(r"\d+", last[value_key[ability]]).group()) if ability in value_key else None
    barracks = int(facts["Squad Barracks Level Required"])
    return {
        "name": title,
        "housing": housing,
        "troops": troops,
        "ability": ability,
        "value": value,
        "level": 3,
        "unlock_th": barracks + 7,
        "squad_barracks_level": barracks,
        "donatable": False,
        "description": DESCRIPTIONS[ability],
        "revision": revision,
        "source_url": f"https://clashofclans.fandom.com/wiki/{title.replace(' ', '_')}?oldid={revision}",
        "official_url": OFFICIAL,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=Path(__file__).with_name("data") / "squad_combat.json")
    args = p.parse_args()
    data = {k: parse(title, revision, article(title, revision)) for k, (title, revision) in PAGES.items()}
    args.out.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
