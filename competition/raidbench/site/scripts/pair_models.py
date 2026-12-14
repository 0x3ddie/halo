"""From Halo root, set PYTHONPATH=. and pass an output directory."""
import json
import sys
from pathlib import Path
from competition.raidbench.paired_bases import variants
from competition.raidbench.unified import Episode, FIXED
from suite_policy import prompt

CK = "/raid-volume/runs/20261209-135746Z-9259c5bf9258-158d18/adapter/checkpoint-142"
SHA = "25e89f5ff61b1a39b981369a165d20927920e98ea3dae10d960eeb35887b76e4"


def inputs():
    paired = {}
    for b in range(1, 13):
        e = Episode("scout", b)
        for key, layout, _ in variants(b):
            e.layout = layout
            e.start(FIXED)
            view = e.observe()
            messages = prompt(view, paired=True)
            paired.setdefault(key, []).append(messages)
    assert len({json.dumps(m) for maps in paired.values() for m in maps}) == 60
    return paired


if __name__ == "__main__":
    import modal
    from suite_modal import app, infer
    out = Path(sys.argv[1])
    data = inputs()
    with modal.enable_output(), app.run(detach=True):
        for name, ck, digest in [("base", None, None), ("sft", CK, SHA)]:
            call = infer.spawn(ck, digest, "correct", data)
            print(name, call.object_id, flush=True)
            rows = call.get()
            assert len(rows) == 300
            (out / (name + ".json")).write_text(json.dumps(rows))
