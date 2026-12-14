import contextlib
import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from . import modal_draft_train as launcher


class PlanTest(unittest.TestCase):
    def pack(self, folder):
        line = {
            "messages": [
                {"role": "system", "content": "s"},
                {"role": "user", "content": "u"},
                {"role": "assistant", "content": '{"army":{"archer":4}}'},
            ]
        }
        payload = (json.dumps(line) + "\n").encode()
        (folder / "train-sft.jsonl").write_bytes(payload)
        row = {
            "line": 1,
            "total_tokens": 40,
            "tokens_before_assistant": 28,
            "assistant_json_tokens": 8,
        }
        report = {
            "model": launcher.MODEL,
            "revision": launcher.REVISION,
            "dataset_sha256": hashlib.sha256(payload).hexdigest(),
            "ceiling": 8192,
            "max_total_tokens": 40,
            "config_max_length": 256,
            "rows_fitting": 1,
            "rows": [row],
        }
        (folder / "token-audit.json").write_text(json.dumps(report))
        return report

    def test_portable_local_plan_and_changed_input_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            r = self.pack(folder)
            data, audit = launcher.checked_inputs(folder)
            self.assertEqual(audit["dataset_sha256"], hashlib.sha256(data).hexdigest())
            _, _, p = launcher.prepare(folder, run_id="fixture")
            c = p["config"]
            self.assertEqual(c["model_revision"], launcher.REVISION)
            self.assertEqual(c["dataset"], ["/raid-input/train-sft.jsonl"])
            self.assertEqual(c["output_dir"], "/raid-volume/runs/fixture/adapter")
            self.assertIsNone(c["test_size"])
            self.assertEqual(c["eval_strategy"], "no")
            self.assertTrue(c["train_on_last_assistant_only"] and c["train_on_completions_only"])
            self.assertFalse(c["push_to_hub"])
            (folder / "train-sft.jsonl").write_bytes(data + b" ")
            with self.assertRaisesRegex(ValueError, "differs"):
                launcher.checked_inputs(folder)
            (folder / "train-sft.jsonl").write_bytes(data)
            r["config_max_length"] = 24
            (folder / "token-audit.json").write_text(json.dumps(r))
            with self.assertRaisesRegex(ValueError, "does not fit"):
                launcher.checked_inputs(folder)

    def test_mismatched_client_is_rejected_before_contacting_modal(self):
        with patch.object(launcher.sys, "version_info", (3, 11)), self.assertRaisesRegex(ValueError, "Python 3.12"):
            launcher.launch(Path("/unused"))

    def test_upload_scope_excludes_evaluation(self):
        self.assertNotIn("competition/raidbench", launcher.SOURCE)
        self.assertFalse(any("draft-v1" in p or "manifest" in p or "experiments/" in p for p in launcher.SOURCE))

    def test_dry_run_does_not_import_modal_or_contact_worker(self):

        with tempfile.TemporaryDirectory() as tmp:
            self.pack(Path(tmp))
            output = io.StringIO()
            with (
                contextlib.redirect_stdout(output),
                patch.object(launcher, "launch", side_effect=AssertionError),
            ):
                launcher.main(["--data-dir", tmp, "--dry-run"])
            p = json.loads(output.getvalue())
            self.assertEqual((p["gpus"], p["gpu"], p["rows"]), (1, "H200", 1))
