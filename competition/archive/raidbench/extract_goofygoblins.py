"""Extract and check a Goofy Goblins layout from one saved public detail page.

Reads only the publisher's embedded Nuxt data, visible page title, and public
links. The v1 preview codec below was checked against the published detailed
coordinates of all 500 objects on Central CC & Longshot, including 350 walls.
This does not fetch a game layout or verify that it matches the live game.
"""

import argparse
import base64
import binascii
import hashlib
import json
import re
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qs, urlsplit


class ExtractionError(ValueError):
    """The page lacks a consistent, matching published layout."""


class _Page(HTMLParser):
    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.scripts, self.titles, self.canonicals, self.links = [], [], [], set()
        self.inside = None
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "script" and a.get("id") == "__NUXT_DATA__":
            self.inside = "script"
            self.scripts.append("")
        elif tag == "h1":
            self.inside = "h1"
            self.titles.append("")
        elif tag == "link" and "canonical" in (a.get("rel") or "").lower().split():
            self.canonicals.append(a.get("href"))
        elif tag == "a":
            self.links.add(a.get("href"))

    def handle_endtag(self, tag):
        if tag == self.inside:
            self.inside = None

    def handle_data(self, data):
        if self.inside == "script":
            self.scripts[-1] += data
        elif self.inside == "h1":
            self.titles[-1] += data


class _Refs:
    """Read the small subset of Nuxt/devalue used by this page's public fields."""

    def __init__(self, table):
        if not isinstance(table, list) or not table:
            raise ExtractionError("Nuxt data must be a nonempty reference table")
        self.table = table

    def raw(self, i):
        if type(i) is not int or not 0 <= i < len(self.table):
            raise ExtractionError(f"invalid Nuxt reference {i!r}")
        return self.table[i]

    def object(self, i):
        raw = self.raw(i)
        if (
            isinstance(raw, list)
            and len(raw) == 2
            and raw[0] in ("Reactive", "ShallowReactive")
        ):
            raw = self.raw(raw[1])
        if not isinstance(raw, dict):
            raise ExtractionError("expected an object in Nuxt data")
        return raw

    def value(self, i, ancestors=()):
        if i in ancestors or len(ancestors) > 32:
            raise ExtractionError("cyclic or deeply nested reference in layout")
        raw = self.raw(i)
        path = (*ancestors, i)
        if isinstance(raw, dict):
            return {k: self.value(j, path) for k, j in raw.items()}
        if isinstance(raw, list):
            return [self.value(j, path) for j in raw]
        return raw


