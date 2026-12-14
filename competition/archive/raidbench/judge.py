"""One-process GPU evaluator. No Modal dependency or private storage required."""

import argparse, hashlib, json, math
from pathlib import Path
from statistics import mean
from .site.scripts.suite_policy import legal, draw, advance, decode, LENGTH, prompt
from .unified import Episode
from .published_meta import published

MODEL = "thinkingmachines/Inkling-2-Mini"
REV = "fcd43a4241eb71e9f56f5f4d4bb125438cc613d9"


def token_batches(items, limit, count, cap=106000):
    """Bound padded input plus decoding tokens, preserving stable sample keys."""
    batches = []
    chunk = []
    width = 0
    for item in items:
        size = len(item[2]) + limit
        if chunk and (len(chunk) >= count or max(width, size) * (len(chunk) + 1) > cap):
            batches.append(chunk)
            chunk = []
            width = 0
        width = max(width, size)
        chunk.append(item)
    if chunk:
        batches.append(chunk)
    return batches


def evaluate(sources, seeds, checkpoint=None, checksum=None, base_dir=None, static=False):
    from huggingface_hub import snapshot_download

    if base_dir is None:
        base_dir = Path(snapshot_download(MODEL, revision=REV))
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

    required = {
        "tokenizer.json": "7f332727f9a3f093dd452a39cc978e6757627e5dad1b0673aa4e75174f236dd6",
        "chat_template.jinja": "53a9035f3255945704b5857657cfb00c1165090c0641c4f782a0cbf268cc16dc",
        "tokenizer_config.json": "bf09342d285139fd37ce10c70878af1d52cb390e9901e10248654293a80ee636",
        "special_tokens_map.json": "c16f44b3594563d82743ddb0417a2be1bfe3e2000dfad2da4b8f32554593e1a0",
    }
    assert all(hashlib.sha256((base_dir / n).read_bytes()).hexdigest() == h for n, h in required.items())
    index = base_dir / "model.safetensors.index.json"
    shards = set(json.loads(index.read_text())["weight_map"].values()) if index.exists() else {"model.safetensors"}
    assert shards and all((base_dir / n).is_file() and (base_dir / n).stat().st_size > 0 for n in shards)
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
        if not ck.exists():
            ck = Path(snapshot_download(checkpoint))
        assert not checksum or (
            hashlib.sha256((ck / "adapter_model.safetensors").read_bytes()).hexdigest() == checksum
        )
        base = PeftModel.from_pretrained(base, str(ck), is_trainable=False)
        assert sum(p.numel() for n, p in base.named_parameters() if ".lora_" in n) == 7716864
        print("verified adapter", ck.name, checksum, flush=True)
    base.eval()

    def single(x):
        ids = tok.encode(str(x), add_special_tokens=False)
        assert len(ids) == 1
        return ids[0]

    nums = [single(x) for x in range(352)]
    comma = single(",")
    prefix = [tok.convert_tokens_to_ids(x) for x in ("<|message_model|>", "<|content_text|>")] + [single("[")]

    task = "full"
    jobs = [
        (Episode.raid(published(x), seed), dict(board=x["slug"], seed=seed, task=task, choices=[]))
        for x in sources
        for seed in seeds
    ]
    active = jobs
    turn = 0
    while active:
        phase = active[0][0].phase
        assert all(e.phase == phase for e, r in active) and turn < 11
        limit = 2 * LENGTH[phase] - 1
        gen = GenerationConfig(
            do_sample=False,
            use_cache=True,
            max_new_tokens=limit,
            eos_token_id=base.generation_config.eos_token_id,
            pad_token_id=tok.pad_token_id,
        )
        prepared = []
        for e, r in active:
            view = e.observe()
            ids = (
                tok.apply_chat_template(prompt(view), tokenize=True, add_generation_prompt=True, return_dict=True)[
                    "input_ids"
                ]
                + prefix
            )
            prepared.append(((e, r), view, ids))
        if turn >= 2:
            prepared.sort(key=lambda x: len(x[2]), reverse=True)
        pending = list(reversed(token_batches(prepared, limit, 16 if turn < 2 else 24)))
        j = 0
        while pending:
            items = pending.pop()
            chunk, views, rows = map(list, zip(*items))
            print(task, turn, phase, j, max(map(len, rows)), flush=True)
            assert max(map(len, rows)) + limit <= cfg.text_config.max_position_embeddings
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

            try:
                with torch.inference_mode():
                    out = base.generate(
                        **batch,
                        generation_config=gen,
                        logits_processor=LogitsProcessorList([Sampler()]),
                        logits_to_keep=1,
                        disable_compile=True,
                    )
            except torch.cuda.OutOfMemoryError:
                if len(items) == 1:
                    raise
                del batch
                mid = len(items) // 2
                pending.extend([items[mid:], items[:mid]])
                torch.cuda.empty_cache()
                print("retrying smaller batches", len(items), flush=True)
                continue
            j += len(items)
            for (e, r), v, p, tokens in zip(
                chunk,
                views,
                vals,
                out[:, batch.input_ids.shape[1] :].tolist(),
                strict=True,
            ):
                assert tokens[::2] == [nums[x] for x in p] and tokens[1::2] == [comma] * (len(p) - 1)
                r["choices"].append(p)
                answer = decode(v, p)
                advance(e, answer)
            del batch, out
        turn += 1
        if static and turn == 2:
            for e, r in active:
                if e.result is None:
                    e.step({"type": "finish"})
        active = [(e, r) for e, r in active if e.result is None]
    return [dict(r, result=e.result) for e, r in jobs]


def summary(rows):
    return dict(
        n=len(rows),
        valid=sum(r["result"]["valid"] for r in rows),
        stars=mean(r["result"]["stars"] for r in rows),
        destruction=mean(r["result"]["destruction_pct"] for r in rows),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--model", default=MODEL, help="base model ID or local/Hub adapter")
    p.add_argument("--seed", type=int, nargs="+", default=[17])
    p.add_argument("--layouts", type=Path, default=Path(__file__).with_name("transfer") / "eval-maps.json")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--static", action="store_true")
    args = p.parse_args()
    records = evaluate(
        json.loads(args.layouts.read_text()),
        args.seed,
        None if args.model == MODEL else args.model,
        static=args.static,
    )
    args.out.write_text(json.dumps(records))
    print(json.dumps(summary(records)))
