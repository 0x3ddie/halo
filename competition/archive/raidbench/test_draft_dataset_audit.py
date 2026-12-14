import json
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from . import draft_dataset_audit as a
from .strategy_runner import candidate_loadouts


def record(family="central_keep", split="train", seed=47):
    return {"family": family, "split": split, "seed": seed, "ruleset": a.RULESET, "controller": a.CONTROLLER}


def fake_score(k, count, stars):
    return {
        "id": k,
        "draft": candidate_loadouts()[k],
        "result": {
            "done": True,
            "destroyed": count,
            "total_buildings": 10,
            "stars": stars,
            "destruction_pct": 10 * count,
        },
    }


class AuditTest(unittest.TestCase):
    def test_reserved_guard_fails_before_map_loader_can_see_any_board(self):
        with TemporaryDirectory() as t:
            p = Path(t)
            reserved, _ = a.reserved()
            bad = next(iter(reserved))
            rows = [record(), record(seed=bad)]
            (p / "scores.jsonl").write_text("".join(json.dumps(x) + "\n" for x in rows))
            with patch.object(a, "strategy_map", side_effect=AssertionError("map generator invoked")) as loader:
                with self.assertRaisesRegex(ValueError, "reserved"):
                    a.audit(p)
                loader.assert_not_called()

    def test_guard_rejects_test_published_and_mislabeled_families(self):
        seeds, families = a.reserved()
        for r in (
            record("split_keep"),
            record("central_cc_longshot"),
            record("crossroads", "dev"),
            record("central_keep", "test"),
            record(seed=42),
        ):
            with self.assertRaises(ValueError):
                a.guard_assignment(r, seeds, families)

    def test_rank_uses_stars_first_and_ignores_ties(self):
        row = {"candidates": [fake_score("air", 4, 1), fake_score("hogs", 4, 0)], "winner": "air"}
        self.assertEqual(a.checked_winner(row, 10), candidate_loadouts()["air"])
        row["candidates"][1]["result"].update(stars=1)
        with self.assertRaisesRegex(ValueError, "strict highest"):
            a.checked_winner(row, 10)
        row["winner"] = None
        self.assertIsNone(a.checked_winner(row, 10))

    def test_bad_result_or_draft_refused_and_no_duplicate_candidates(self):
        base = {"candidates": [fake_score("air", 4, 1), fake_score("hogs", 3, 0)], "winner": "air"}
        for key, val in (("done", False), ("destruction_pct", 39.39), ("stars", 3), ("total_buildings", 11)):
            r = deepcopy(base)
            r["candidates"][0]["result"][key] = val
            with self.assertRaises(ValueError):
                a.checked_winner(r, 10)
        r = deepcopy(base)
        r["candidates"][1]["draft"] = r["candidates"][0]["draft"]
        with self.assertRaisesRegex(ValueError, "twice"):
            a.checked_winner(r, 10)
        r = deepcopy(base)
        r["candidates"][0]["draft"]["army"] = {"rubbish": 2}
        with self.assertRaises(ValueError):
            a.checked_winner(r, 10)

    def test_symmetry_near_and_exact_dupes(self):
        points = [("a", 1, 2, 1, 3), ("b", 4, 0, 2, 2), ("c", 0, 5, 1, 1)]
        forms = a.transform_buildings(points, 8, 8)
        am = a.Board("a", "train", "1", forms)
        mirrored = a.Board("b", "dev", "2", a.transform_buildings(forms[6], 8, 8))
        with self.assertRaisesRegex(ValueError, "near-duplicate"):
            a.compare_geometry([am, mirrored])
        with self.assertRaisesRegex(ValueError, "duplicate public geometry"):
            a.compare_geometry([am, am])
        different = a.Board("c", "dev", "3", a.transform_buildings([("other", 0, 0, 1, 1)], 8, 8))
        checked = a.compare_geometry([am, different])
        self.assertEqual(checked["comparisons"]["dev/train"]["pairs"], 1)
        self.assertEqual(checked["comparisons"]["dev/train"]["highest_similarity"], 0)

    def test_public_signature_does_not_include_hidden_trap_types(self):
        layout = {
            "width": 8,
            "height": 8,
            "buildings": [{"kind": "x", "footprint": [1, 2, 3, 3]}],
            "walls": [[3, 2], [1, 1]],
            "placements": [{"source": "hidden"}],
            "id": "not scouted",
        }
        g = a.public_geometry(layout)
        self.assertEqual(set(g), {"size", "buildings", "walls"})
        self.assertEqual(g["walls"], [[1, 1], [3, 2]])
