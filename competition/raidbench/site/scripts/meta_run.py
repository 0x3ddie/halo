"""Evaluate four frozen policies on published geometry, with no synthetic edits."""
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
import sys,json
from competition.raidbench.published_meta import layouts
from competition.raidbench.paired_bases import score
from competition.raidbench.unified import StrategicRaid, FIXED, POINTS
from suite_policy import SEEDS,SIDES,prompt,legal
from pair_models import CK,SHA

def benchmark(layout):
    return [{d:score(layout,d,s) for d in SIDES} for s in SEEDS]

def view(layout):
    o=StrategicRaid(layout,deepcopy(FIXED),17).observe()
    return prompt(dict(state=o,phase="scout",probes=POINTS),paired=True)

def infer_all(out):
    import modal
    from suite_modal import app,infer
    prompts={"published":[view(l) for l in layouts()]}
    auth={"base":(None,None),"sft":(CK,SHA)}
    for name in ("grpo","sft-grpo"):
        a=json.loads((out.parent/"grpo"/(name+"-train.json")).read_text())
        auth[name]=a["path"],a["sha256"]
    with modal.enable_output(),app.run(detach=True):
        jobs={}
        for name,(ck,sha) in auth.items():
            jobs[name]=infer.spawn(ck,sha,"correct",prompts)
            print(name,jobs[name].object_id,flush=True)
        for name,call in jobs.items():
            rows=call.get()
            assert len(rows)==60
            (out/(name+".json")).write_text(json.dumps(rows))

if __name__=="__main__":
    out=Path(sys.argv[1])
    if sys.argv[2]=="simulate":
        with ProcessPoolExecutor(6) as pool:
            runs=list(pool.map(benchmark,layouts()))
        (out/"raids.json").write_text(json.dumps(runs))
    else:
        infer_all(out)
