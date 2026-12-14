import json
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from . import strategy_training as training


class StubTokenizer:
    tokens = {
        training.ASSISTANT: 1000,
        "<|content_text|>": 1001,
        "<|end_message|>": 1002,
        "<|content_model_end_sampling|>": 1003,
    }
    added_tokens_decoder = dict.fromkeys(tokens.values(), SimpleNamespace(special=True))

    def convert_tokens_to_ids(self, token):
        return self.tokens[token]

    def apply_chat_template(self, messages, **kwargs):
        if kwargs.get("add_generation_prompt"):
            assert len(messages) == 2
            return {"input_ids": [10] * len(messages[1]["content"])}
        assert kwargs == {
            "tokenize": True,
            "return_dict": True,
            "add_generation_prompt": False,
            "truncation": False,
            "padding": False,
        }
        return {
            "input_ids": [10] * len(messages[1]["content"])
            + [1000, 1001, *messages[2]["content"].encode(), 1002, 1003]
        }

    def decode(self, ids, **_):
        return bytes(ids).decode()


def row(n=20):
    return {
        "messages": [
            {"role": "system", "content": "rules"},
            {"role": "user", "content": "q" * n},
            {"role": "assistant", "content": '{"army":{"archer":1}}'},
        ]
    }


class TestStrategyTraining(unittest.TestCase):
    @unittest.skipUnless(find_spec("yaml"), "writing a Halo YAML needs PyYAML")
    def test_budget_counts_full_draft_and_markers(self):
        with tempfile.TemporaryDirectory() as d:
            data = Path(d) / "train-sft.jsonl"
            data.write_text("\n".join(map(json.dumps, [row(), row(260)])) + "\n")
            info = training.audit(data, StubTokenizer(), 512)
            self.assertEqual([r["total_tokens"] for r in info["rows"]], [45, 285])
            self.assertEqual([r["assistant_json_tokens"] for r in info["rows"]], [21, 21])
            self.assertEqual(info["config_max_length"], 512)
            # The ceiling may be smaller than the next 256-token increment but still fit every token.
            info = training.audit(data, StubTokenizer(), 285)
            config = training.build_config(data, info, "checkpoints/demo")
            self.assertEqual(config["dataset"], [str(data.resolve())])
            self.assertEqual(config["conversation_field"], "messages")
            self.assertEqual(config["model_revision"], training.REVISION)
            self.assertEqual(config["max_length"], 285)
            self.assertEqual(config["eval_strategy"], "no")
            self.assertTrue(config["use_peft"] and config["train_on_completions_only"])
            self.assertEqual(config["assistant_message_template"], training.ASSISTANT)
            self.assertTrue(config["train_on_last_assistant_only"])
            self.assertIsNone(config["test_size"])

    def test_refuses_to_write_config_if_even_one_token_would_be_cut(self):
        with (
            tempfile.TemporaryDirectory() as d,
            patch.object(training, "load_tokenizer", return_value=StubTokenizer()),
        ):
            d = Path(d)
            data, report, config = d / "train-sft.jsonl", d / "report.json", d / "train.yaml"
            data.write_text(json.dumps(row()) + "\n")
            with self.assertRaises(SystemExit) as exc, patch("sys.stderr"):
                training.main([str(data), "--out", str(config), "--report", str(report), "--ceiling", "44"])
            self.assertEqual(exc.exception.code, 1)
            self.assertFalse(config.exists())
            self.assertEqual(json.loads(report.read_text())["rows_fitting"], 0)

    def test_refuses_partial_or_malformed_answer(self):
        with (
            patch.object(StubTokenizer, "decode", return_value="{"),
            self.assertRaisesRegex(ValueError, "entire draft"),
        ):
            training.measure(row(), StubTokenizer())
        bad = row()
        bad["messages"].pop()
        with self.assertRaisesRegex(ValueError, "final assistant"):
            training.measure(bad, StubTokenizer())
        bad = row()
        bad["messages"][-1]["content"] = "[]"
        with self.assertRaisesRegex(ValueError, "JSON object"):
            training.measure(bad, StubTokenizer())

    def test_rejects_missing_or_conflicting_input(self):
        with tempfile.TemporaryDirectory() as d:
            file = Path(d) / "empty.jsonl"
            file.write_text("")
            with self.assertRaisesRegex(ValueError, "no demonstrations"):
                training.audit(file, StubTokenizer())
            file.write_text("oops\n")
            with self.assertRaisesRegex(ValueError, "line 1"):
                training.audit(file, StubTokenizer())
            with self.assertRaises(SystemExit), patch("sys.stderr"):
                training.main([str(file), "--out", str(file)])
            self.assertEqual(file.read_text(), "oops\n")
