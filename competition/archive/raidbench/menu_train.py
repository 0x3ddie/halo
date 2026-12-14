"""Matched GRPO and actor-critic PPO for joint army/entry choice."""

import hashlib
import json
import sys
from pathlib import Path

import modal

from .site.scripts.suite_modal import IMAGE, REV, volume

app = modal.App("clashbench-menu")
image = modal.Image.from_registry(IMAGE).entrypoint([])


@app.function(
    image=image,
    gpu="H200",
    cpu=6,
    memory=98304,
    timeout=3600,
    volumes={"/raid-volume": volume},
    serialized=True,
    include_source=False,
    retries=0,
    max_containers=2,
    env={"HF_HUB_OFFLINE": "1", "PYTORCH_CUDA_ALLOC_CONF": "expandable_segments:True"},
)
def train(payload, warm, run_id):
    import torch
    from peft import LoraConfig, get_peft_model
    from transformers import (
        AutoConfig,
        Inkling2LoopForConditionalGeneration,
    )

    from halo.models.attention.inkling2_relative_flex import register_inkling2_relative_flex
    from halo.models.families.inkling2 import apply_inkling2_patches
    from halo.trainers.grpo.objective.advantages import group_relative_advantages

    torch.manual_seed(491)
    path = Path("/raid-volume/hf-cache/hub/models--thinkingmachines--Inkling-2-Mini/snapshots") / REV

    apply_inkling2_patches()
    cfg = AutoConfig.from_pretrained(path, local_files_only=True)
    model = Inkling2LoopForConditionalGeneration.from_pretrained(
        path,
        config=cfg,
        dtype=torch.bfloat16,
        device_map={"": "cuda:0"},
        attn_implementation=register_inkling2_relative_flex(),
        experts_implementation="grouped_mm",
        local_files_only=True,
    )
    model = get_peft_model(
        model,
        LoraConfig(
            r=16,
            lora_alpha=32,
            lora_dropout=0,
            target_modules=r".*language_model\.layers\.\d+\.self_attn\.(q_proj|k_proj|v_proj|relative_position_bias|o_proj)\.linear",
            task_type="CAUSAL_LM",
        ),
    )
    params = [p for p in model.parameters() if p.requires_grad]
    assert sum(p.numel() for p in params) == 7716864
    model.enable_input_require_grads()
    model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": True})
    rows, nums, pad = payload
    import random

    assert len(rows) == 108 and all(len(r["rewards"]) == (12 if i < 80 else 0) for i, r in enumerate(rows))
    reward = torch.tensor([r["rewards"] for r in rows[:80]], device="cuda")

    def forward(idx):
        n = max(len(rows[i]["ids"]) for i in idx)
        x = torch.tensor([[pad] * (n - len(rows[i]["ids"])) + rows[i]["ids"] for i in idx], device="cuda")
        return (
            model(input_ids=x, attention_mask=(x != pad).long(), use_cache=False, logits_to_keep=1)
            .logits[:, -1, nums]
            .float()
            .log_softmax(-1)
        )

    def batches(seed):
        order = list(range(80))
        random.Random(seed).shuffle(order)
        return [order[i : i + 4] for i in range(0, 80, 4)]

    def update(opt, loss):
        opt.zero_grad(set_to_none=True)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(params, 1, error_if_nonfinite=True)
        opt.step()

    results = {}

    def record(name, log):
        model.eval()
        with torch.no_grad():
            preds = (
                torch.cat([forward(list(range(i, min(i + 12, len(rows))))) for i in range(80, len(rows), 12)])
                .exp()
                .tolist()
            )
        result = dict(predictions={r["slug"]: p for r, p in zip(rows[80:], preds, strict=True)}, log=log)
        if name != "base":
            dest = Path("/raid-volume/runs") / run_id / name
            assert not dest.exists()
            model.save_pretrained(dest, safe_serialization=True, save_embedding_layers=False)
            result.update(
                path=str(dest), sha256=hashlib.sha256((dest / "adapter_model.safetensors").read_bytes()).hexdigest()
            )
        results[name] = result
        print("recorded", name, flush=True)

    if warm:
        model.train()
        opt = torch.optim.AdamW(params, lr=5e-5, weight_decay=0.0)
        history = []
        for idx in batches(42):
            loss = torch.nn.functional.nll_loss(forward(idx), reward[idx].argmax(1))
            update(opt, loss)
            history.append(loss.item())
        record("sft", history)
    else:
        record("base", [])
    initial = [p.detach().clone() for p in params]
    for method in ("grpo", "ppo"):
        with torch.no_grad():
            for p, v in zip(params, initial, strict=True):
                p.copy_(v)
        model.train()
        torch.manual_seed(491)
        opt = torch.optim.AdamW(params, lr=1e-5, weight_decay=0.0)
        critic = torch.nn.Sequential(
            torch.nn.LayerNorm(12), torch.nn.Linear(12, 32), torch.nn.Tanh(), torch.nn.Linear(32, 1)
        ).cuda()
        value_opt = torch.optim.AdamW(critic.parameters(), lr=0.005)
        history = []
        for step, idx in enumerate(batches(491)):
            logp = forward(idx)
            old = logp.detach()
            rng = torch.Generator(device="cuda").manual_seed(9000 + step)
            actions = torch.multinomial(old.exp(), 32, replacement=True, generator=rng)
            returns = reward[idx].gather(1, actions)
            if method == "grpo":
                advantage = group_relative_advantages(returns.flatten(), 32, "group", std_floor=0.1).view_as(returns)
            else:
                # V(s) sees only pre-action policy logits, never the sampled action or outcome.
                value = critic(old) + 1.0
                advantage = returns - value.detach()
                advantage = (advantage - advantage.mean()) / advantage.std().clamp_min(0.1)
                vl = (value - returns.mean(1, keepdim=True)).square().mean()
                value_opt.zero_grad(set_to_none=True)
                vl.backward()
                value_opt.step()
            for epoch in range(2):
                if epoch:
                    logp = forward(idx)
                ratio = (logp - old).gather(1, actions).exp()
                kl = (old.exp() * (old - logp)).sum(1).mean()
                entropy = -(logp.exp() * logp).sum(1).mean()
                loss = (
                    -torch.minimum(ratio * advantage, ratio.clamp(0.8, 1.2) * advantage).mean()
                    + 0.02 * kl
                    - 0.005 * entropy
                )
                update(opt, loss)
            history.append(
                dict(
                    reward=returns.mean().item(),
                    entropy=entropy.item(),
                    clip=((ratio - 1).abs() > 0.2).float().mean().item(),
                    kl=kl.item(),
                    value_loss=vl.item() if method == "ppo" else None,
                )
            )
            if step % 5 == 0:
                print(method, step, history[-1], flush=True)
        record(("sft-" if warm else "") + method, history)
    volume.commit()
    return results


if __name__ == "__main__":
    import time

    out = Path(sys.argv[1])
    payload = json.loads((out / "menu.json").read_text())
    run_id = "menu-" + str(int(time.time()))
    with modal.enable_output(), app.run(detach=True):
        calls = {k: train.spawn(payload, k == "warm", run_id) for k in ["cold", "warm"]}
        print({k: v.object_id for k, v in calls.items()}, flush=True)
        for k, v in calls.items():
            (out / (k + ".json")).write_text(json.dumps(v.get()))
