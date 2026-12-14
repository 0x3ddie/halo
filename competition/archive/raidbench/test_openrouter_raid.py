import gzip
import hashlib
import io
import json
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from . import openrouter_raid
from .runner import verify_replay
from .viewer import render_html


class RecordedInklingTests(unittest.TestCase):
    def test_recorded_model_decisions_reproduce_every_frame(self):
        root = Path(__file__).parent / "measurements" / "inkling-central-cc"
        raw = gzip.decompress((root / "replay.json.gz").read_bytes())
        episode = json.loads(raw)
        expected = json.loads((root / "diagnostic.json").read_text())
        self.assertEqual(hashlib.sha256(raw).hexdigest(), expected["episode_sha256"])
        self.assertEqual(verify_replay(episode)["destroyed"], 8)
        answers = [
            {"picks": [{"unit": u, "count": n} for u, n in episode["army"].items()]}
        ]
        answers += [
            f["action"]
            for f in episode["frames"]
            if (f["action"] or {}).get("type") == "deploy"
        ]

        def mock_reply(req, timeout):
            payload = json.loads(req.data)
            self.assertEqual(payload["model"], "thinkingmachines/inkling-2-mini")
            self.assertEqual(payload["response_format"]["type"], "json_schema")
            self.assertEqual(payload["reasoning"]["effort"], "minimal")
            final = json.dumps(answers.pop(0))
            return io.BytesIO(
                json.dumps(
                    {
                        "model": payload["model"],
                        "choices": [
                            {"finish_reason": "stop", "message": {"content": final}}
                        ],
                    }
                ).encode()
            )

        with (
            TemporaryDirectory() as d,
            patch.object(openrouter_raid._HTTP, "open", side_effect=mock_reply) as http,
        ):
            target = Path(d) / "run"
            with redirect_stdout(io.StringIO()):
                openrouter_raid.go(target, "test-credential")
            self.assertEqual(http.call_count, 3)
            replay = json.loads((target / "replay.json").read_text())
            self.assertEqual(replay["frames"], episode["frames"])
            self.assertEqual((target / "replay.html").read_text(), render_html(replay))
            self.assertNotIn(
                "test-credential", (target / "responses.jsonl").read_text()
            )
            with self.assertRaises(FileExistsError):
                openrouter_raid.go(target, "test-credential")
            self.assertEqual(http.call_count, 3)
