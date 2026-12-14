"""Evaluate both new adapters via the same pinned runner as base and SFT."""
import json,sys
from pathlib import Path
from pair_models import inputs
from suite_modal import app, infer, REV
import modal

if __name__=="__main__":
    out=Path(sys.argv[1])
    views=inputs()
    with modal.enable_output(),app.run(detach=True):
        for mode in ("paired","suite"):
            jobs={}
            for name in ("grpo","sft-grpo"):
                meta=json.loads((out/(name+"-train.json")).read_text())
                assert meta["revision"]==REV and len(meta["log"])==24
                dest=out/(name+"-"+mode+".json")
                call=infer.spawn(meta["path"],meta["sha256"],"correct",views if mode=="paired" else None)
                jobs[dest]=call
                print(mode,name,call.object_id,flush=True)
            for dest,call in jobs.items():
                rows=call.get()
                assert len(rows)==300
                dest.write_text(json.dumps(rows))
                print("saved",dest,flush=True)
