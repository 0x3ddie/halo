"""The public scout, final JSON dictionary, and correction policy shared by draft SFT and evaluation."""

import json

from .model import InvalidReply, _unique
from .strategy_policy import inspect_card, messages
from .strategy_rules import ARMY_FIELDS, validate_loadout

VERSION = "raidbench-draft-dict-v1"
MAX_INSPECTIONS = 6
MAX_CORRECTIONS = 2


def _compact(value):
    return json.dumps(value, separators=(",", ":"), sort_keys=True, allow_nan=False)


def draft_messages(obs):
    """These exact two messages form both the SFT prefix and the initial inference request."""
    return messages(obs, draft=True)


def assistant_message(loadout):
    return {"role": "assistant", "content": _compact(validate_loadout(loadout))}


def _object(content):
    if isinstance(content, str):
        try:
            content = json.loads(content, object_pairs_hook=_unique, parse_constant=_reject_constant)
        except (ValueError, RecursionError) as e:
            raise InvalidReply("Return one JSON object without duplicate keys or non-finite numbers.") from e
    if not isinstance(content, dict):
        raise InvalidReply("Return one JSON dictionary.")
    return content


def _reject_constant(value):
    raise ValueError(f"invalid JSON constant {value}")


def parse_draft(content):
    raw = _object(content)
    if set(raw) != ARMY_FIELDS:
        raise InvalidReply("Use exactly these final draft fields: " + ", ".join(sorted(ARMY_FIELDS)) + ".")
    try:
        return validate_loadout(raw)
    except (ValueError, TypeError, KeyError) as e:
        raise InvalidReply(str(e)) from e


def run_draft(
    obs,
    send,
    *,
    max_inspections=MAX_INSPECTIONS,
    max_corrections=MAX_CORRECTIONS,
    trace=None,
):
    """send(messages) returns assistant JSON text or a parsed object; transport failures propagate."""
    if min(max_corrections, max_inspections) < 0:
        raise ValueError("draft response limits must be nonnegative")
    chat = draft_messages(obs)
    corrections = inspections = 0
    while True:
        content = None
        try:
            content = send(chat)
            raw = _object(content)
            if raw.get("type") == "inspect":
                if set(raw) != {"type", "group", "id"} or inspections >= max_inspections:
                    raise InvalidReply("Invalid stat inspection or inspection limit reached. Return your final draft.")
                card = inspect_card(raw["group"], raw["id"])
                inspections += 1
                if trace is not None:
                    trace.append({"event": "inspect", "group": raw["group"], "id": raw["id"]})
                chat += [
                    {"role": "assistant", "content": _compact(raw)},
                    {"role": "user", "content": _compact(card)},
                ]
                continue
            value = parse_draft(raw)
            if trace is not None:
                trace.append({"event": "accepted"})
            return value
        except InvalidReply as e:
            if trace is not None:
                trace.append({"event": "invalid", "error": str(e)})
            if corrections >= max_corrections:
                raise
            corrections += 1
            # Do not invent model text when the transport failed to parse a completion.
            if isinstance(content, str):
                chat.append({"role": "assistant", "content": content})
            elif isinstance(content, dict):
                chat.append({"role": "assistant", "content": _compact(content)})
            feedback = "Draft rejected. " + str(e)
            if chat[-1]["role"] == "user":
                chat[-1] = {"role": "user", "content": chat[-1]["content"] + "\n" + feedback}
            else:
                chat.append({"role": "user", "content": feedback})
