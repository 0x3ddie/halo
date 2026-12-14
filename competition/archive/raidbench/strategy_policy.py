"""Public rulebook, scouting and decisions for both the Inkling endpoint and training rows."""

import json
from collections import defaultdict

from . import combat_catalog as cat
from .model import InvalidReply
from .roster import SUPER_TROOPS
from .spell_combat import SPELL_SUMMONS, SPELLS
from .squad_combat import SQUAD_COMBAT
from .strategy_abilities import ABILITY_RULES
from .strategy_companions import CAPABILITIES
from .strategy_defenses import DEFENSE_CAPABILITIES
from .strategy_rules import BUILDINGS, RULESET, RUNTIME_TROOPS, visible_capacities
from .strategy_siege import SIEGE_CAPABILITIES
from .strategy_traps import TRAP_RULES, TRAP_SUMMONS

CATEGORIES = {
    "troops": RUNTIME_TROOPS,
    "siege": cat.SIEGE_COMBAT,
    "heroes": cat.HERO_COMBAT,
    "pets": cat.PET_COMBAT,
    "squads": SQUAD_COMBAT,
    "summons": cat.SUMMON_COMBAT | SPELL_SUMMONS | TRAP_SUMMONS,
    "traps": TRAP_RULES,
    "spells": SPELLS,
    "buildings": BUILDINGS,
}
LIMITS = (
    "Offline benchmark on a grid. Positions and decisions update in one-second intervals. Stats assume max TH19, "
    "Eternal Tome only, no seasonal troops or supercharges. Published banners activate defenders. Guardian behavior and spell timing are approximate. Teslas and hidden traps appear on trigger. Giga Bomb is visible. "
    "Base hero/pet attacks are available; see companion_rules for modeled pet following and abilities. Only Eternal Tome is equipped. "
    "A listed wiki ability is simulated only where the rulebook explicitly says so. Tower aiming, burst/projectile "
    "geometry, healing, pathing and targeting are approximations. Some defenders omit additional abilities."
)
DRAFT = (
    'Scout first, then return a JSON loadout: {"army":{"dragon":1},"squads":{},"cc_troops":{},"siege":null,'
    '"spells":{},"cc_spells":{},"heroes":{}}. Example only. Use positive whole counts. The heroes object maps '
    "up to four hero slugs to distinct pet slugs or null. One fieldable siege may carry all donated troops; "
    "deploy the CC directly instead to give up the siege. Squads share the camp cap at their listed discounted housing and deploy as one group; they cannot be donated. Camp Super Troop limit excludes donated troops. "
    "Use all seven keys in the final JSON dictionary. An unused reserve is an empty object, and an unused siege is null. Read the capacity and spell donation fields. Draft a composition suited to this base."
)
ACTION = (
    'Return exactly one JSON action. Options: {"type":"deploy","unit":"slug","count":1,"side":"W","slot":0}, '
    '{"type":"deploy_split","unit":"slug","groups":[{"side":"W","slot":0,"count":1},{"side":"S","slot":3,"count":2}]} for two or more simultaneous groups, '
    '{"type":"deploy_squad","squad":"slug","side":"W","slot":0}, {"type":"deploy_hero","hero":"slug","side":"W","slot":0}, {"type":"deploy_cc","side":"W","slot":0}, '
    '{"type":"deploy_siege","side":"W","slot":0}, {"type":"open_siege"}, '
    '{"type":"cast","spell":"slug","source":"spells","x":0,"y":0} (source spells or cc_spells), '
    '{"type":"eternal_tome"} when eternal_tome.available is true, '
    '{"type":"deploy_recalled","side":"W","slot":0}, {"type":"wait"}. Use only available reserves. Slots are 0..4.'
)
LOOKUP = (
    "You may inspect the complete source-linked stat card for any item before deciding. "
    'Return {"type":"inspect","group":"troops","id":"super_witch"} using a group and ID from the rulebook. '
    "Inspection consumes no game time. HP, damage per hit, attack interval in seconds, DPS and healing are distinct. "
    "Null means absent or not a simple scalar. Use effects and targets when choosing an army."
)
GOAL = (
    "You control an offline Clash of Clans raid. Score one star each for destroying the Town Hall, at least "
    "half the buildings and all buildings. Maximize stars, then destroyed percentage. x increases east, "
    "y increases south. Wall runs are [x,y,length], extending east for positive length and south for negative length, starting on the given tile. "
)


