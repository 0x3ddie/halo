import json
import unittest
from copy import deepcopy
from io import BytesIO
from unittest.mock import patch

from .draft_contract import assistant_message, draft_messages, parse_draft, run_draft
from .draft_evaluate import MANIFEST, assignments, evaluate_board, summarize
from .model import _HTTP, InvalidReply, ModelPolicy, ModelUnavailable
from .strategy_learning import preferences
from .strategy_maps import strategy_map
from .strategy_runner import candidate_loadouts, scouting


class DraftContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.obs = scouting(strategy_map("paired_rooms", 101), 101)
        cls.loadout = candidate_loadouts()["air"]
        cls.manifest = json.loads(MANIFEST.read_text())

    def test_canonical_prefix_and_answer_reach_real_client(self):
        scores = {k: {"stars": 1 if k == "air" else 0, "destruction_pct": 35} for k in candidate_loadouts()}
        pair = preferences("paired_rooms", 101, scores)[0]
        self.assertEqual(pair["prompt"], draft_messages(self.obs))
        self.assertEqual(pair["chosen"], [assistant_message(self.loadout)])
        client = ModelPolicy("http://localhost:8123/v1", "tuned")
        reply = BytesIO(json.dumps({"choices": [{"message": {"content": pair["chosen"][0]["content"]}}]}).encode())
        with patch.object(_HTTP, "open", return_value=reply) as call:
            self.assertEqual(client.draft(self.obs), self.loadout)
        payload = json.loads(call.call_args.args[0].data)
        self.assertEqual(payload["messages"], pair["prompt"])
        self.assertEqual(payload["response_format"], {"type": "json_object"})
        self.assertEqual(payload["max_tokens"], 4096)
        self.assertNotIn("draft_schema", str(payload))

    def test_http_malformed_text_roundtrips_for_repair(self):
        replies = ["answer is omitted", assistant_message(self.loadout)["content"]]
        wire = []

        def server(req, timeout):
            wire.append(json.loads(req.data))
            return BytesIO(json.dumps({"choices": [{"message": {"content": replies[len(wire) - 1]}}]}).encode())

        with patch.object(_HTTP, "open", side_effect=server):
            self.assertEqual(ModelPolicy("http://localhost:8123/v1", "test").draft(self.obs), self.loadout)
        self.assertEqual(wire[1]["messages"][-2], {"role": "assistant", "content": replies[0]})

    def test_dictionary_only_duplicate_keys_and_canonical_order(self):
        canonical = assistant_message(self.loadout)["content"]
        self.assertEqual(json.loads(canonical), self.loadout)
        reverse = dict(reversed(list(self.loadout.items())))
        self.assertEqual(assistant_message(reverse)["content"], canonical)
        self.assertEqual(parse_draft(canonical), self.loadout)
        for bad in [
            '{"army":{},"army":{}}',
            "[]",
            '{"number":NaN}',
            {"army": {"dragon": 1}},
            dict(self.loadout, army=[{"id": "dragon", "count": 1}]),
        ]:
            with self.subTest(bad=bad), self.assertRaises(InvalidReply):
                parse_draft(bad)

    def test_factual_corrections_and_inspections(self):
        bad = dict(self.loadout, army={"dragon": 999})
        replies = iter([bad, {"type": "inspect", "id": "super_dragon", "group": "troops"}, self.loadout])
        calls, trace = [], []

        def send(chat):
            calls.append(deepcopy(chat))
            return next(replies)

        self.assertEqual(run_draft(self.obs, send, trace=trace), self.loadout)
        self.assertEqual([v["event"] for v in trace], ["invalid", "inspect", "accepted"])
        self.assertTrue(calls[1][-1]["content"].startswith("Draft rejected."))
        self.assertIn("source_card", json.loads(calls[2][-1]["content"]))
        self.assertEqual(calls[0], draft_messages(self.obs))
        for reply in ["", {"type": "inspect", "group": "troops", "id": "dragon"}]:
            trace = []
            with self.assertRaises(InvalidReply):
                run_draft(self.obs, lambda _, reply=reply: reply, trace=trace)
            self.assertEqual(sum(v["event"] == "invalid" for v in trace), 3)
            self.assertEqual(sum(v["event"] == "inspect" for v in trace), 6 if isinstance(reply, dict) else 0)

    def test_default_dev_seeds_and_separation(self):
        with patch(
            "competition.raidbench.draft_evaluate.strategy_map", side_effect=AssertionError("no test generation")
        ):
            self.assertEqual(assignments(self.manifest, "dev", [10001])[0]["family"], "split_keep")
            with self.assertRaisesRegex(ValueError, "reserved"):
                assignments(self.manifest, "dev", [self.manifest["assignments"][0]["map_seed"]])
            self.assertEqual(len(assignments(self.manifest, "frozen", [])), 40)  # Reads metadata only.

    def test_invalid_scored_zero_transport_errors_propagate(self):
        manifest = deepcopy(self.manifest)
        manifest["sampling"]["seeds"] = [29]
        item = assignments(manifest, "dev", [123])[0]
        accepted = {"stars": 2, "destruction_pct": 70.0}

        def fake(arm, seed, obs):
            self.assertEqual(seed, 29)
            return lambda chat: self.loadout if arm == "base" else {"picks": []}

        with patch(
            "competition.raidbench.draft_evaluate._episode",
            return_value={"result": accepted, "cast": {}, "unspent": {}},
        ):
            board = evaluate_board(item, manifest, fake)
            summary = summarize([board])
            self.assertEqual(summary["tuned_minus_base"]["stars"]["paired_mean"], -2)
            self.assertEqual(summary["tuned"]["invalid_draft_rate"], 1.0)
            self.assertEqual(summary["base"]["invalid_draft_rate"], 0.0)

            def error(*args):
                raise ModelUnavailable("connection failed")

            with self.assertRaises(ModelUnavailable):
                evaluate_board(item, manifest, error)
