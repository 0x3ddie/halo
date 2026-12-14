"""Shared episode protocol, replay validation, and per-map scoring."""

import json
from collections import Counter
from statistics import mean

from .strategy_rules import RULESET as STRATEGY_RULESET
from . import VERSION
from .engine import RaidEnv
from .layouts import get_layout
from .model import InvalidReply, build_messages
from .policies import deployment, search_entry
from .roster import DEFAULT_ARMY, ROSTER, validate_army


def play(
    family,
    seed,
    policy="west",
    *,
    army=None,
    model=None,
    draft=False,
    frames=False,
    examples=None,
):
    if policy not in ("west", "search", "model") or (
        policy == "model" and model is None
    ):
        raise ValueError("select a built-in policy or supply a model client")
    if draft and (policy != "model" or army is not None):
        raise ValueError("draft requires a model and no predetermined army")
    layout = get_layout(family, seed)
    army = dict(DEFAULT_ARMY if army is None else army)
    validate_army(army)
    draft_error = None
    if draft:
        # Nothing has been deployed. Remove the dummy reserve before asking the model to draft.
        scout = RaidEnv(layout, ROSTER, {}, seed=seed).observe()
        try:
            army = model.draft(scout)
            try:
                validate_army(army)
            except ValueError as exc:
                raise InvalidReply(str(exc)) from exc
        except InvalidReply as exc:
            draft_error = str(exc)
            army = {}
    env = RaidEnv(layout, ROSTER, army, seed=seed)
    obs = env.observe()
    entry = search_entry(layout, army) if policy == "search" else ("W", 2)
    trace = [{"observation": obs, "action": None}] if frames else []
    decisions, invalids, automatic = 0, int(draft_error is not None), 0
    while not obs["done"]:
        error = None
        if not any(obs["remaining"].values()):
            action = {"type": "wait"}
            after = env.step(action)
            automatic += 1
        else:
            decisions += 1
            try:
                action = model(obs) if policy == "model" else deployment(obs, *entry)
                try:
                    after = env.step(action)
                except ValueError as exc:
                    raise InvalidReply(str(exc)) from exc
            except InvalidReply as exc:
                if policy != "model":
                    raise
                # Invalid model actions spend one simulated second. Service errors propagate.
                error = str(exc)
                invalids += 1
                action = {"type": "wait"}
                after = env.step(action)
            if examples is not None and error is None:
                examples.append(
                    {
                        "messages": [
                            *build_messages(obs),
                            {
                                "role": "assistant",
                                "content": json.dumps(action, separators=(",", ":")),
                            },
                        ]
                    }
                )
        obs = after
        if frames:
            frame = {"observation": obs, "action": action}
            if error is not None:
                frame["invalid_response"] = error
            trace.append(frame)
    return {
        "version": VERSION,
        "family": family,
        "seed": seed,
        "policy": policy,
        "army": army,
        "draft": draft,
        "draft_error": draft_error,
        "planning_rollouts": 20 if policy == "search" else 0,
        "decisions": decisions,
        "invalid_responses": invalids,
        "automatic_waits": automatic,
        "result": env.result(),
        "frames": trace,
    }


def verify_replay(replay):
    """Re-simulate every recorded action and check the complete public state and score."""
    if replay.get("version") == STRATEGY_RULESET:
        from .strategy_runner import verify_strategy  # noqa: PLC0415
        return verify_strategy(replay)
    if replay["version"] != VERSION or not replay["frames"]:
        raise ValueError("unsupported replay version or missing frames")
    env = RaidEnv(
        get_layout(replay["family"], replay["seed"]),
        ROSTER,
        replay["army"],
        replay["seed"],
    )
    for index, frame in enumerate(replay["frames"]):
        if index == 0 and frame["action"] is not None:
            raise ValueError("initial frame must have no action")
        obs = env.observe() if index == 0 else env.step(frame["action"])
        if frame["observation"] != obs:
            raise ValueError(f"replay diverges at frame {index}")
    if not env.done or replay["result"] != env.result():
        raise ValueError("replay ends early or has an incorrect score")
    return env.result()


def aggregate(episodes):
    if not episodes:
        raise ValueError("select at least one map")

    def summarize(rows):
        return {
            "episodes": len(rows),
            "mean_stars": round(mean(e["result"]["stars"] for e in rows), 4),
            "mean_destruction_pct": round(
                mean(e["result"]["destruction_pct"] for e in rows), 3
            ),
            "star_histogram": dict(
                sorted(Counter(e["result"]["stars"] for e in rows).items())
            ),
            "invalid_responses": sum(e["invalid_responses"] for e in rows),
        }

    return {
        **summarize(episodes),
        "by_family": {
            f: summarize([e for e in episodes if e["family"] == f])
            for f in dict.fromkeys(e["family"] for e in episodes)
        },
    }
