"""ClashBench development environment. Agents see only detached public observations."""

import json
import math
import sys
from copy import deepcopy

from .draft_contract import _object, parse_draft
from .spell_combat import validate_spell_stock
from .squad_combat import validate_mixed_camp
from .strategy_curriculum import CurriculumController
from .strategy_engine import StrategicRaid
from .strategy_maps import strategy_map
from .strategy_policy import ACTION, DRAFT, GOAL, inspect_card, rulebook
from .strategy_rules import CC_CAPACITY, RULESET, stock, troops
from .strategy_runner import scouting

TASKS = ("army", "scout", "plan", "adapt", "full")
SIDES = "NESW"
FIXED = {
    "army": {"dragon": 17, "minion": 6},
    "cc_spells": {"rage": 2},
    "cc_troops": {"dragon": 3},
    "heroes": {
        "archer_queen": "electro_owl",
        "barbarian_king": "lassi",
        "dragon_duke": "phoenix",
        "royal_champion": "mighty_yak",
    },
    "siege": "stone_slammer",
    "spells": {"freeze": 3, "rage": 4},
    "squads": {},
}
POINTS = {"N": [22, 8], "E": [35, 22], "S": [22, 35], "W": [8, 22]}
INSTRUCTIONS = {
    "army": DRAFT,
    "scout": "Return hall [x,y] using its observed center, coverage {N:int,E:int,S:int,W:int} and side N/E/S/W. At each probe count live buildings with positive DPS targeting air or both whose center is within their listed range of the probe, inclusive. Pick a center entry to maximize raid score.",
    "plan": 'Submit {"actions":[...]} once. Array index is the second, starting at zero. Include waits for gaps. Remaining seconds are waits. '
    + ACTION,
    "adapt": "At second 7 choose the next home Freeze tile with x and y only. The original controller resumes after this spell.",
    "act": 'Return a replacement action for this second, {"type":"follow","seconds":1} for 1 to 180 scheduled seconds, or {"type":"finish"} to execute the rest of your schedule. '
    + ACTION,
}


def analysis(obs):
    hall = next(b for b in obs["buildings"] if b["kind"] == "town_hall")
    counts = {
        side: sum(
            b["hp"] > 0
            and b["dps"] > 0
            and b["targets"] in ("air", "both")
            and math.dist((b["x"], b["y"]), point) <= b["range"]
            for b in obs["buildings"]
        )
        for side, point in POINTS.items()
    }
    return [hall["x"], hall["y"]], counts


def require(ok, message):
    if not ok:
        raise ValueError(message)