def summary_card(k, p):
    fields = [
        k,
        p["level"],
        p.get("housing"),
        p.get("hp"),
        p.get("damage_per_attack"),
        p.get("attack_interval_s"),
        p.get("dps"),
        p.get("heal_per_attack"),
        p.get("hps"),
        p.get("range_tiles"),
        p.get("movement_speed"),
        p.get("domain"),
        p.get("targets"),
        p.get("preferred_target"),
        p.get("damage_mode"),
    ]
    return " ".join("-" if v is None else str(v).replace(" ", "_") for v in fields)


def rulebook(filter_names=None):
    def f(name):
        return filter_names is None or name in filter_names

    summary = {
        g: [summary_card(k, p) for k, p in sorted(v.items()) if f(k)]
        for g, v in CATEGORIES.items()
        if g not in ("spells", "summons", "buildings", "squads", "traps")
    }
    return {
        "capacities": visible_capacities(),
        "unit_format": "One row per unit, whitespace separated in column order. Underscores join words. A dash means no scalar value.",
        "unit_columns": [
            "id",
            "level",
            "housing",
            "hp",
            "damage_per_hit",
            "attack_seconds",
            "dps",
            "heal_per_hit",
            "hps",
            "range_tiles",
            "move_units_8_per_tile_sec",
            "domain",
            "targets",
            "preferred_target",
            "damage_mode",
        ],
        **summary,
        "super_types": sorted(SUPER_TROOPS),
        "squad_columns": ["camp_space", "members", "ability", "value"],
        "squads": {k: [p["housing"], p["troops"], p["ability"], p["value"]] for k, p in SQUAD_COMBAT.items() if f(k)},
        "spell_columns": ["housing", "level", "donatable", "effects"],
        "spells": {
            k: [
                p["housing"],
                p["level"],
                p["cc_donation"] == "listed",
                {key: val for key, val in p["stats"].items() if key not in ("pulses", "pulse_interval_s", "linger_s")},
            ]
            for k, p in SPELLS.items()
            if f(k)
        },
        "special_rules": "Use inspect for secondary, passive and death effects, targeting, summon timing, immunity, and simulation limitations. Examples: witches summon; electro dragons chain; inferno dragons ramp; healers support ground; siege transports CC. Source card includes original components and revision.",
        "other_inspectable_ids": {"summons": sorted(CATEGORIES["summons"]), "traps": sorted(TRAP_RULES)},
        "limits": LIMITS,
    }


def inspect_card(group, k):
    if not isinstance(group, str) or not isinstance(k, str) or group not in CATEGORIES or k not in CATEGORIES[group]:
        raise InvalidReply("unknown rulebook card")
    p = CATEGORIES[group][k]
    return {
        "group": group,
        "id": k,
        "source_card": p,
        "implemented_special": (ABILITY_RULES | SIEGE_CAPABILITIES | CAPABILITIES | DEFENSE_CAPABILITIES).get(k),
        "simulator_limits": LIMITS,
    }


def wall_lines(walls):
    """Lossless horizontal/vertical runs. Do not send hundreds of duplicate wall tokens."""
    points = {tuple(pt) for pt in walls}
    lines = []
    while points:
        x, y = min(points, key=lambda p: (p[1], p[0]))
        h = v = 1
        while (x + h, y) in points:
            h += 1
        while (x, y + v) in points:
            v += 1
        vertical = v > h
        length = max(v, h)
        for i in range(length):
            points.remove((x if vertical else x + i, y + i if vertical else y))
        lines.append([x, y, -length if vertical else length])
    return lines


