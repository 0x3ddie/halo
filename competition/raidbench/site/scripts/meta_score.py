"""Score each chosen side across all five simulation seeds, with one vote per model seed."""
import sys,json
from pathlib import Path
from statistics import mean
from meta_run import layouts, SEEDS, SIDES, legal
from competition.raidbench.strategy_rules import BUILDINGS

dest=Path(__file__).resolve().parents[1]/"dist"
out=Path(sys.argv[1])
read=lambda n:json.loads((out/(n+".json")).read_text())
raids=read("raids")
assert len(raids)==12
maps=[]
for l,runs in zip(layouts(),raids,strict=True):
    assert len(runs)==5 and all(list(row)==list(SIDES) for row in runs)
    meta=l["source_metadata"]
    src=meta["source"]
    maps.append(dict(name=meta["name"],slug=meta["slug"],url=src["url"],author=src["authorHandle"],
        game=src["inGameUrl"],date=src["publishedAt"][:10],digest=src["placementDigestSha256"],
        walls=l["walls"],buildings=[dict(kind=b["kind"],footprint=b["footprint"]) for b in l["buildings"]],
        modes=l["audit"]["standardized_modes"],runs=runs,models={}))
def avg(rs):
    return [round(mean(values),6) for values in zip(*rs)]
raw={}
for model in ("base","sft","grpo","sft-grpo"):
    raw[model]=read(model)
    keyed={(r["board"],r["seed"]):r for r in raw[model]}
    assert len(keyed)==len(raw[model])==60
    for i,m in enumerate(maps,1):
        sides=[]
        for s in SEEDS:
            r=keyed[i,s]
            p,=r["choices"]
            assert r["edit"]=="published" and len(p)==7 and all(v in legal("scout",p[:j]) for j,v in enumerate(p))
            sides.append(SIDES[p[-1]])
        m["models"][model]=dict(sides=sides,mean=avg([row[d] for d in sides for row in m["runs"]]))
stats={k:avg([m["models"][k]["mean"] for m in maps]) for k in raw}
fixed={d:avg([row[d] for m in maps for row in m["runs"]]) for d in SIDES}
print(stats,fixed)
data=dict(maps=maps,means=stats,fixed=fixed,seeds=SEEDS)
(dest/"data/meta.js").write_text("window.metaBases="+json.dumps(data,separators=(",",":"))+";\n")
(dest/"downloads/meta.json").write_text(json.dumps(dict(data,raw=raw),indent=2)+"\n")