class Episode:
    def __init__(self, task, board):
        require(
            task in TASKS and type(board) is int and 1 <= board <= 12, "expected a task and development board 1..12"
        )
        self._initialize(task, strategy_map("split_keep", 899999 + board), 899999 + board)

    @classmethod
    def raid(cls, layout, seed):
        episode = cls.__new__(cls)
        episode._initialize("full", deepcopy(layout), seed)
        return episode

    def _initialize(self, task, layout, seed):
        self.task = task
        self.seed = seed
        self.layout = layout
        self.phase = "army" if task == "full" else task
        self.controller = CurriculumController()
        self.actions = []
        self.inputs = []
        self.plan = []
        self.stats = {}
        self.result = None
        self.lookups = 0
        self.env = None
        if self.phase == "army":
            self.obs = scouting(self.layout, self.seed)
            for key in ("loadout", "remaining", "strategic_reserves", "siege_remaining"):
                self.obs.pop(key, None)
        else:
            self.start(FIXED)
        if task == "adapt":
            self.controller.entry = {"side": "E", "slot": 2}
            for _ in range(7):
                self.tick(self.controller(self.obs))

    def start(self, army):
        self.env = StrategicRaid(self.layout, deepcopy(army), self.seed)
        self.obs = self.env.observe()

    def tick(self, action):
        self.obs = self.env.step(action)
        self.actions.append(deepcopy(action))

    def observe(self):
        if self.result is not None:
            return deepcopy(self.result)
        state = {k: v for k, v in self.obs.items() if k != "id"}
        view = dict(
            ruleset=RULESET,
            task=self.task,
            phase=self.phase,
            done=False,
            goal=GOAL,
            instructions=INSTRUCTIONS[self.phase],
            state=state,
            inspections_left=6 - self.lookups,
        )
        if self.phase == "army":
            view["rulebook"] = rulebook()
        if self.phase == "scout":
            view["probes"] = POINTS
        if self.phase == "act":
            view["scheduled"] = self.scheduled()
        return deepcopy(view)

    def scheduled(self):
        i = self.obs["ticks"]
        return self.plan[i] if i < len(self.plan) else {"type": "wait"}

    def step(self, answer):
        require(self.result is None, "episode finished")
        try:
            a = deepcopy(_object(answer))
            if a.get("type") == "inspect":
                require(set(a) == {"type", "group", "id"} and self.lookups < 6, "six stat inspections per episode")
                card = inspect_card(a["group"], a["id"])
                self.lookups += 1
                return dict(self.observe(), card=deepcopy(card))
            self.inputs.append(a)
            self.apply(a)
        except (ValueError, TypeError, KeyError, OverflowError) as e:
            self.result = dict(
                task=self.task,
                done=True,
                valid=False,
                error=str(e),
                phase=self.phase,
                stars=0,
                destruction_pct=0.0,
                ticks=len(self.actions),
            )
        if self.result is None and self.env and self.obs["done"]:
            self.result = dict(task=self.task, valid=True, **self.env.result(), **self.stats)
        return self.observe()

    def apply(self, a):
        if self.phase == "army":
            army = parse_draft(a)
            self.stats["camp_used"] = validate_mixed_camp(army["army"], army["squads"])
            self.stats.update(
                cc_used=stock(army["cc_troops"], troops(), CC_CAPACITY, "cc"),
                spell_used=validate_spell_stock(army["spells"], heroes_available=bool(army["heroes"])),
                cc_spell_used=validate_spell_stock(
                    army["cc_spells"], donated=True, heroes_available=bool(army["heroes"])
                ),
            )
            self.start(army)
            if self.task == "full":
                self.phase = "plan"
                return
        elif self.phase == "scout":
            require(
                set(a) == {"hall", "coverage", "side"} and a["side"] in tuple(SIDES),
                "expected hall, coverage and side",
            )
            require(
                isinstance(a["hall"], list) and len(a["hall"]) == 2 and all(type(v) is int for v in a["hall"]),
                "expected integer hall coordinates",
            )
            require(
                isinstance(a["coverage"], dict)
                and set(a["coverage"]) == set(SIDES)
                and all(type(v) is int and v >= 0 for v in a["coverage"].values()),
                "expected four counts",
            )
            hall, counts = analysis(self.obs)
            self.stats.update(
                hall_correct=hall == a["hall"],
                coverage_correct=sum(counts[k] == a["coverage"][k] for k in SIDES),
                answer=dict(hall=hall, coverage=counts),
            )
            self.controller.entry = {"side": a["side"], "slot": 2}
        elif self.phase == "plan":
            require(
                set(a) == {"actions"}
                and isinstance(a["actions"], list)
                and 1 <= len(a["actions"]) <= self.obs["max_ticks"],
                "expected 1 to 180 scheduled actions",
            )
            require(
                all(isinstance(x, dict) and isinstance(x.get("type"), str) for x in a["actions"]),
                "each scheduled action needs a type",
            )
            self.plan = a["actions"]
            self.stats["plan_length"] = len(self.plan)
            if self.task == "full":
                self.phase = "act"
                self.stats["overrides"] = 0
                return
            while not self.obs["done"]:
                self.tick(self.scheduled())
            return
        elif self.phase == "adapt":
            require(set(a) == {"x", "y"}, "submit x and y for Freeze")
            action = self.controller(self.obs)
            if (action.get("spell"), action.get("source")) != ("freeze", "spells"):
                raise RuntimeError("fixed opening diverged")
            self.tick(dict(action, **a))
        else:
            if a == {"type": "finish"}:
                n = self.obs["max_ticks"]
            elif a.get("type") == "follow":
                require(
                    set(a) == {"type", "seconds"} and type(a["seconds"]) is int and 1 <= a["seconds"] <= 180,
                    "expected 1..180 seconds",
                )
                n = a["seconds"]
            else:
                self.tick(a)
                self.stats["overrides"] += 1
                return
            for _ in range(n):
                if self.obs["done"]:
                    break
                self.tick(self.scheduled())
            return
        while not self.obs["done"]:
            self.tick(self.controller(self.obs))


def evaluate(agent, task, board):
    """Call a stateful Python agent with the same payload as the JSON Lines protocol."""
    episode = Episode(task, board)
    view = episode.observe()
    while not view["done"]:
        view = episode.step(agent(view))
    return view, episode.inputs, episode.actions


def serve():
    session = None
    for line in sys.stdin:
        try:
            msg = _object(line)
            if set(msg) == {"task", "board"}:
                session = Episode(msg["task"], msg["board"])
                output = session.observe()
            elif set(msg) == {"answer"} and session is not None:
                output = session.step(msg["answer"])
            else:
                raise ValueError("send task and board to start, then answer")
        except (ValueError, TypeError, KeyError) as e:
            output = {"protocol_error": str(e)}
        print(json.dumps(output, separators=(",", ":"), allow_nan=False), flush=True)


if __name__ == "__main__":
    serve()