def scout_view(obs):
    # Group identical building profiles while retaining every footprint and damaged HP.
    groups = defaultdict(list)
    for b in obs["buildings"]:
        if b["hp"] <= 0:
            continue
        x, y, w, h = b.get("footprint", [b["x"], b["y"], 1, 1])
        key = (b["kind"], w, h, b["max_hp"], b["dps"], b["range"], b["targets"])
        groups[key].append([x, y] if b["hp"] == b["max_hp"] else [x, y, round(b["hp"], 2)])
    return {
        "size": [obs["width"], obs["height"]],
        "zones": obs["zones"],
        "wall_hp": obs["wall_max_hp"],
        "wall_hp_exceptions": [row for row in obs.get("wall_health", []) if row[2] != obs["wall_max_hp"]],
        "defending_heroes": obs.get("defending_heroes", []),
        "defense_modes": [[b["x"], b["y"], b["mode"]] for b in obs["buildings"] if b.get("mode")],
        "revealed_traps": obs.get("revealed_traps", []),
        "facing_east0_south90": [
            [b["kind"], b["x"], b["y"], obs["defense_state"]["facings"][b["id"]]]
            for b in obs["buildings"]
            if b["id"] in obs.get("defense_state", {}).get("facings", {})
        ],
        "walls": wall_lines(obs["walls"]),
        "building_columns": [
            "type",
            "width",
            "height",
            "max_HP",
            "DPS_per_target",
            "range",
            "targets",
            "locations [left,top,optional injured_HP]",
        ],
        "buildings": [[*k, v] for k, v in sorted(groups.items())],
    }


def messages(obs, draft=False):
    state = scout_view(obs)
    names = None
    if not draft:
        pack = obs["loadout"]
        names = (
            set(pack["army"])
            | set(pack["squads"])
            | set(pack["cc_troops"])
            | set(pack["spells"])
            | set(pack["cc_spells"])
            | set(pack["heroes"])
            | set(pack["heroes"].values())
            | {pack["siege"]}
        )
        groups = defaultdict(lambda: [0, 0.0])
        for u in obs["units"]:
            a = groups[(u["unit"], u["x"], u["y"])]
            a[0] += 1
            a[1] += u["hp"]
        state.update(
            tick=obs["ticks"],
            time_limit=obs["max_ticks"],
            score=[obs["stars"], obs["destruction_pct"]],
            camp_remaining=obs["remaining"],
            reserves=obs["strategic_reserves"],
            eternal_tome=obs["eternal_tome"],
            siege_remaining=obs["siege_remaining"],
            siege_unit_id=obs["siege_unit_id"],
            effects=obs["spell_state"],
            fallen_heroes=obs["fallen_heroes"],
            fallen_hero_tiles=obs["fallen_hero_tiles"],
            defense_state=obs["defense_state"],
            defenders=obs["defenders"],
            unit_groups=[[k, x, y, n, round(h, 2)] for (k, x, y), (n, h) in sorted(groups.items())],
        )
    state.update(ruleset=RULESET, rulebook=rulebook(names))
    return [
        {"role": "system", "content": GOAL + (DRAFT if draft else ACTION) + " " + LOOKUP},
        {"role": "user", "content": json.dumps(state, separators=(",", ":"), allow_nan=False)},
    ]


def model_decision(client, obs, draft=False):
    if draft:
        from .draft_contract import run_draft  # noqa: PLC0415 - public prompt module shared by the contract

        return run_draft(obs, lambda chat: client._reply(obs, True, messages=chat))
    chat = messages(obs, False)
    n = 0
    while True:
        reply = client._reply(obs, draft, messages=chat)
        if reply.get("type") != "inspect":
            return reply
        if set(reply) != {"type", "group", "id"} or n >= 6:
            raise InvalidReply("invalid or excessive stat-card request")
        n += 1
        chat += [
            {"role": "assistant", "content": json.dumps(reply)},
            {"role": "user", "content": json.dumps(inspect_card(reply["group"], reply["id"]), separators=(",", ":"))},
        ]
