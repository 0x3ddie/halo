import copy
import json
import unittest
from unittest.mock import patch

from .engine import MAX_TICKS
from .model import InvalidReply, ModelUnavailable
from .runner import aggregate, play, verify_replay


class TinyPolicy:
    def draft(self, obs):
        assert not obs["remaining"]
        return {"meteor_golem": 1}

    def __call__(self, obs):
        return {
            "type": "deploy",
            "unit": "meteor_golem",
            "count": 1,
            "side": "N",
            "slot": 2,
        }


class RunnerTests(unittest.TestCase):
    def test_replay_and_tamper(self):
        replay = play("reference", 0, army={"meteor_golem": 1}, frames=True)
        self.assertEqual(
            verify_replay(json.loads(json.dumps(replay))), replay["result"]
        )
        self.assertGreater(replay["automatic_waits"], 0)
        changed = copy.deepcopy(replay)
        changed["frames"][1]["observation"]["stars"] = 3
        with self.assertRaisesRegex(ValueError, "diverges"):
            verify_replay(changed)
        changed = dict(replay, frames=replay["frames"][:-1])
        with self.assertRaisesRegex(ValueError, "ends early"):
            verify_replay(changed)

    def test_scout_and_fight_custom_army(self):
        rows = []
        e = play(
            "split_keep", 2, "model", model=TinyPolicy(), draft=True, examples=rows
        )
        self.assertEqual(e["army"], {"meteor_golem": 1})
        self.assertEqual(e["decisions"], 1)
        self.assertEqual(len(rows), 1)
        self.assertNotIn("split_keep", json.dumps(rows))
        self.assertEqual(len(rows[0]["messages"]), 3)
        self.assertEqual(e["invalid_responses"], 0)
        self.assertFalse(e["frames"])

    def test_bad_reply_spends_tick(self):
        policy = TinyPolicy()
        with patch.object(TinyPolicy, "__call__", side_effect=InvalidReply("invalid")):
            e = play("reference", 0, "model", model=policy)
        self.assertEqual(e["invalid_responses"], MAX_TICKS)
        self.assertEqual((e["result"]["ticks"], e["result"]["stars"]), (MAX_TICKS, 0))

    def test_invalid_draft_is_zero_and_outage_is_not_a_score(self):
        policy = TinyPolicy()
        with patch.object(policy, "draft", return_value={"wizard": 10000}):
            e = play("reference", 0, "model", model=policy, draft=True, frames=True)
        self.assertIsNotNone(e["draft_error"])
        self.assertEqual(verify_replay(e)["stars"], 0)
        with patch.object(
            TinyPolicy, "__call__", side_effect=ModelUnavailable("offline")
        ):
            with self.assertRaises(ModelUnavailable):
                play("reference", 0, "model", model=policy)

    def test_aggregation_keeps_zeroes(self):
        samples = [
            dict(
                family="a",
                result={"stars": i, "destruction_pct": float(i * 25)},
                invalid_responses=0,
            )
            for i in (0, 2)
        ]
        self.assertEqual(aggregate(samples)["mean_stars"], 1)
        self.assertEqual(aggregate(samples)["by_family"]["a"]["episodes"], 2)
