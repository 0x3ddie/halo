"""Run the base Inkling Central CC & Longshot diagnostic through OpenRouter.

The hosted model chooses its own roster and deployments. This uses the
structured draft and action interface from the recorded seed-zero experiment.
It does not guarantee identical model replies from a hosted provider.
"""

# Command-line progress and score output are intentional.
# ruff: noqa: T201
import argparse
import json
import os
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request

from .model import _HTTP, InvalidReply, ModelPolicy, _unique, build_messages
from .roster import ROSTER, validate_army
from .runner import play, verify_replay
from .viewer import render_html


def go(folder, key):
    model = "thinkingmachines/inkling-2-mini"
    api = "https://openrouter.ai/api/v1"
    folder = Path(folder)
    # Atomically reserve a new output directory before any paid request.
    folder.mkdir(parents=True, exist_ok=False)
    journal = folder / "responses.jsonl"

    def obj(props):
        return {
            "type": "object",
            "properties": props,
            "required": list(props),
            "additionalProperties": False,
        }

    def enum(items):
        return {"type": "string", "enum": list(items)}

    def integer(lo, hi):
        return {"type": "integer", "minimum": lo, "maximum": hi}

    def send(messages, schema, phase, tick, mode="minimal"):
        token_cap = 4096 if phase == "scout/draft" else 2048
        config = {
            "model": model,
            "messages": messages,
            "max_tokens": token_cap,
            "temperature": 0,
            "seed": 0,
            "reasoning": {"effort": mode, "exclude": True},
            "stream": False,
            "provider": {"require_parameters": True},
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": "raid_command",
                    "strict": True,
                    "schema": schema,
                },
            },
        }
        # At most one private raid, even if the model elects to wait at every turn.
        for n in range(4):
            req = Request(
                api + "/chat/completions",
                data=json.dumps(config).encode(),
                headers={
                    "Authorization": "Bearer " + key,
                    "Content-Type": "application/json",
                },
            )
            try:
                with _HTTP.open(req, timeout=175) as r:
                    body = json.load(r)
                if "error" in body:
                    raise RuntimeError("upstream error: " + str(body["error"])[:150])
                break
            except HTTPError as e:
                msg = e.read(2048).decode(errors="replace").replace(key, "[redacted]")
                print("service", e.code, msg[:280], flush=True)
                if n >= 3:
                    raise
                if (
                    e.code in (400, 404, 422)
                    and config["response_format"]["type"] == "json_schema"
                ):
                    config["response_format"] = {"type": "json_object"}
                    continue
                if e.code not in (429, 502, 503, 504):
                    raise
                time.sleep(1 + n * 2)
            except (TimeoutError, URLError):
                if n >= 3:
                    raise
        if "inkling-2-mini" not in body.get("model", "").lower().replace("_", "-"):
            raise RuntimeError("wrong base model")
        ch = body["choices"][0]
        raw = ch["message"].get("content")
        record = {
            "phase": phase,
            "tick": tick,
            "model": body["model"],
            "provider": body.get("provider"),
            "response_id": body.get("id"),
            "finish_reason": ch.get("finish_reason"),
            "usage": body.get("usage", {}),
            "response_format": config["response_format"]["type"],
            "reasoning_effort": mode,
            "time_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "content": None,
        }
        try:
            answer = json.loads(raw, object_pairs_hook=_unique)
            if not isinstance(answer, dict):
                raise ValueError()
            record["content"] = json.dumps(answer, separators=(",", ":"))
        except (ValueError, TypeError, RecursionError):
            answer = None
        with journal.open("a") as f:
            f.write(json.dumps(record, separators=(",", ":")) + "\n")
        print(phase, tick, ch.get("finish_reason"), answer, flush=True)
        if answer is None:
            raise InvalidReply("No valid final JSON was delivered.")
        return answer

    class Structured(ModelPolicy):
        def draft(self, obs):
            schema = obj(
                {
                    "picks": {
                        "type": "array",
                        "minItems": 1,
                        "maxItems": len(ROSTER),
                        "items": obj(
                            {"unit": enum(sorted(ROSTER)), "count": integer(1, 352)}
                        ),
                    }
                }
            )
            messages = build_messages(obs, draft=True)
            messages[0]["content"] = messages[0]["content"].replace(
                '{"army":{"troop_slug":positive_integer,...}}',
                '{"picks":[{"unit":"troop_slug","count":positive_integer},...]}',
            )
            messages[0]["content"] += (
                " Return one entry per distinct troop type. The draft may use fewer than 352 spaces. Give the final JSON immediately."
            )
            for i in range(4):
                x = None
                try:
                    x = send(messages, schema, "scout/draft", 0)
                    picks = x["picks"]
                    army = {p["unit"]: p["count"] for p in picks}
                    if len(army) != len(picks):
                        raise ValueError("Use one entry per distinct type.")
                    used = validate_army(army)
                    print("VALID ARMY", army, used, flush=True)
                    return army
                except (ValueError, KeyError, TypeError, InvalidReply) as e:
                    if i == 3:
                        raise InvalidReply(str(e)) from e
                    if x:
                        messages.append({"role": "assistant", "content": json.dumps(x)})
                    messages.append(
                        {
                            "role": "user",
                            "content": f"The environment rejected the draft: {e}. Return your corrected roster.",
                        }
                    )

        def __call__(self, obs):
            # All legal actions remain possible. No deployment recommendation, rollout, or model substitute.
            remaining = {u: n for u, n in obs["remaining"].items() if n > 0}
            sc = obj(
                {
                    "type": enum(["wait", "deploy"]),
                    "unit": enum(sorted(remaining)),
                    "count": integer(1, max(remaining.values())),
                    "side": enum("NESW"),
                    "slot": integer(0, 4),
                }
            )
            m = build_messages(obs)
            m[0]["content"] += (
                " The response form has type, unit, count, side, slot. For wait choose any permitted placeholder values in the last four fields; they are ignored. Return your final JSON immediately."
            )
            x = send(m, sc, "deployment", obs["ticks"])
            if x.get("type") == "wait":
                return {"type": "wait"}
            return x

    m = Structured(api, model, temperature=0, seed=0)
    replay = play(
        "central_cc_longshot", 0, policy="model", model=m, draft=True, frames=True
    )
    verify_replay(replay)
    rows = [json.loads(s) for s in journal.read_text().splitlines()]
    replay.update(
        model=model,
        service="openrouter",
        sampling={
            "temperature": 0,
            "seed": 0,
            "reasoning_effort": "minimal",
            "max_tokens_draft": 4096,
            "max_tokens_action": 2048,
        },
        draft_calls=sum(x["phase"] == "scout/draft" for x in rows),
        interface="structured draft and deployment, up to 3 validation corrections in draft",
        api_cost_usd=sum(r["usage"].get("cost", 0) or 0 for r in rows),
    )
    (folder / "replay.json").write_text(json.dumps(replay, separators=(",", ":")))
    (folder / "replay.html").write_text(render_html(replay))
    (folder / "metrics.json").write_text(
        json.dumps({k: v for k, v in replay.items() if k != "frames"}, indent=2) + "\n"
    )
    print("RESULT", replay["result"], flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out",
        required=True,
        type=Path,
        help="New directory for the replay, metrics, and response log.",
    )
    args = parser.parse_args()
    key = os.environ.get("OPENROUTER_API_KEY")
    if not key:
        parser.error("Set OPENROUTER_API_KEY in this process's environment.")
    try:
        go(args.out, key)
    except FileExistsError:
        parser.exit(2, f"Output already exists: {args.out}. Choose a new directory.\n")


if __name__ == "__main__":
    main()
