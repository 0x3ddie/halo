import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from .run_dashboard import link, render


class DashboardTest(unittest.TestCase):
    def test_partial_scoreboard_does_not_invent_results(self):
        with TemporaryDirectory() as tmp:
            page = render(tmp, {"results": [], "selected": [{"target": "C"}], "total_cost_usd": 0})
        self.assertIn("0 of 1 raids complete.", page)
        self.assertNotIn("beat the best script", page)
        self.assertNotRegex(page, "[·•]")

    def test_paired_win_ranks_stars_before_destruction(self):
        outcome = {"stars": 1, "destroyed": 38, "destruction_pct": 41.758}
        script = {"stars": 0, "destroyed": 40, "destruction_pct": 43.956}
        loadout = {k: {} for k in ["army", "squads", "heroes", "spells", "cc_spells", "cc_troops"]} | {"siege": None}
        row = {
            "target": "B",
            "name": "Staggered Courts",
            "family": "staggered_courts",
            "seed": 41,
            "result": outcome,
            "script_result": script,
            "loadout": loadout,
            "reason": "<free scout>",
            "script": "air",
            "replay": "B/replay.html",
        }
        run = {"selected": [{"target": "B"}], "results": [row], "total_cost_usd": 0.0193}
        with TemporaryDirectory() as tmp:
            page = render(tmp, run)
            self.assertIn("beat the best script on 1 of 1", page)
            self.assertIn("&lt;free scout&gt;", page)
            self.assertIn("Pending", page)
            self.assertNotRegex(page, "[·•]")
            (Path(tmp) / "same-army-control.json").write_text(
                json.dumps(
                    {"results": {"B": {"family": row["family"], "seed": 42, "loadout": loadout, "result": script}}}
                )
            )
            with self.assertRaisesRegex(ValueError, "does not match"):
                render(tmp, run)

    def test_links_stay_in_run_folder(self):
        for path in ("https://example.com", "/other", "../other"):
            with self.assertRaises(ValueError):
                link(path, "Replay")
        self.assertIn('href="B/replay.html"', link("B/replay.html", "Replay"))
