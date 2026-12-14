"""Stateless JSON policy for the offline raid simulator.

Call with a user-supplied OpenAI-compatible server, e.g. http://127.0.0.1:8000/v1.
The only credential consulted is RAIDBENCH_API_KEY, and only for explicit remote
HTTPS endpoints. No server is contacted at import or during prompt construction.
"""

import ipaddress
import json
import math
import os
from collections import defaultdict
from http.client import HTTPException
from urllib.error import URLError
from urllib.parse import urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from .strategy_rules import RULESET as STRATEGY_RULESET
from .roster import ARMY_CAPACITY, ROSTER, SUPER_TROOPS, SUPER_TYPE_LIMIT, validate_army


class InvalidReply(ValueError):
    """The model responded, but did not choose a legal action or army."""


class ModelUnavailable(RuntimeError):
    """The server or its chat-completions transport did not work."""


MAX_PROMPT_CHARS = 20000  # character guard, not a model-specific token estimate
_MAX_REPLY_BYTES = 128 * 1024
_SIDES = ("N", "E", "S", "W")


def _json(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def _rounded(value):
    f = round(value, 2)
    return int(f) if f == int(f) else f


def _wall_runs(walls):
    """Lossless inclusive horizontal intervals, [y,x0,x1] (x0=x1 for one tile)."""
    by_y = defaultdict(set)
    for x, y in walls:
        by_y[y].add(x)
    out = []
    for y in sorted(by_y):
        for x in sorted(by_y[y]):
            if out and out[-1][0] == y and out[-1][2] == x - 1:
                out[-1][2] = x
            else:
                out.append([y, x, x])
    return out


def _field_units(obs):
    """Summarize same-type units in each of nine map sectors, retaining centroid."""
    groups = defaultdict(lambda: [0, 0, 0, 0])
    for u in obs.get("units", []):
        x, y, name = u["x"], u["y"], u["unit"]
        if name not in ROSTER:
            raise ValueError("unrecognized troop in observation")
        sector = (3 * y // obs["height"], 3 * x // obs["width"])
        g = groups[(name, sector)]
        for i, val in enumerate((1, x, y, u["hp"])):
            g[i] += val
    return [
        [name, n, _rounded(x / n), _rounded(y / n), _rounded(h / n)]
        for (name, _), (n, x, y, h) in sorted(groups.items())
    ]


_GOAL = (
    "You control only a fictional offline grid game. Earn one star each for destroying the town hall, "
    "at least half of the buildings, and all buildings. Maximize stars then destruction. "
    "Coordinates are [x,y] from the upper left. Ground troops detour around or breach walls; air troops, "
    "hogs and miners can cross. Troops act automatically after deployment. Defenses target nearby troops "
    "according to their ground/air coverage. Firecracker towers also damage nearby troops at impact. Emit one JSON object only."
)
_DRAFT = (
    ' Scout the map and choose camp troops. Reply exactly {"army":{"troop_slug":positive_integer,...}}. '
    "Use 1 to "
    + str(ARMY_CAPACITY)
    + " housing total and at most "
    + str(SUPER_TYPE_LIMIT)
    + " distinct super types. Catalog columns are slug,housing,hp,damage_or_heal_per_tick,range,"
    "cells_per_tick,domain,role,super(0/1)."
)
_PLAY = (
    " Each decision advances one tick, including waiting. Select exactly one form: "
    '{"type":"deploy","unit":"troop_slug","count":1,"side":"N","slot":0} or {"type":"wait"}. '
    "For deploy, choose a troop in remaining, 1 through its remaining count, side N/E/S/W, "
    "and slot 0 through 4. zones lists coordinates for each side in slot order. "
    "field_groups columns are slug,count,mean_x,mean_y,mean_hp. "
    "Catalog columns are slug,housing,hp,damage_or_heal_per_tick,range,cells_per_tick,domain,role,super(0/1)."
)
_MAP = " Living buildings list kind,x,y,current_hp,damage_per_tick,range,targets. Wall runs are [y,x_first,x_last], inclusive."


def build_messages(observation: dict, *, draft=False) -> list:
    """Prepare a bounded public snapshot. Layout ID, split, seed and labels never enter the projection."""
    if observation.get("ruleset") == STRATEGY_RULESET:
        from .strategy_policy import messages  # noqa: PLC0415 - isolate versioned contracts
        return messages(observation, draft)
    obs = observation
    state = {
        "size": [obs["width"], obs["height"]],
        "buildings": sorted(
            (
                [
                    b["kind"],
                    b["x"],
                    b["y"],
                    _rounded(b["hp"]),
                    _rounded(b["dps"]),
                    b["range"],
                    b["targets"],
                    *([b["footprint"]] if "footprint" in b else []),
                ]
                for b in obs["buildings"]
                if b["hp"] > 0
            ),
            key=lambda b: (b[2], b[1]),
        ),
        "wall_runs": _wall_runs(obs.get("walls", [])),
        "zones": {s: [[x, y] for x, y in obs["zones"][s]] for s in _SIDES}
        if "zones" in obs
        else {},
    }
    if draft:
        available = sorted(ROSTER)
    else:
        left = {k: n for k, n in sorted(obs["remaining"].items()) if n > 0}
        if not set(left) <= ROSTER.keys():
            raise ValueError("unrecognized remaining troop in observation")
        field = _field_units(obs)
        state.update(
            remaining=left,
            field_groups=field,
            tick=obs["ticks"],
            max_ticks=obs["max_ticks"],
            stars=obs["stars"],
            destroyed=obs["destroyed"],
            total=obs["total_buildings"],
        )
        available = sorted(set(left) | {g[0] for g in field})
    state["catalog"] = [
        [
            name,
            *(
                ROSTER[name][k]
                for k in ("housing", "hp", "dps", "range", "speed", "domain", "role")
            ),
            int(name in SUPER_TROOPS),
        ]
        for name in available
    ]
    system = _GOAL + (_DRAFT if draft else _PLAY) + _MAP
    if any("footprint" in b for b in obs["buildings"]):
        system += " A final building field [left,top,width,height] gives the original occupied tile rectangle."
    content = _json(state)
    if len(system) + len(content) > MAX_PROMPT_CHARS:
        raise ValueError("visible state exceeds prompt character budget")
    return [{"role": "system", "content": system}, {"role": "user", "content": content}]


def _endpoint(address):
    try:
        parts = urlsplit(address)
        host = (parts.hostname or "").lower()
        port = parts.port
    except (TypeError, AttributeError, ValueError):
        raise ValueError("invalid model endpoint") from None
    if (
        parts.scheme not in {"http", "https"}
        or not host
        or parts.username is not None
        or parts.password is not None
        or parts.query
        or parts.fragment
        or port == 0
    ):
        raise ValueError(
            "provide a model server HTTP(S) URL without userinfo, query or fragment"
        )
    try:
        loopback = ipaddress.ip_address(host).is_loopback
    except ValueError:
        loopback = host.rstrip(".") == "localhost"
    if not loopback and parts.scheme != "https":
        raise ValueError("remote model endpoints require HTTPS")
    path = parts.path.rstrip("/")
    if not path.endswith("/chat/completions"):
        path += "/chat/completions" if path.endswith("/v1") else "/v1/chat/completions"
    return urlunsplit((parts.scheme, parts.netloc, path, "", "")), loopback


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


# Bypass ambient proxies and redirects. A loopback evaluation sends data to the supplied host only.
_HTTP = build_opener(ProxyHandler({}), _NoRedirect())


def _unique(pairs):
    value = {}
    for k, v in pairs:
        if k in value:
            raise ValueError("duplicate JSON key")
        value[k] = v
    return value


class ModelPolicy:
    """Call a supplied model once per action. No silent substitutions or retries."""

    def __init__(self, endpoint, model, temperature=0.0, seed=0, timeout=60.0):
        self.endpoint, self._local = _endpoint(endpoint)
        if not isinstance(model, str) or not model.strip():
            raise ValueError("model must be a nonempty server model ID")
        if type(seed) is not int:
            raise ValueError("seed must be an integer")
        if (
            type(temperature) not in (int, float)
            or not math.isfinite(temperature)
            or not 0 <= temperature <= 2
        ):
            raise ValueError("temperature must be between 0 and 2")
        if (
            type(timeout) not in (int, float)
            or not math.isfinite(timeout)
            or timeout <= 0
        ):
            raise ValueError("timeout must be positive")
        self.model, self.temperature, self.seed, self.timeout = (
            model,
            temperature,
            seed,
            timeout,
        )

    def _reply(self, observation, draft, *, messages=None):
        payload = {
            "model": self.model,
            "messages": messages if messages is not None else build_messages(observation, draft=draft),
            "temperature": self.temperature,
            "seed": self.seed,
            "stream": False,
            "max_tokens": 1024 if draft else 512,
        }
        if draft and observation.get("ruleset") == STRATEGY_RULESET:
            payload.update(max_tokens=4096, top_p=1.0, response_format={"type": "json_object"})
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if not self._local:
            key = os.environ.get("RAIDBENCH_API_KEY")
            if key:
                headers["Authorization"] = "Bearer " + key
        request = Request(
            self.endpoint,
            data=_json(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with _HTTP.open(request, timeout=self.timeout) as r:
                raw = r.read(_MAX_REPLY_BYTES + 1)
        except (URLError, OSError, HTTPException, ValueError) as exc:
            code = getattr(exc, "code", None)
            detail = f" (HTTP {code})" if type(code) is int else ""
            raise ModelUnavailable("model server request failed" + detail) from None
        if len(raw) > _MAX_REPLY_BYTES:
            raise ModelUnavailable("chat-completions response exceeds size limit")
        try:
            msg = json.loads(raw)["choices"][0]["message"]
            if not isinstance(msg, dict):
                raise TypeError
        except (IndexError, KeyError, TypeError, ValueError, RecursionError):
            raise ModelUnavailable(
                "invalid chat-completions response envelope"
            ) from None
        content = msg.get("content")
        if draft and observation.get("ruleset") == STRATEGY_RULESET:
            # The shared draft parser validates raw text and may return validator feedback.
            return content
        if not isinstance(content, str):
            raise InvalidReply("response missing JSON text")
        try:
            out = json.loads(content, object_pairs_hook=_unique)
        except (ValueError, RecursionError):
            raise InvalidReply(
                "expected one JSON object without duplicate keys or commentary"
            ) from None
        if not isinstance(out, dict):
            raise InvalidReply("reply must be a JSON object")
        return out

    def __call__(self, observation):
        if observation.get("ruleset") == STRATEGY_RULESET:
            from .strategy_policy import model_decision  # noqa: PLC0415
            return model_decision(self, observation)
        action = self._reply(observation, False)
        if action == {"type": "wait"}:
            return action
        if (
            set(action) != {"type", "unit", "count", "side", "slot"}
            or action["type"] != "deploy"
        ):
            raise InvalidReply(
                "expected a wait or deploy action with exactly its specified keys"
            )
        u, n, side, slot = (action[k] for k in ("unit", "count", "side", "slot"))
        if (
            not isinstance(u, str)
            or type(n) is not int
            or not 1 <= n <= observation["remaining"].get(u, 0)
            or side not in _SIDES
            or type(slot) is not int
            or not 0 <= slot < 5
        ):
            raise InvalidReply("illegal unit, count, side or slot")
        return action

    def draft(self, observation):
        if observation.get("ruleset") == STRATEGY_RULESET:
            from .strategy_policy import model_decision  # noqa: PLC0415
            return model_decision(self, observation, draft=True)
        wrapped = self._reply(observation, True)
        if set(wrapped) != {"army"}:
            raise InvalidReply('expected a single "army" field')
        try:
            validate_army(wrapped["army"])
        except ValueError:
            raise InvalidReply(
                "invalid camp roster, counts, housing total or super troop limit"
            ) from None
        return wrapped["army"]
