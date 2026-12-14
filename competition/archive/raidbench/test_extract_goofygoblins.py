import base64
import contextlib
import hashlib
import io
import json
import tempfile
import unittest
from html import escape
from pathlib import Path

from .extract_goofygoblins import (
    ExtractionError,
    extract_layout,
    main,
    placement_digest,
)

SLUG = "fixtureId"
NAME = "Central & Offset"
GAME = "https://link.clashofclans.com/en?action=OpenLayout&id=TH19%3AHV%3Aexample"
URL = "https://goofygoblins.gg/base/" + SLUG
# Precomputed wall (x=2,y=1): bit 46 of a 44-wide board is bit 6 of byte 5.
WALLS = base64.b64encode(bytes(5) + bytes([64]) + bytes(236)).decode()


def documents():
    base = {
        "slug": SLUG,
        "name": NAME,
        "thLevel": 19,
        "updatedAt": "2026-12-01T01:01:02Z",
        "createdAt": "2026-12-01T01:00:02Z",
        "sketch": {"tiles": {}, "labels": [""]},
        "sceneryId": None,
        "buildings": [
            {
                "defId": "clan-castle",
                "x": 5,
                "y": 3,
                "troops": "1x76",
                "custom": {"preserve": True},
            },
            {
                "defId": "air-sweeper",
                "x": 18,
                "y": 30,
                "facing": 225,
                "mode": "test-mode",
            },
            {"defId": "wall", "x": 2, "y": 1},
        ],
    }
    summary = {
        "slug": SLUG,
        "name": NAME,
        "thLevel": 19,
        "buildingCount": 3,
        "layout": {
            "v": 1,
            "g": [["clan-castle", 5, 3], ["air-sweeper", 18, 30]],
            "w": WALLS,
            "e": [{"i": 0, "t": "1x76"}, {"i": 1, "f": 225, "m": "test-mode"}],
        },
        "inGameUrl": GAME,
        "credit": {"handle": "builder"},
        "publishedAt": "2026-12-02T00:00:00Z",
    }
    return base, {
        "summary": summary,
        "name": NAME,
        "inGameUrl": GAME,
        "notes": "Example",
    }


def page(base, publication, slug=SLUG, h1=NAME):
    # Build the same integer-reference structure as Nuxt, independent of the
    # production decoder. Indices need not match the downloaded page's order.
    table = [None]

    def ref(val):
        idx = len(table)
        table.append(None)
        if isinstance(val, dict):
            table[idx] = {k: ref(x) for k, x in val.items()}
        elif isinstance(val, list):
            table[idx] = [ref(x) for x in val]
        else:
            table[idx] = val
        return idx

    record = {"base": base, "published": publication}
    obj = ref({"unrelated": {"name": "ignore"}, "dynamicallyGeneratedKey": record})
    table.append(["ShallowReactive", obj])
    table[0] = {"data": len(table) - 1, "arbitrary-unused-framework-field": -1}
    return (
        f'<html><head><link rel="canonical" href="https://goofygoblins.gg/base/{slug}"></head>'
        f'<h1>{escape(h1)}</h1><a href="{escape(GAME)}">Copy it in the game</a>'
        f'<script type="application/json" id="__NUXT_DATA__">{json.dumps(table)}</script></html>'
    )


class GoofyGoblinsTest(unittest.TestCase):
    def test_preserves_all_fields_and_checks_published_identity(self):
        b, p = documents()
        obj = extract_layout(page(b, p), SLUG, NAME)
        self.assertEqual({k: v for k, v in obj.items() if k != "source"}, b)
        self.assertEqual(obj["source"]["authorHandle"], "builder")
        self.assertEqual(obj["source"]["url"], URL)
        self.assertEqual(obj["source"]["inGameUrl"], GAME)
        self.assertEqual(obj["source"]["buildingCount"], 3)
        self.assertEqual(obj["source"]["gridSize"], 44)
        self.assertEqual(
            obj["source"]["placementDigestSha256"],
            hashlib.sha256(
                json.dumps(
                    b["buildings"], sort_keys=True, separators=(",", ":")
                ).encode()
            ).hexdigest(),
        )
        self.assertNotEqual(
            placement_digest(list(reversed(b["buildings"]))),
            obj["source"]["placementDigestSha256"],
        )

    def test_wrong_slug_or_title(self):
        b, p = documents()
        for html, slug, title in [
            (page(b, p), "other", None),
            (page(b, p, slug="other"), "other", None),
            (page(b, p), SLUG, "wrong"),
            (page(b, p, h1="Other"), SLUG, None),
        ]:
            with (
                self.subTest(slug=slug, title=title),
                self.assertRaises(ExtractionError),
            ):
                extract_layout(html, slug, title)
        p["summary"]["slug"] = "different"
        with self.assertRaisesRegex(ExtractionError, "identity"):
            extract_layout(page(b, p), SLUG)

    def test_geometry_mismatches(self):
        def mutate(which, b, p):
            compact = p["summary"]["layout"]
            if which == "wrong count":
                p["summary"]["buildingCount"] = 2
            if which == "coordinate drift":
                b["buildings"][0]["x"] = 6
            if which == "bounds":
                b["buildings"][0]["x"] = 44
            if which == "bool coordinate":
                compact["g"][0][1] = True
            if which == "wall drift":
                b["buildings"][2]["x"] = 1
            if which == "wrong encoding":
                compact["w"] = "%%"
            if which == "wrong length":
                compact["w"] = "AA=="
            if which == "corrupt facing":
                compact["e"][1]["f"] = 90
            if which == "missing mode":
                del compact["e"][1]["m"]
            if which == "wrong version":
                compact["v"] = 2

        for which in [
            "wrong count",
            "coordinate drift",
            "bounds",
            "bool coordinate",
            "wall drift",
            "wrong encoding",
            "wrong length",
            "corrupt facing",
            "missing mode",
            "wrong version",
        ]:
            with self.subTest(which=which):
                b, p = documents()
                mutate(which, b, p)
                with self.assertRaises(ExtractionError):
                    extract_layout(page(b, p), SLUG)

    def test_anchors_and_missing_payload(self):
        b, p = documents()
        with self.assertRaisesRegex(ExtractionError, "in-game"):
            extract_layout(
                page(b, p).replace('href="' + escape(GAME) + '"', 'href="/elsewhere"'),
                SLUG,
            )
        with self.assertRaises(ExtractionError):
            extract_layout("<h1>X</h1>", SLUG)

    def test_offline_cli_only_writes_when_valid(self):
        with tempfile.TemporaryDirectory() as directory:
            html = Path(directory) / "input.html"
            output = Path(directory) / "out.json"
            b, p = documents()
            html.write_text(page(b, p))
            args = [str(html), "--slug", SLUG, "--title", NAME, "--output", str(output)]
            main(args)
            good = output.read_bytes()
            self.assertEqual(json.loads(good)["buildings"], b["buildings"])
            b["buildings"][0]["x"] = 11
            html.write_text(page(b, p))
            with (
                self.assertRaises(SystemExit),
                contextlib.redirect_stderr(io.StringIO()),
            ):
                main(args)
            self.assertEqual(output.read_bytes(), good)
