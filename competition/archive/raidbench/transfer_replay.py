"""Replay exact decisions and matched open-loop plans on correct and displaced layouts."""

from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
import json, sys
from .unified import Episode, SIDES
from .published_meta import published, PACK
from .site.scripts.suite_policy import advance, decode, pack


class Film(Episode):
    def tick(self, action):
        super().tick(action)
        self.capture()

    def capture(self):
        o = self.obs
        if not self.frames:
            self.initial_walls = set(map(tuple, o["walls"]))
        breached = sorted(self.initial_walls - set(map(tuple, o["walls"])))
        self.frames.append(
            [
                o["ticks"],
                o["stars"],
                o["destruction_pct"],
                [[i, round(b["hp"] / b["max_hp"], 3)] for i, b in enumerate(o["buildings"]) if b["hp"] != b["max_hp"]],
                [[u["unit"], u["x"], u["y"], round(u["hp"] / u["max_hp"], 2)] for u in o["units"] if u["hp"] > 0],
                breached,
            ]
        )


def replay(job):
    x, r, other = job
    assert x["slug"] == r["board"] and other["seed"] == r["seed"] and other["board"] != r["board"]
    layout = published(x)
    film = r["seed"] == 17 or r["result"]["stars"] == 3
    e = (Film if film else Episode).raid(layout, r["seed"])
    if film:
        e.frames = []
        e.capture()
    for p in r["choices"]:
        advance(e, decode(e.observe(), p))
    assert e.result == r["result"] and e.result["valid"], (r["board"], e.result, r["result"])

    def static(q):
        a = Episode.raid(layout, r["seed"])
        for p in q["choices"][:2]:
            advance(a, decode(a.observe(), p))
        if a.result is None:
            a.step({"type": "finish"})
        assert a.result["valid"]
        return [a.result["stars"], a.result["destruction_pct"]]

    return dict(
        slug=r["board"],
        seed=r["seed"],
        raid=[e.result["stars"], e.result["destruction_pct"]],
        plan=static(r),
        shuffled=static(other),
        army=decode(dict(phase="army"), r["choices"][0])["army"],
        side=SIDES[r["choices"][1][0]],
        frames=e.frames if film else None,
    )


def jobs(src, rows):
    index = {(r["board"], r["seed"]): r for r in rows}
    assert len(index) == len(rows) == len(src) * 3
    return [
        (x, index[x["slug"], s], index[src[(i + 1) % len(src)]["slug"], s])
        for i, x in enumerate(src)
        for s in (17, 29, 53)
    ]


if __name__ == "__main__":
    out = Path(sys.argv[1])
    for name in sys.argv[2:]:
        path = out / (name + ".json")
        src = json.loads((PACK if name.startswith("dev/") else out / "eval-maps.json").read_text())
        inputs = jobs(src, json.loads(path.read_text()))
        with ProcessPoolExecutor(7) as pool:
            data = list(pool.map(replay, inputs))
        path.with_suffix(".verified.json").write_text(pack(data))
        print(name, len(data), flush=True)
