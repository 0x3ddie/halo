"""Evaluate the pinned base model or a verified SFT adapter on 12 development boards only."""

import sys
import modal

import hashlib
import json
from pathlib import Path

MODEL = "thinkingmachines/Inkling-2-Mini"
REV = "fcd43a4241eb71e9f56f5f4d4bb125438cc613d9"
IMAGE = "public.ecr.aws/whitecircle/halo@sha256:aaeab65bf047504335f83964f88e41575e0d7d4b7e3562392b68f297701425c5"
app = modal.App("clashbench-base-suite")
volume = modal.Volume.from_name("halo-inkling-raid-drafts")
image = (
    modal.Image.from_registry(IMAGE)
    .entrypoint([])
    .add_local_file(
        Path(__file__).with_name("suite_policy.py"), "/evaluation/suite_policy.py"
    )
    .add_local_file(
        Path(__file__).resolve().parents[1] / "dist/downloads/clashbench-agent.zip",
        "/evaluation/kit.zip",
    )
)


@app.function(
    image=image,
    gpu="H200",
    cpu=8,
    memory=98304,
    volumes={"/raid-volume": volume},
    timeout=5400,
    retries=0,
    max_containers=2,
    serialized=True,
    include_source=False,
    env={
        "HF_HUB_OFFLINE": "1",
        "TRANSFORMERS_OFFLINE": "1",
        "TORCHINDUCTOR_CACHE_DIR": "/raid-volume/dev-kernel-cache",
    },
)
def infer(checkpoint=None, checksum=None, condition="correct", paired=None):
    import zipfile, math

    zipfile.ZipFile("/evaluation/kit.zip").extractall("/tmp/eval")
    sys.path[:0] = ["/evaluation", "/tmp/eval"]
    from suite_policy import (
        Episode,
        SEEDS,
        prompt,
        legal,
        draw,
        advance,
        decode,
        LENGTH,
    )
    from transformers import GenerationConfig, LogitsProcessorList
    import torch
    from transformers import (
        AutoTokenizer,
        Inkling2LoopForConditionalGeneration,
        AutoConfig,
    )

    from halo.models.families.inkling2 import apply_inkling2_patches
    from halo.models.attention.inkling2_relative_flex import (
        register_inkling2_relative_flex,
    )

    base_dir = (
        Path(
            "/raid-volume/hf-cache/hub/models--thinkingmachines--Inkling-2-Mini/snapshots"
        )
        / REV
    )
    required = {
        "tokenizer.json": "7f332727f9a3f093dd452a39cc978e6757627e5dad1b0673aa4e75174f236dd6",
        "chat_template.jinja": "53a9035f3255945704b5857657cfb00c1165090c0641c4f782a0cbf268cc16dc",
        "tokenizer_config.json": "bf09342d285139fd37ce10c70878af1d52cb390e9901e10248654293a80ee636",
        "special_tokens_map.json": "c16f44b3594563d82743ddb0417a2be1bfe3e2000dfad2da4b8f32554593e1a0",
    }
    assert all(
        hashlib.sha256((base_dir / n).read_bytes()).hexdigest() == h
        for n, h in required.items()
    )
    index = base_dir / "model.safetensors.index.json"
    shards = (
        set(json.loads(index.read_text())["weight_map"].values())
        if index.exists()
        else {"model.safetensors"}
    )
    assert shards and all(
        (base_dir / n).is_file() and (base_dir / n).stat().st_size > 0 for n in shards
    )
    tok = AutoTokenizer.from_pretrained(base_dir, local_files_only=True)
    tok.padding_side = "left"
    tok.pad_token = "<|endoftext|>"
    cfg = AutoConfig.from_pretrained(base_dir, local_files_only=True)
    apply_inkling2_patches()
    attention = register_inkling2_relative_flex()
    print("loading pinned base", flush=True)
    base = Inkling2LoopForConditionalGeneration.from_pretrained(
        base_dir,
        config=cfg,
        dtype=torch.bfloat16,
        device_map={"": "cuda:0"},
        attn_implementation=attention,
        experts_implementation="grouped_mm",
        local_files_only=True,
    )
    if checkpoint:
        from peft import PeftModel

        ck = Path(checkpoint)
        assert ck.is_relative_to("/raid-volume/runs") and ".." not in ck.parts
        assert (
            hashlib.sha256((ck / "adapter_model.safetensors").read_bytes()).hexdigest()
            == checksum
        )
        base = PeftModel.from_pretrained(base, str(ck), is_trainable=False)
        assert (
            sum(p.numel() for n, p in base.named_parameters() if ".lora_" in n)
            == 7716864
        )
        print("verified adapter", ck.name, checksum, flush=True)
    base.eval()

    def single(x):
        ids = tok.encode(str(x), add_special_tokens=False)
        assert len(ids) == 1
        return ids[0]

    nums = [single(x) for x in range(352)]
    comma = single(",")
    prefix = [
        tok.convert_tokens_to_ids(x) for x in ("<|message_model|>", "<|content_text|>")
    ] + [single("[")]
    results = []
    folder = (
        Path("/raid-volume/base-suite")
        / hashlib.sha256(
            Path("/evaluation/suite_policy.py").read_bytes()
            + Path("/evaluation/kit.zip").read_bytes()
            + REV.encode()
        ).hexdigest()
    )
    folder.mkdir(parents=True, exist_ok=True)
    if checkpoint:
        folder = folder / checksum
        folder.mkdir(parents=True, exist_ok=True)
    assert condition in {"correct", "shuffled"}
    import random

    order = list(range(1, 13))
    random.Random(247).shuffle(order)
    shift = dict(zip(order, order[1:] + order[:1]))
    assert all(k != v for k, v in shift.items())
    if condition == "shuffled":
        folder = folder / "shuffle247-live-target-v1"
        folder.mkdir(parents=True, exist_ok=True)

    def observation(e, r):
        if condition == "correct" or e.phase == "act":
            return e.observe()
        other = Episode(r["task"], shift[r["board"]])
        if e.phase == "plan" and r["task"] == "full":
            other.step(e.inputs[0])
        assert other.phase == e.phase
        return other.observe()

    if paired:
        folder = folder / hashlib.sha256(json.dumps(paired).encode()).hexdigest()
        folder.mkdir(exist_ok=True)
    for task in (("scout",) if paired else ("scout", "adapt", "plan", "army", "full")):
        dest = folder / (task + ".json")
        if dest.exists():
            results.extend(json.loads(dest.read_text()))
            continue
        jobs = [
            (Episode(task, b), dict(board=b, task=task, seed=s, choices=[]))
            for b in range(1, 13)
            for s in SEEDS
        ]
        if paired:
            jobs = [(None, dict(board=b, edit=k, seed=s, choices=[]))
                    for k, maps in paired.items() for b in range(1,13) for s in SEEDS]
        active = jobs
        turn = 0
        while active:
            phase = "scout" if paired else active[0][0].phase
            assert paired or all(e.phase == phase for e, r in active) and turn < 11
            limit = 2 * LENGTH[phase] - 1
            gen = GenerationConfig(
                do_sample=False,
                use_cache=True,
                max_new_tokens=limit,
                eos_token_id=base.generation_config.eos_token_id,
                pad_token_id=tok.pad_token_id,
            )
            for j in range(0, len(active), 10):
                chunk = active[j : j + 10]
                views = ([paired[r["edit"]][r["board"]-1] for _,r in chunk] if paired
                         else [observation(e, r) for e, r in chunk])
                rows = [
                    tok.apply_chat_template(
                        v if paired else prompt(v),
                        tokenize=True,
                        add_generation_prompt=True,
                        return_dict=True,
                    )["input_ids"]
                    + prefix
                    for v in views
                ]
                print(task, turn, phase, j, max(map(len, rows)), flush=True)
                assert (
                    max(map(len, rows)) + limit
                    <= cfg.text_config.max_position_embeddings
                )
                batch = tok.pad(
                    {"input_ids": rows},
                    padding=True,
                    return_attention_mask=True,
                    return_tensors="pt",
                ).to("cuda")
                vals = [[] for _ in rows]

                class Sampler:
                    def __call__(self, input_ids, scores):
                        chosen = [comma] * len(rows)
                        if (input_ids.shape[1] - batch.input_ids.shape[1]) % 2 == 0:
                            for i, row in enumerate(scores[:, nums].float().tolist()):
                                p = vals[i]
                                r = chunk[i][1]
                                options = list(legal(phase, p))
                                logits = [row[x] for x in options]
                                assert all(map(math.isfinite, logits))
                                x = draw(
                                    r["seed"],
                                    task,
                                    r["board"],
                                    turn,
                                    len(p),
                                    options,
                                    logits,
                                )
                                p.append(x)
                                chosen[i] = nums[x]
                        mask = torch.full_like(scores, -torch.inf)
                        mask[range(len(rows)), chosen] = 0
                        return mask

                with torch.inference_mode():
                    out = base.generate(
                        **batch,
                        generation_config=gen,
                        logits_processor=LogitsProcessorList([Sampler()]),
                        logits_to_keep=1,
                        disable_compile=True,
                    )
                for (e, r), v, p, tokens in zip(
                    chunk,
                    views,
                    vals,
                    out[:, batch.input_ids.shape[1] :].tolist(),
                    strict=True,
                ):
                    assert tokens[::2] == [nums[x] for x in p] and tokens[1::2] == [
                        comma
                    ] * (len(p) - 1)
                    r["choices"].append(p)
                    if paired:
                        continue
                    answer = decode(v, p)
                    if condition == "shuffled":
                        r["shown_board"] = shift[r["board"]]
                        assert answer == decode(e.observe(), p)
                    advance(e, answer)
                del batch, out
            if paired:
                break
            turn += 1
            active = [(e, r) for e, r in active if e.result is None]
        records = [r if paired else dict(r, result=e.result) for e, r in jobs]
        dest.write_text(json.dumps(records))
        volume.commit()
        results.extend(records)
        print("saved", task, len(records) if paired else sum(r["result"]["valid"] for r in records), flush=True)
    return results


if __name__ == "__main__":
    with modal.enable_output(), app.run(detach=True):
        if len(sys.argv) not in (2, 4, 5):
            raise SystemExit(
                "expected output.json [checkpoint_path adapter_sha256 [shuffled]]"
            )
        call = infer.spawn(*sys.argv[2:])
        print(call.object_id, flush=True)
        records = call.get()
        Path(sys.argv[1]).write_text(json.dumps(records))