def placement_digest(buildings):
    """Sha256 of UTF-8 canonical JSON preserving all placement values and order."""
    data = json.dumps(
        buildings,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def _check_geometry(buildings, summary):
    if not isinstance(buildings, list) or not buildings:
        raise ExtractionError("missing detailed placements")
    if (
        type(summary.get("buildingCount")) is not int
        or len(buildings) != summary["buildingCount"]
    ):
        raise ExtractionError("buildingCount disagrees with the detailed placements")

    def xy(x, y):
        if not all(type(n) is int and 0 <= n < 44 for n in (x, y)):
            raise ExtractionError(f"invalid 44×44 coordinate ({x!r}, {y!r})")
        return x, y

    walls, objects = [], []
    for p in buildings:
        if (
            not isinstance(p, dict)
            or not isinstance(p.get("defId"), str)
            or not p["defId"]
        ):
            raise ExtractionError("invalid placement defId")
        pos = xy(p.get("x"), p.get("y"))
        if p["defId"] == "wall":
            walls.append(pos)
        else:
            objects.append(p)

    layout = summary.get("layout")
    if (
        not isinstance(layout, dict)
        or type(layout.get("v")) is not int
        or layout["v"] != 1
    ):
        raise ExtractionError("unsupported compact layout version")
    if not isinstance(layout.get("g"), list) or not isinstance(layout.get("w"), str):
        raise ExtractionError("missing compact placement groups or wall mask")
    # This is a second, separately encoded representation from the same publisher.
    # Preserve any future detailed placement fields even if v1 does not encode them.
    detailed = {(p["defId"], p["x"], p["y"]): p for p in objects}
    if len(detailed) != len(objects):
        raise ExtractionError("duplicate detailed object of the same type and position")
    grouped = []
    for group in layout["g"]:
        if (
            not isinstance(group, list)
            or len(group) < 3
            or len(group) % 2 != 1
            or not isinstance(group[0], str)
        ):
            raise ExtractionError("malformed compact building group")
        for i in range(1, len(group), 2):
            grouped.append((group[0], *xy(group[i], group[i + 1])))
    if Counter(grouped) != Counter(detailed.keys()):
        raise ExtractionError(
            "compact building coordinates disagree with detailed placements"
        )

    try:
        raw = base64.b64decode(layout["w"], validate=True)
    except (ValueError, binascii.Error) as exc:
        raise ExtractionError("invalid base64 wall mask") from exc
    if len(raw) != 44 * 44 // 8:
        raise ExtractionError("invalid wall mask length for the v1 44×44 board")
    mask = {(i % 44, i // 44) for i in range(44 * 44) if raw[i // 8] & (1 << (i % 8))}
    if len(set(walls)) != len(walls) or mask != set(walls):
        raise ExtractionError(
            "compact wall coordinates disagree with detailed placements"
        )

    aliases = {"m": "mode", "f": "facing", "t": "troops"}
    want = {}
    for i, key in enumerate(grouped):
        p = detailed[key]
        for short, long in aliases.items():
            if long in p:
                want[i, short] = p[long]
    extras = layout.get("e", [])
    if not isinstance(extras, list):
        raise ExtractionError("malformed compact placement extras")
    got = {}
    for extra in extras:
        if (
            not isinstance(extra, dict)
            or type(extra.get("i")) is not int
            or not 0 <= extra["i"] < len(grouped)
        ):
            raise ExtractionError("invalid compact placement extra index")
        for short, val in extra.items():
            if short != "i":
                if short not in aliases or (extra["i"], short) in got:
                    raise ExtractionError(
                        "unsupported or duplicate compact placement extra"
                    )
                got[extra["i"], short] = val
    if got != want:
        raise ExtractionError(
            "compact modes, facings or troops disagree with detailed placements"
        )


def extract_layout(html, slug, title=None):
    """Return original base fields and checked source metadata, without network access."""
    if not isinstance(slug, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", slug):
        raise ExtractionError("invalid base slug")
    url = f"https://goofygoblins.gg/base/{slug}"
    page = _Page(html)
    if len(page.scripts) != 1 or len(page.titles) != 1:
        raise ExtractionError(
            "expected one published title and one __NUXT_DATA__ script"
        )
    if page.canonicals and page.canonicals != [url]:
        raise ExtractionError("requested slug does not match canonical page URL")
    try:
        refs = _Refs(json.loads(page.scripts[0]))
        sources = refs.object(refs.object(0)["data"])
        candidates = []
        for ref in sources.values():
            if type(ref) is not int or ref < 0:
                continue
            item = refs.raw(ref)
            if not isinstance(item, dict) or not {"base", "published"} <= item.keys():
                continue
            bp = refs.object(item["base"])
            if refs.value(bp["slug"]) == slug:
                candidates.append(item)
        if len(candidates) != 1:
            raise ExtractionError(f"expected exactly one published base for {slug!r}")
        item = candidates[0]
        base = refs.value(item["base"])
        pub = refs.object(item["published"])
        summ = refs.object(pub["summary"])
        # Read only required fields. The other Nuxt state can include arbitrary
        # application settings, avatar URLs, counts, or framework sentinels.
        summary = {
            k: refs.value(summ[k])
            for k in (
                "slug",
                "name",
                "thLevel",
                "buildingCount",
                "layout",
                "credit",
                "publishedAt",
                "inGameUrl",
            )
        }

        def public(field):
            return refs.value(pub[field]) if field in pub else None

        name = base["name"]
        if (
            name != public("name")
            or name != summary["name"]
            or name != page.titles[0].strip()
            or (title is not None and name != title)
            or summary["slug"] != slug
            or type(base["thLevel"]) is not int
            or summary["thLevel"] != base["thLevel"]
        ):
            raise ExtractionError(
                "base name, slug or Town Hall disagrees with published identity"
            )
        _check_geometry(base["buildings"], summary)
        game_url = public("inGameUrl")
        if game_url != summary["inGameUrl"]:
            raise ExtractionError("published game links disagree")
        if game_url is not None:
            parts = urlsplit(game_url)
            parsed = parse_qs(parts.query)
            if (
                parts.scheme != "https"
                or parts.netloc != "link.clashofclans.com"
                or parsed.get("action") != ["OpenLayout"]
                or len(parsed.get("id", [])) != 1
                or not parsed["id"][0].startswith(f"TH{base['thLevel']}:")
                or game_url not in page.links
            ):
                raise ExtractionError("invalid or unconfirmed published in-game link")
        credit = summary["credit"] or {}
        if not isinstance(credit, dict):
            raise ExtractionError("invalid public credit")
        return {
            **base,
            "source": {
                "url": url,
                "authorHandle": credit.get("handle"),
                "publishedAt": summary["publishedAt"],
                "inGameUrl": game_url,
                "notes": public("notes"),
                "buildingCount": summary["buildingCount"],
                "gridSize": 44,
                "placementDigestSha256": placement_digest(base["buildings"]),
            },
        }
    except ExtractionError:
        raise
    except (KeyError, IndexError, TypeError, ValueError, RecursionError) as exc:
        raise ExtractionError(f"invalid page data: {exc}") from exc


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_html", type=Path)
    parser.add_argument("--slug", required=True)
    parser.add_argument("--title", help="also require the exact published title")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        document = extract_layout(
            args.input_html.read_text(encoding="utf-8"), args.slug, args.title
        )
        args.output.write_text(
            json.dumps(document, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
            encoding="utf-8",
        )
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Extraction failed: {exc}\n")


if __name__ == "__main__":
    main()
