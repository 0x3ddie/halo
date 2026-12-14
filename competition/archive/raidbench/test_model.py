"""Model policy tests. The transport is mocked; these tests never open a socket."""

import json
import os
import unittest
from copy import deepcopy
from io import BytesIO
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from .engine import RaidEnv
from .layouts import get_layout
from .model import (
    _HTTP,
    MAX_PROMPT_CHARS,
    InvalidReply,
    ModelPolicy,
    ModelUnavailable,
    build_messages,
)
from .roster import DEFAULT_ARMY, ROSTER


def reply(content):
    return BytesIO(
        json.dumps(
            {"choices": [{"message": {"role": "assistant", "content": content}}]}
        ).encode()
    )


class ModelTests(unittest.TestCase):
    def setUp(self):
        self.env = RaidEnv(get_layout(), ROSTER, DEFAULT_ARMY)
        self.obs = self.env.observe()
        self.local = ModelPolicy("http://127.0.0.1:8123/v1/", "test-model", seed=7)

    def test_allowlist_and_determinism(self):
        changed = deepcopy(self.obs)
        changed.update(
            id="SECRET_FIXTURE",
            family="SECRET_FAMILY",
            seed="SECRET_SEED",
            labels="SECRET_ACTION",
            hint="SECRET_HINT",
            split="SECRET_SPLIT",
        )
        for b in changed["buildings"]:
            b.update(id="SECRET_ID", target_hint="SECRET_TARGET")
        for draft in (True, False):
            expected = build_messages(self.obs, draft=draft)
            self.assertEqual(build_messages(changed, draft=draft), expected)
            self.assertNotIn("SECRET", json.dumps(expected))
            self.assertLessEqual(
                sum(len(m["content"]) for m in expected), MAX_PROMPT_CHARS
            )
            state = json.loads(expected[1]["content"])
            self.assertEqual(state["size"], [25, 25])
            walls = {
                (x, y) for y, x0, x1 in state["wall_runs"] for x in range(x0, x1 + 1)
            }
            self.assertEqual(walls, set(map(tuple, self.obs["walls"])))
            self.assertEqual(state["zones"], self.obs["zones"])

    def test_draft_scout_and_combat_summaries(self):
        draft = json.loads(build_messages(self.obs, draft=True)[1]["content"])
        self.assertEqual({r[0] for r in draft["catalog"]}, set(ROSTER))
        self.assertNotIn("remaining", draft)
        after = self.env.step(
            {"type": "deploy", "unit": "archer", "count": 2, "side": "W", "slot": 2}
        )
        combat = json.loads(build_messages(after)[1]["content"])
        self.assertEqual(combat["remaining"]["archer"], DEFAULT_ARMY["archer"] - 2)
        self.assertEqual(
            sum(group[1] for group in combat["field_groups"]), len(after["units"])
        )
        self.assertEqual(
            len(combat["buildings"]), sum(b["hp"] > 0 for b in after["buildings"])
        )
        self.assertEqual(combat["tick"], 1)

    def test_openai_request_local_no_credentials(self):
        expected = {
            "type": "deploy",
            "unit": "archer",
            "count": 2,
            "side": "N",
            "slot": 3,
        }
        with (
            patch.dict(
                os.environ, {"RAIDBENCH_API_KEY": "SECRET", "OPENAI_API_KEY": "SECRET"}
            ),
            patch.object(
                _HTTP, "open", return_value=reply(json.dumps(expected))
            ) as mocked,
        ):
            self.assertEqual(self.local(self.obs), expected)
        req = mocked.call_args.args[0]
        self.assertEqual(req.full_url, "http://127.0.0.1:8123/v1/chat/completions")
        self.assertEqual(req.method, "POST")
        self.assertEqual(mocked.call_args.kwargs["timeout"], 60.0)
        self.assertIsNone(req.get_header("Authorization"))
        data = json.loads(req.data)
        self.assertEqual(
            (data["model"], data["seed"], data["temperature"], data["stream"]),
            ("test-model", 7, 0, False),
        )
        self.assertEqual(data["messages"], build_messages(self.obs))

    def test_explicit_remote_auth_only(self):
        remote = ModelPolicy(
            "https://user-provided.invalid/api/v1/chat/completions", "m"
        )
        for env, expected in (
            ({"OPENAI_API_KEY": "IGNORED"}, None),
            ({"RAIDBENCH_API_KEY": "LOCAL_TEST_ONLY"}, "Bearer LOCAL_TEST_ONLY"),
        ):
            with (
                patch.dict(os.environ, env, clear=True),
                patch.object(
                    _HTTP, "open", return_value=reply('{"type":"wait"}')
                ) as mocked,
            ):
                self.assertEqual(remote(self.obs), {"type": "wait"})
                self.assertEqual(
                    mocked.call_args.args[0].get_header("Authorization"), expected
                )
        for url in (
            "http://remote.invalid",
            "https://name:pass@remote.invalid",
            "https://remote.invalid?key=secret",
            "ftp://host",
            "/relative/path",
        ):
            with self.subTest(url=url), self.assertRaises(ValueError):
                ModelPolicy(url, "m")

    def test_invalid_action_is_not_service_failure(self):
        messages = [
            "not JSON",
            '{"type":"wait","type":"wait"}',
            '["wait"]',
            '{"type":"wait","hint":true}',
            '{"type":"bad"}',
            None,
        ]
        base = {"type": "deploy", "unit": "archer", "count": 1, "side": "N", "slot": 0}
        for field, value in (
            ("unit", "nonexistent"),
            ("unit", []),
            ("count", 1000),
            ("count", 0),
            ("count", True),
            ("slot", False),
            ("slot", 5),
            ("side", "north"),
        ):
            messages.append(json.dumps({**base, field: value}))
        for content in messages:
            with (
                self.subTest(content=content),
                patch.object(_HTTP, "open", return_value=reply(content)),
            ):
                with self.assertRaises(InvalidReply):
                    self.local(self.obs)

    def test_draft_validation(self):
        with patch.object(_HTTP, "open", return_value=reply('{"army":{"pekka":3}}')):
            self.assertEqual(self.local.draft(self.obs), {"pekka": 3})
        for bad in (
            {"army": {}},
            {"army": {"barbarian": 353}},
            {"army": {"wizard": False}},
            {"army": {"wizard": 1}, "plan": []},
            {"army": ["wizard"]},
            {"not_army": {"wizard": 1}},
        ):
            with (
                self.subTest(bad=bad),
                patch.object(_HTTP, "open", return_value=reply(json.dumps(bad))),
            ):
                with self.assertRaises(InvalidReply):
                    self.local.draft(self.obs)

    def test_transport_errors_are_sanitized(self):
        failures = (
            HTTPError("sensitive-host", 401, "sensitive-data", {}, None),
            URLError("sensitive-endpoint"),
            TimeoutError("sensitive message"),
        )
        for error in failures:
            with (
                self.subTest(error=type(error)),
                patch.object(_HTTP, "open", side_effect=error),
            ):
                with self.assertRaises(ModelUnavailable) as caught:
                    self.local(self.obs)
                self.assertNotIn("sensitive", str(caught.exception))
        for bad in (
            b"invalid",
            b'{"choices":[]}',
            b'{"choices":[{"message":null}]}',
            b"x" * 131073,
        ):
            with (
                patch.object(_HTTP, "open", return_value=BytesIO(bad)),
                self.assertRaises(ModelUnavailable),
            ):
                self.local(self.obs)


if __name__ == "__main__":
    unittest.main()
