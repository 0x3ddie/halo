"""Independent, unmodified simulator replay of every opening and a sample of counterfactuals."""

import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from .expert import FRESH, SEARCH, army, published, sources, target
from .expert_export import selection
from .site.scripts.suite_policy import advance, decode, prompt
from .unified import Episode


def replay(job):
    x, r, s, expected, react = job
    e = Episode.raid(published(x), s)
    advance(e, army(r["winner"]))
    advance(e, decode(e.observe(), r["plan"]))
    while not e.result:
        v = e.observe()
        if react:
            point = target(v["state"], v["scheduled"]["spell"], r["winner"][-1])
            answer = decode(v, [1, *point])
        else:
            answer = {"type": "finish"}
        advance(e, answer)
    assert e.result["valid"] and [e.result["stars"], e.result["destruction_pct"]] == expected, (
        x["slug"],
        s,
        e.result,
        expected,
    )
    return 1


def check_case(job):
    x, r, c = job
    p = r["plan"].copy()
    p[1] += c["offset"]
    for b in c["branches"]:
        e = Episode.raid(published(x), c["seed"])
        advance(e, army(r["winner"]))
        advance(e, decode(e.observe(), p))
        while e.obs["ticks"] < c["tick"]:
            advance(e, dict(type="follow", seconds=1))
        v = e.observe()
        assert prompt(v) == c["messages"]
        advance(e, decode(v, b["tokens"]))
        if not e.result:
            e.step({"type": "finish"})
        assert e.result["valid"] and [e.result["stars"], e.result["destruction_pct"]] == b["outcome"]
    return len(c["branches"])


if __name__ == "__main__":
    out = Path(sys.argv[1])
    jobs = []
    for split in ["train", "dev"]:
        for x in sources(split):
            winner = selection(out, x["slug"])["expert"]
            jobs.append((x, winner, SEARCH, winner["search"], False))
            if split == "dev":
                for i, s in enumerate(FRESH):
                    jobs.extend([(x, winner, s, winner["fresh"][i], True), (x, winner, s, winner["static"][i], False)])
    with ProcessPoolExecutor(7) as pool:
        if "--cases" in sys.argv:
            checks = []
            for i, x in enumerate(sources("train")[::10]):
                r, b = json.loads((out / "branch" / (x["slug"] + ".json")).read_text())
                checks.append((x, r, b["cases"][(i * 5) % len(b["cases"])]))
            print(sum(pool.map(check_case, checks)), "counterfactual branches checked")
        else:
            print(sum(pool.map(replay, jobs)), "opening and fresh-seed raids checked")
