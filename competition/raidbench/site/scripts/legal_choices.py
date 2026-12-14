"""One direct legal-token decision per development board, scored offline."""

import sys
import modal
import contextlib
import hashlib
import json
from pathlib import Path

MODEL = "thinkingmachines/Inkling-2-Mini"
REV = "fcd43a4241eb71e9f56f5f4d4bb125438cc613d9"
SHA = "b48dab8e6fa59f96ba04006d608dad245cb5b30dada2718681d000d08b9a8b95"
CHECKPOINT = (
    "/raid-volume/runs/20261207-112517Z-226c82ace8d3-f80545/adapter/checkpoint-229"
)
IMAGE = "public.ecr.aws/whitecircle/halo@sha256:aaeab65bf047504335f83964f88e41575e0d7d4b7e3562392b68f297701425c5"
app = modal.App("clashbench-legal-choices")
volume = modal.Volume.from_name("halo-inkling-raid-drafts")
image = modal.Image.from_registry(IMAGE).entrypoint([])


@app.function(
    image=image,
    gpu="H200",
    cpu=8,
    memory=98304,
    volumes={"/raid-volume": volume},
    timeout=900,
    retries=0,
    max_containers=1,
    serialized=True,
    include_source=False,
    env={
        "HF_HUB_OFFLINE": "1",
        "TRANSFORMERS_OFFLINE": "1",
        "TORCHINDUCTOR_CACHE_DIR": "/raid-volume/dev-kernel-cache",
    },
)
def infer(cases, checkpoint=CHECKPOINT, checksum=SHA):
    import torch
    from transformers import (
        AutoTokenizer,
        Inkling2LoopForConditionalGeneration,
        AutoConfig,
    )
    from peft import PeftModel
    from halo.models.families.inkling2 import apply_inkling2_patches
    from halo.models.attention.inkling2_relative_flex import (
        register_inkling2_relative_flex,
    )

    ck = Path(checkpoint)
    assert (
        hashlib.sha256((ck / "adapter_model.safetensors").read_bytes()).hexdigest()
        == checksum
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
    print("loading pinned base and adapter", flush=True)
    base = Inkling2LoopForConditionalGeneration.from_pretrained(
        base_dir,
        config=cfg,
        dtype=torch.bfloat16,
        device_map={"": "cuda:0"},
        attn_implementation=attention,
        experts_implementation="grouped_mm",
        local_files_only=True,
    )
    model = PeftModel.from_pretrained(base, str(ck), is_trainable=False).eval()
    assert (
        sum(p.numel() for n, p in model.named_parameters() if ".lora_" in n)
        == 7_716_864
    )
    results = {}
    prefix = [
        tok.convert_tokens_to_ids(t) for t in ("<|message_model|>", "<|content_text|>")
    ]
    for task, rows in cases.items():
        letters = "ABCD" if task == "menu" else "NESW"
        ids = [tok.encode(x, add_special_tokens=False) for x in letters]
        assert all(len(x) == 1 for x in ids) and len(set(x[0] for x in ids)) == 4
        tokens = [
            tok.apply_chat_template(
                m, tokenize=True, add_generation_prompt=True, return_dict=True
            )["input_ids"]
            + prefix
            for m in rows
        ]
        assert max(map(len, tokens)) < cfg.text_config.max_position_embeddings
        for arm in ("base", "tuned"):
            scores = []
            with (
                model.disable_adapter() if arm == "base" else contextlib.nullcontext(),
                torch.inference_mode(),
            ):
                for i in range(0, len(tokens), 4):
                    batch = tok.pad(
                        {"input_ids": tokens[i : i + 4]},
                        padding=True,
                        return_attention_mask=True,
                        return_tensors="pt",
                    ).to("cuda")
                    logits = (
                        model(**batch, logits_to_keep=1, use_cache=False)
                        .logits[:, -1, [x[0] for x in ids]]
                        .float()
                    )
                    assert torch.isfinite(logits).all()
                    scores.extend(logits.cpu().tolist())
                    print(task, arm, len(scores), flush=True)
            results[task + "/" + arm] = scores
    return dict(
        scores=results,
        revision=REV,
        adapter=checksum,
        device=torch.cuda.get_device_name(0),
    )


def prepare(kit):
    cases = {}
    menus = []
    for task, path in (("menu", kit), ("direction", kit / "entry")):
        rows = [
            json.loads(x) for x in (path / "prompts.jsonl").read_text().splitlines()
        ]
        assert [x["case_id"] for x in rows] == [f"b{i:02}" for i in range(1, 13)]
        chats = []
        for row in rows:
            m = row["messages"]
            if task == "menu":
                obs = json.loads(m[1]["content"])
                menus.append([a["id"] for a in obs["army_menu"]])
                assert set(menus[-1]) == {
                    "dragons",
                    "electro-dragons",
                    "dragon-riders",
                    "witches-and-titans",
                }
                for label, army in zip("ABCD", obs["army_menu"], strict=True):
                    army["letter"] = label
                m[1]["content"] = json.dumps(obs, separators=(",", ":"))
                m[0]["content"] = (
                    m[0]["content"].split("Return only")[0]
                    + "Reply with just the uppercase letter of the chosen army: A, B, C or D."
                )
            chats.append(m)
        cases[task] = chats
    return cases, menus


if __name__ == "__main__":
    entry_only = sys.argv[3:] == ["--entry-239"]
    if entry_only:
        checkpoint = "/raid-volume/runs/20261209-103505Z-62dcf70b20d7-9a6e0b/adapter/checkpoint-239"
        checksum = "3ef0c1b0a66713477b158e92425b3f77a06915b8ffbff8dd903526df1768c7db"
        source = Path(sys.argv[1]) / "entry/prompts.jsonl"
        rows = [json.loads(x) for x in source.read_text().splitlines()]
        assert [r["case_id"] for r in rows] == [f"b{i:02}" for i in range(1, 13)]
        cases = {"direction": [r["messages"] for r in rows]}
        menus = []
    else:
        assert len(sys.argv) == 3
        checkpoint, checksum = CHECKPOINT, SHA
        cases, menus = prepare(Path(sys.argv[1]))
    target = Path(sys.argv[2])
    assert not target.exists()
    with modal.enable_output(), app.run():
        raw = infer.remote(cases, checkpoint, checksum)
    raw.update(
        menus=menus,
        prompts_sha256=hashlib.sha256(
            json.dumps(cases, sort_keys=True).encode()
        ).hexdigest(),
    )
    target.write_text(json.dumps(raw, indent=2, allow_nan=False))
