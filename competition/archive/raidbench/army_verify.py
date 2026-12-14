"""Read-only verification of a completed private Modal SFT run."""

import sys, json, math, hashlib, struct
from pathlib import Path
import modal

out = Path(sys.argv[1])
remote = "runs/" + sys.argv[2]
vol = modal.Volume.from_name("halo-inkling-raid-drafts")


def fetch(name):
    body = b"".join(vol.read_file(remote + "/" + name))
    path = out / "sft" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body)
    return body


if "--debug" in sys.argv:
    print(fetch("training.log").decode(errors="replace")[-2200:])
    sys.exit()
plan = json.loads(fetch("launch.json"))
audit = json.loads(fetch("loss-mask-audit.json"))
assert plan["dataset_sha256"] == hashlib.sha256((out / "train-sft.jsonl").read_bytes()).hexdigest()
local = json.loads((out / "token-audit.json").read_text())
assert local["task"] == "suite"
assert audit["rows"] == plan["rows"] == len(local["rows"])
assert audit["supervised_tokens"] == sum(r["assistant_json_tokens"] + 4 for r in local["rows"])
assert audit["prompt_tokens_ignored"] == sum(r["tokens_before_assistant"] for r in local["rows"])
print(audit, flush=True)
if "--check" in sys.argv:
    sys.exit()
log = fetch("training.log").decode(errors="replace")
paths = [e.path for e in vol.listdir(remote + "/adapter") if "checkpoint-" in e.path]
step = max(int(p.split("checkpoint-")[-1].strip("/")) for p in paths)
prefix = f"adapter/checkpoint-{step}/"
st = json.loads(fetch(prefix + "trainer_state.json"))
assert step == st["global_step"] == st["max_steps"] and st["epoch"] >= 0.999
losses = [v["loss"] for v in st["log_history"] if "loss" in v]
assert losses and all(math.isfinite(v) for v in losses)
cfg = json.loads(fetch(prefix + "adapter_config.json"))
adapter = fetch(prefix + "adapter_model.safetensors")
n = struct.unpack("<Q", adapter[:8])[0]
header = json.loads(adapter[8 : n + 8])
tensors = [v for k, v in header.items() if k != "__metadata__"]
assert max(v["data_offsets"][1] for v in tensors) == len(adapter) - 8 - n
count = sum(math.prod(v["shape"]) for v in tensors)
assert count == 7716864
record = dict(
    run=remote,
    checkpoint=remote + "/" + prefix,
    model=plan["config"]["model_name_or_path"],
    sha256=hashlib.sha256(adapter).hexdigest(),
    dataset_sha256=plan["dataset_sha256"],
    parameters=count,
    steps=step,
    epoch=st["epoch"],
    loss_mask=audit,
    mean_logged_loss=sum(losses) / len(losses),
    first_loss=losses[0],
    last_loss=losses[-1],
    training_commit=plan["halo_commit"],
)
(out / "sft/verified.json").write_text(json.dumps(record, indent=2) + "\n")
print(record)
