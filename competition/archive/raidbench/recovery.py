"""Train-only DART-inspired diagnostic. Measure recovery before training on corrections."""

from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from statistics import mean
import json, sys
from .army_sft import play, decode, DRAFTS, StrategicRaid, CurriculumController
from .published_meta import published
from .transfer_report import paired, avg


def trial(job, seed=714, offset=None, plan_seed=None):
    source, values, index = job
    layout = published(source)
    i, j = divmod(max(range(12), key=values.__getitem__), 4)
    army = decode(dict(phase="army"), DRAFTS[i])
    clean, plan = play(layout, plan_seed or seed, army, j)
    if offset is None:
        offset = 1 if index % 2 else -1
    plan[1] += offset

    def run(correct):
        env = StrategicRaid(layout, army, seed)
        ctrl = CurriculumController()
        o = env.observe()
        actions = decode(dict(phase="plan", state=o), plan)["actions"]
        changes = []
        while not o["done"]:
            t = o["ticks"]
            a = actions[t] if t < len(actions) else dict(type="wait")
            if correct and a["type"] == "cast":
                x, y = ctrl.spell_target(a["spell"], o) or (22, 22)
                if [x, y] != [a["x"], a["y"]]:
                    changes.append([t, a["spell"], a["x"], a["y"], x, y])
                a.update(x=x, y=y)
            o = env.step(a)
        r = env.result()
        return [r["stars"], r["destruction_pct"]], changes

    stale, _ = run(False)
    recovered, changes = run(True)
    return dict(
        slug=source["slug"],
        offset=offset,
        clean=clean if not plan_seed or plan_seed == seed else None,
        stale=stale,
        recovered=recovered,
        changes=changes,
    )


if __name__ == "__main__":
    d = Path(sys.argv[1])
    src = json.loads((d / "train-maps.json").read_text())
    values = json.loads((d / "train-scores.json").read_text())
    assert len(src) == 80 and {r["slug"] for r in src} == set(values)
    with ProcessPoolExecutor(8) as pool:
        rows = list(pool.map(trial, [(x, values[x["slug"]], i) for i, x in enumerate(src)]))
    report = {k: avg([r[k] for r in rows]) for k in ("clean", "stale", "recovered")}
    report.update(
        delta=[paired([r["recovered"][i] - r["stale"][i] for r in rows]) for i in (0, 1)],
        changes=sum(len(r["changes"]) for r in rows),
    )
    print(report)
    (d / "recovery.json").write_text(json.dumps(dict(summary=report, rows=rows)))
