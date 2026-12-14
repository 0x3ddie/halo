import json
import unittest
from unittest.mock import patch

from . import entry_dataset as data
from .entry_export import prompt, targets
from .strategy_maps import strategy_map
from .strategy_runner import scouting


class EntryDataTest(unittest.TestCase):
    def test_reproduce_development_prompts(self):
        for i, line in enumerate(data.KIT.read_text().splitlines()):
            seed = 900000 + i
            self.assertEqual(prompt(scouting(strategy_map("split_keep", seed), seed)), json.loads(line)["messages"])

    def test_train_only(self):
        with patch.object(data, "layout_for", side_effect=AssertionError):
            for i in (-1, data.COUNT, 900000):
                with self.assertRaises(ValueError):
                    data.score(i)

    def test_reward_order_and_ties(self):
        winners, rewards = targets({"N": [1, 99.0], "E": [2, 50.0], "S": [2, 50.0], "W": [0, 20.0]})
        self.assertEqual(winners, ["E", "S"])
        self.assertGreater(rewards[1], rewards[0])
        self.assertEqual(rewards[1], rewards[2])
        with self.assertRaises(ValueError):
            targets({"N": [1, 50]})
