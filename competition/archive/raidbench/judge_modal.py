"""Run exactly the standalone judge on Modal, shuttling only the requested layout pack."""

import json, sys
from pathlib import Path
import modal
from .site.scripts.suite_modal import IMAGE, volume
from .judge import REV

root = Path(__file__).parent
app = modal.App("clashbench-transfer")
image = modal.Image.from_registry(IMAGE).entrypoint([])
for path in [
    *root.glob("*.py"),
    root / "site/scripts/suite_policy.py",
    *root.glob("data/*combat.json"),
    root / "data/cc_troop_ids.json",
    root / "data/ability_sources.json",
    root / "data/combat_levels.json.gz",
]:
    if not path.name.startswith("test_"):
        image = image.add_local_file(path, "/app/competition/raidbench/" + str(path.relative_to(root)))


@app.function(
    image=image,
    gpu="H200",
    cpu=8,
    memory=98304,
    volumes={"/raid-volume": volume},
    timeout=6500,
    max_containers=2,
    retries=0,
    serialized=True,
    include_source=False,
    env={
        "HF_HUB_OFFLINE": "1",
        "PYTORCH_CUDA_ALLOC_CONF": "expandable_segments:True",
        "TRANSFORMERS_OFFLINE": "1",
        "TORCHINDUCTOR_CACHE_DIR": "/raid-volume/dev-kernel-cache",
    },
)
def run(src, seeds, ck, sha, static):
    import sys

    sys.path.insert(0, "/app")
    from competition.raidbench.judge import evaluate

    path = Path("/raid-volume/hf-cache/hub/models--thinkingmachines--Inkling-2-Mini/snapshots") / REV
    return evaluate(src, seeds, ck, sha, path, static)


if __name__ == "__main__":
    from .site.scripts.pair_models import CK, SHA

    src = json.loads(Path(sys.argv[1]).read_text())
    out = Path(sys.argv[2])
    out.mkdir(exist_ok=True, parents=True)
    adapters = {"base": (None, None), "sft": (CK, SHA)}
    if len(sys.argv) > 3:
        info = json.loads(Path(sys.argv[3]).read_text())
        adapters = {"transfer": (info["path"], info["sha256"])}
    with modal.enable_output(), app.run(detach=True):
        calls = {}
        for name, (ck, sha) in adapters.items():
            calls[name] = run.spawn(src, [17, 29, 53], ck, sha, False)
            print(name, calls[name].object_id, flush=True)
        for name, c in calls.items():
            rows = c.get()
            (out / (name + ".json")).write_text(json.dumps(rows))
