"""Rescore every arm using the same entry counterfactuals, and audit per-board results."""
from pathlib import Path
import sys,json
from statistics import mean
from pair_score import compare, DOWN
from suite_policy import TASKS,SEEDS

NAMES={"base":"inkling","sft":"army142","grpo":"grpo","sft-grpo":"sft-grpo"}

def load(name):
    return json.loads((DOWN/name).read_text())

def paired(out):
    data=load("paired-models.json")
    for name in NAMES:
        raw=data[name]["raw"] if name in data else json.loads((out/(name+"-paired.json")).read_text())
        r=compare(raw,load("pairs.json"),load("confirm.json"))
        if name in data:
            assert r==data[name]
        data[name]=r
        print(name,r["all"],r["fresh_gain"])
    (DOWN/"grpo-pairs.json").write_text(json.dumps(data,separators=(",",":"))+"\n")
    compact={k:v["pairs"] for k,v in data.items()}
    (DOWN.parent/"data/grpo-pairs.js").write_text("window.pairedModels="+json.dumps(compact,separators=(",",":"))+";\n")

def suite():
    out={}
    for name,slug in NAMES.items():
        runs=[json.loads(line) for line in (DOWN/(slug+"-episodes.jsonl")).read_text().splitlines()]
        assert len(runs)==300 and {(r["board"],r["task"],r["seed"]) for r in runs}=={(b,t,s) for b in range(1,13) for t in TASKS for s in SEEDS}
        stats=load(slug+"-suite.json")
        out[name]={}
        for t in TASKS:
            group=[r["result"] for r in runs if r["task"]==t]
            d=stats[t]["inkling"]
            for key in ("stars","destruction_pct"):
                assert abs(mean(r[key] for r in group)-d[key])<1e-7
            out[name][t]=d
        print(name,[(t,round(d["stars"],3),round(d["destruction_pct"],2)) for t,d in out[name].items()])
    (DOWN/"grpo-suite.json").write_text(json.dumps(out,indent=2)+"\n")

if __name__=="__main__":
    paired(Path(sys.argv[1]))
    if "--suite" in sys.argv:
        suite()
