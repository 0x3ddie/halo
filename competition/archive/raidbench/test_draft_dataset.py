import unittest
from unittest.mock import patch

from . import draft_dataset as dataset
from .combat_catalog import TROOP_COMBAT
from .spell_combat import SPELLS
from .squad_combat import validate_mixed_camp
from .strategy_rules import validate_loadout


class TrainingAssignments(unittest.TestCase):
    def test_test_family_and_test_seed_never_reach_map_generator(self):
        example = dataset.config()["assignments"][0]
        with patch.object(dataset, "strategy_map", side_effect=AssertionError("reserved map opened")):
            for split, family, seed in (
                ("test", example["family"], example["map_seed"]),
                ("train", "paired_rooms", example["map_seed"]),
                ("train", example["family"], 999),
                ("dev", "split_keep", 41),
            ):
                with self.assertRaises(ValueError):
                    dataset.layout_for(split, family, seed)

    def test_splits_unique_and_full_budget(self):
        assignments = dataset.assign(80, 12)
        self.assertEqual(len(assignments), 252)
        self.assertEqual(len({s for _, _, s in assignments}), 252)
        for split, family, seed in assignments[:16]:
            dataset.safe_assignment(split, family, seed)
            choices = dataset.candidates(seed)
            self.assertEqual(choices, dataset.candidates(seed))
            self.assertEqual(len(set(map(dataset.compact, choices.values()))), 5)
            for p in choices.values():
                self.assertEqual(validate_loadout(p), p)
                self.assertEqual(validate_mixed_camp(p["army"], p["squads"]), 352)
                self.assertEqual(sum(TROOP_COMBAT[k]["housing"] * v for k, v in p["cc_troops"].items()), 60)
                for stock, cap in [("spells", 11), ("cc_spells", 4)]:
                    self.assertEqual(sum(SPELLS[k]["housing"] * v for k, v in p[stock].items()), cap)
                self.assertEqual(len(p["heroes"]), 4)
                self.assertIsNotNone(p["siege"])
