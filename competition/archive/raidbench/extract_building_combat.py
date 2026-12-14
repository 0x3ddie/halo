"""Refresh pinned Home Village building combat rows using their original wiki revisions.

Explicit network-only maintenance utility. Requires beautifulsoup4.
Run as a module; the installed simulator reads the committed JSON offline.
"""

import json
import re
from pathlib import Path
from urllib.parse import quote, urlencode
from urllib.request import urlopen

from bs4 import BeautifulSoup


def rebuild():
    out = Path(__file__).with_name("data") / "building_combat.json"
    old = json.loads(out.read_text())
    result = {}
    for k in sorted(old):
        if k in {"siege_machines", "healing", "clan_castle_troops"}:
            continue
        query = urlencode({"action": "parse", "oldid": old[k]["revision"], "prop": "text|revid", "format": "json"})
        with urlopen("https://clashofclans.fandom.com/api.php?" + query, timeout=20) as response:
            j = json.load(response)["parse"]
        assert j["revid"] == old[k]["revision"]
        tables = []
        for table in BeautifulSoup(j["text"]["*"], "html.parser").select("table.wikitable"):
            tables.append(
                [
                    [" ".join(cell.stripped_strings) for cell in tr.find_all(["td", "th"], recursive=False)]
                    for tr in table.find_all("tr")
                ]
            )
        # Select ordinary max TH19, excluding supercharges/Capital/Builder Base.
        i = {
            "town_hall": next((i for i, t in enumerate(tables) if "TH Level" in t[0] and "Hitpoints" in t[0]), 0),
            "helper_hut": next((i for i, t in enumerate(tables) if "Hitpoints" in t[0]), 0),
            "crafting_station": 1,
            "inferno_tower": 2,
            "multi_gear_tower": 1,
            "guardian_shrine_longshot": 1,
        }.get(k, 0)

        def row(i, tables=tables):
            # Fandom colspan tables may have more data cells than headers.
            return dict(zip(tables[i][0], tables[i][-1], strict=False))

        a = row(i)
        special = {
            "crafting_station": 0,
            "inferno_tower": 3,
            "multi_gear_tower": 3,
            "guardian_shrine_longshot": 0,
            "revenge_tower": 3,
            "firespitter": 2,
            "bomb_tower": 2,
        }.get(k)
        if special is None:
            special = next(
                (
                    n
                    for n, t in enumerate(tables)
                    if "Attack Speed" in t[0] and ("Range" in t[0] or "Activation Range" in t[0])
                ),
                None,
            )
        b = row(special) if special is not None else {}

        def num(v):
            m = re.search(r"-?[0-9]+(?:\.[0-9]+)?", str(v).replace(",", ""))
            return float(m[0]) if m else None

        def match(row, rx):
            return next((v for h, v in row.items() if re.fullmatch(rx, h, re.I)), None)

        hp = num(a.get("Hitpoints", a.get("HP")))
        assert hp and hp > 0, (k, a)
        stat = {
            h: v
            for h, v in a.items()
            if any(
                w in h.lower()
                for w in ["damage", "hitpoint", "target", "repair", "capacity", "push strength", "storage capacity"]
            )
            and "storage" not in h.lower()
        }
        if k == "revenge_tower":
            a = row(2)
            stat["stage_1_2_3"] = [dict(list(row(n).items())[: len(tables[n][0]) - 5]) for n in [2, 4, 6]]
        if k == "crafting_station":
            a = {**a, **row(2)}
            stat["hit"] = row(2)["Damage per Hit"]
            stat["explosion_damage"] = row(3)["Explosion Damage"]
        raw_hit = match(a, r"(Base )?Damage per (?:Attack|Shot|Hit)(?: \(Primary(?: Target)?\))?\**")
        raw_dps = match(a, r"(Base )?Damage per Second(?: per (?:Archer|Target))?\**")
        r = b.get("Range", b.get("Activation Range", "0"))
        rs = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", r)]
        cadence = num(b.get("Attack Speed"))
        hit = num(raw_hit)
        dps = num(raw_dps)
        if dps is None and hit and cadence:
            dps = hit / cadence
        if not cadence and dps and hit:
            cadence = hit / dps
        if k == "builder_s_hut":
            rs = [7]
        if k == "spiky_tower":
            rs = [11]
        if k == "clan_castle":
            rs = [13]
        text = b.get("Unit Type Targeted", b.get("Targets", "")).lower()
        target = (
            "both"
            if "air" in text and "ground" in text
            else ("air" if "air" in text else "ground" if "ground" in text else "none")
        )
        if k in ["builder_s_hut", "spiky_tower"]:
            target = "both"
        if k == "x_bow":
            target = "ground"
        area = b.get("Damage Type", "")
        rad = re.search(r"(?:splash|radius).*?(\d+(?:\.\d+)?)", area, re.I)
        if k == "guardian_shrine_longshot":
            rad = None
        result[k] = {
            "level": int(num(a.get("Level", a.get("TH Level", 1)))),
            "hp": hp,
            "dps": dps or 0,
            "hit": hit or 0,
            "interval": cadence or 0,
            "range": max(rs, default=0),
            "min_range": min(rs) if len(rs) > 1 else 0,
            "targets": target,
            "splash": num(b.get("Damage Radius")) or (float(rad[1]) if rad else 0),
            "counts": stat,
            "attack": b,
            "revision": j["revid"],
            "page": "https://clashofclans.fandom.com/wiki/" + quote(j["title"].replace(" ", "_"), safe="/"),
        }
    out.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    rebuild()
