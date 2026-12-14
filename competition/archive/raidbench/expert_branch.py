"""Fork identical states on train only. A fork changes one legal cast, then resumes the original plan."""

from copy import deepcopy

from .expert import FastRaid, StrategicRaid, army, decode, published, target
from .site.scripts.suite_policy import pack, prompt
from .strategy_runner import scouting


def label(view, tokens):
    decode(view, tokens)
    return dict(messages=prompt(view) + [dict(role="assistant", content=pack(tokens))])


def snapshot(env):
    state = StrategicRaid.observe(env)
    return dict(
        t=env.ticks,
        stars=state["stars"],
        destruction=state["destruction_pct"],
        buildings=[[b["id"], b["hp"]] for b in state["buildings"] if b["hp"] > 0],
        units=[[u["id"], u["unit"], u["x"], u["y"], u["hp"]] for u in state["units"] if u["hp"] > 0],
    )


def rollout(env, actions, point):
    clone = deepcopy(env)
    start = env.ticks
    action = dict(actions[start], x=point[0], y=point[1])
    future = []
    while not clone.done:
        t = clone.ticks
        clone.step(action if t == start else actions[t] if t < len(actions) else dict(type="wait"))
        if clone.ticks - start in (1, 5, 15) or clone.done and clone.ticks - start < 15:
            future.append(snapshot(clone))
    v = clone.result()
    return dict(action=action, outcome=[v["stars"], v["destruction_pct"]], future=future)


def fork(env, actions, idx, seed, shift, slug):
    o = StrategicRaid.observe(env)
    a = actions[env.ticks]
    v = dict(phase="act", state=o, scheduled=a)
    scheduled = (a["x"], a["y"])
    points = [scheduled]
    for mode in (0, 1, 2):
        pt = target(o, a["spell"], mode)
        if pt not in points:
            points.append(pt)
    # Fill the remaining action slots with distinct, visible targets.
    for b in sorted(o["buildings"], key=lambda b: -b["dps"]):
        if len(points) >= 4:
            break
        pt = (b["x"], b["y"])
        if b["hp"] > 0 and pt not in points:
            points.append(pt)
    if len(points) < 2:
        return None
    branches = [rollout(env, actions, p) for p in points]
    best = max(range(len(points)), key=lambda i: branches[i]["outcome"])
    for i, (p, b) in enumerate(zip(points, branches)):
        b["tokens"] = [int(i != 0), *p]
        decoded = decode(v, b["tokens"])
        assert (a if i == 0 else decoded) == b["action"]
    return dict(
        slug=slug,
        seed=seed,
        offset=shift,
        tick=env.ticks,
        cast=idx,
        messages=prompt(v),
        branches=branches,
        best=best,
        unique=sum(b["outcome"] == branches[best]["outcome"] for b in branches) == 1,
    )


def branch(x, row):
    layout = published(x)
    g = row["winner"]
    load = army(g)
    plan = row["plan"]
    demos = [
        label(dict(phase="army", state=scouting(layout, 8101)), g[:15]),
        label(dict(phase="plan", state=StrategicRaid(layout, load, 8101).observe()), plan),
    ]
    data = []
    for seed in (8311, 8312):
        for shift in (0, 1 if plan[1] < 4 and (plan[1] == 0 or seed == 8311) else -1):
            played = plan.copy()
            played[1] += shift
            actions = decode(dict(phase="plan", state=dict(loadout=load)), played)["actions"]
            env = FastRaid(layout, load, seed)
            forks = []
            cast = 0
            while not env.done:
                t = env.ticks
                a = actions[t] if t < len(actions) else dict(type="wait")
                if a["type"] == "cast":
                    if cast in (0, 3, 6):
                        case = fork(env, actions, cast, seed, shift, x["slug"])
                        if case:
                            forks.append(case)
                    cast += 1
                env.step(a)
            result = env.result()
            assert all(c["branches"][0]["outcome"] == [result["stars"], result["destruction_pct"]] for c in forks)
            data.extend(forks)
    return dict(demos=demos, cases=data)
