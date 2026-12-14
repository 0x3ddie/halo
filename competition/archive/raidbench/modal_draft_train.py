"""Preflight an Inkling draft dataset locally, or explicitly launch Halo SFT on Modal."""

import argparse
import hashlib
import json
import subprocess
import sys
import tarfile
import tempfile
import uuid
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path

from .strategy_training import ASSISTANT, MODEL, REVISION, build_config, valid_suite_label

REPO = Path(__file__).resolve().parents[2]
IMAGE = "public.ecr.aws/whitecircle/halo@sha256:aaeab65bf047504335f83964f88e41575e0d7d4b7e3562392b68f297701425c5"
GPU = "H200"
VOLUME = "halo-inkling-raid-drafts"
APP = "halo-inkling-draft-sft"
# File allowlist for a private remote run; generated maps, test seeds and credentials are never input.
SOURCE = (
    "halo",
    "scripts/training/sft.py",
    "pyproject.toml",
    "examples/sft/inkling2/inkling2-mini-1gpu-lora.yaml",
    "competition/raidbench/__init__.py",
    "competition/raidbench/modal_draft_train.py",
    "competition/raidbench/strategy_training.py",
)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def checked_inputs(directory):
    dataset = Path(directory) / "train-sft.jsonl"
    payload = dataset.read_bytes()
    report = json.loads((Path(directory) / "token-audit.json").read_text())
    rows = report.get("rows", [])
    lines = payload.splitlines()
    if sha(payload) != report["dataset_sha256"] or (
        report["model"],
        report["revision"],
    ) != (MODEL, REVISION):
        raise ValueError("Dataset or pinned Inkling revision differs from its token audit")
    if not rows or not (len(lines) == len(rows) == report["rows_fitting"]):
        raise ValueError("The token audit must account for every training example")
    entry = report.get("task") == "entry"
    for i, (raw, row) in enumerate(zip(lines, rows, strict=True), 1):
        chat = json.loads(raw)["messages"]
        if [m["role"] for m in chat] != [
            "system",
            "user",
            "assistant",
        ]:
            raise ValueError(f"Row {i} has an invalid message sequence")
        if entry:
            if chat[-1]["content"] not in {"N", "E", "S", "W"} or row["assistant_json_tokens"] != 1:
                raise ValueError(f"Row {i} has no legal entry token")
        elif report.get("task") == "suite":
            values = json.loads(chat[-1]["content"])
            if (
                not valid_suite_label(values, chat[1]["content"])
                or row["assistant_json_tokens"] != 2 * len(values) + 1
            ):
                raise ValueError(f"Row {i} has an invalid suite label")
        elif not isinstance(json.loads(chat[-1]["content"]), dict):
            raise ValueError(f"Row {i} has no final army object")
        if (
            row["line"] != i
            or row["assistant_json_tokens"] <= 0
            or row["tokens_before_assistant"] <= 0
            or row["total_tokens"] != row["tokens_before_assistant"] + row["assistant_json_tokens"] + 4
        ):
            raise ValueError(f"Inconsistent token audit on row {i}")
    peak = max(row["total_tokens"] for row in rows)
    if not (
        report["max_total_tokens"]
        == peak
        <= report["config_max_length"]
        <= report["ceiling"]
        <= (10240 if entry else 8192)
    ):
        raise ValueError("The measured dataset does not fit the selected token budget")
    return payload, report


def prepare(directory, *, run_id=None):
    payload, report = checked_inputs(directory)
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True, cwd=REPO).strip()
    if not run_id:
        run_id = f"{datetime.now(UTC):%Y%m%d-%H%M%SZ}-{report['dataset_sha256'][:12]}-{uuid.uuid4().hex[:6]}"
    root = Path("/raid-volume/runs") / run_id
    config = build_config(Path("/raid-input/train-sft.jsonl"), report, root / "adapter")
    config.update(push_to_hub=False, seed=42, data_seed=42)
    plan = {
        "run_id": run_id,
        "halo_commit": commit,
        "image": IMAGE,
        "gpu": GPU,
        "gpus": 1,
        "volume": VOLUME,
        "run_directory": str(root),
        "dataset_sha256": report["dataset_sha256"],
        "rows": len(report["rows"]),
        "max_total_tokens": report["max_total_tokens"],
        "config": config,
        "timeout_seconds": 6 * 3600,
    }
    return payload, report, plan


def source_archive(commit):
    return subprocess.check_output(["git", "archive", "--format=tar", commit, *SOURCE], cwd=REPO)


def packed_mask_check(dataset, report, tokenizer, eos_ids, collator, processor):
    """Use the Halo image's own row renderer and packed completion-only collator on every example."""
    marker = tokenizer.convert_tokens_to_ids(ASSISTANT)
    content = tokenizer.convert_tokens_to_ids("<|content_text|>")
    stop = tokenizer.convert_tokens_to_ids("<|content_model_end_sampling|>")
    checked = supervised = total = 0
    for row, audited in zip(dataset, report["rows"], strict=True):
        ids = processor(row)["input_ids"]
        if len(ids) != audited["total_tokens"] or ids.count(marker) != 1 or ids[-1] != stop or ids[-1] not in eos_ids:
            raise ValueError(f"Halo rendered different tokens on row {audited['line']}")
        start = ids.index(marker)
        if (
            start != audited["tokens_before_assistant"]
            or ids[start + 1] != content
            or tokenizer.decode(
                ids[start + 2 : -2],
                skip_special_tokens=False,
                clean_up_tokenization_spaces=False,
            )
            != row["messages"][-1]["content"]
        ):
            raise ValueError(f"Halo rendered a different answer on row {audited['line']}")
        labels = collator([{"input_ids": ids, "seq_lengths": [len(ids)]}])["labels"][0].tolist()
        if labels != [-100] * start + ids[start:]:
            raise ValueError(f"Halo loss mask does not isolate the full final answer on row {audited['line']}")
        checked += 1
        supervised += len(ids) - start
        total += len(ids)
    return {
        "rows": checked,
        "supervised_tokens": supervised,
        "prompt_tokens_ignored": total - supervised,
    }


def worker_preflight(directory, run):
    from transformers import AutoConfig, GenerationConfig  # noqa: PLC0415

    from halo.data.collators.packing import DataCollatorForCompletionOnlyLMWithPacking  # noqa: PLC0415
    from halo.data.pipeline.text_rows import build_chat_row_processor  # noqa: PLC0415
    from halo.data.sources.loading import load_dataset_from_source  # noqa: PLC0415
    from halo.data.turn_markers import resolve_eos_token_ids  # noqa: PLC0415

    from .strategy_training import load_tokenizer  # noqa: PLC0415

    _, report = checked_inputs(directory)
    tokenizer = load_tokenizer()
    tokenizer.pad_token = "<|endoftext|>"
    model = AutoConfig.from_pretrained(MODEL, revision=REVISION)
    gen = GenerationConfig.from_pretrained(MODEL, revision=REVISION)
    eos_ids = resolve_eos_token_ids(tokenizer, model, gen)
    dataset = load_dataset_from_source(str(directory / "train-sft.jsonl"))["train"]
    processor = build_chat_row_processor(tokenizer, report["config_max_length"], "messages", eos_token_ids=eos_ids)
    collator = DataCollatorForCompletionOnlyLMWithPacking(ASSISTANT, tokenizer, True, eos_token_ids=eos_ids)
    result = packed_mask_check(dataset, report, tokenizer, eos_ids, collator, processor)
    (run / "loss-mask-audit.json").write_text(json.dumps(result, indent=2) + "\n")


def launch(directory):
    if sys.version_info[:2] != (3, 12):
        raise ValueError("Use a Python 3.12 Modal client to match the pinned Halo worker image")

    import modal  # noqa: PLC0415
    import yaml  # noqa: PLC0415

    payload, report, plan = prepare(directory)
    archive = source_archive(plan["halo_commit"])
    # Only version-controlled training source is mounted, regardless of other files in the checkout.
    if subprocess.check_output(["git", "diff", "--name-only", "HEAD", "--", *SOURCE], cwd=REPO).strip():
        raise ValueError("Commit changes to the training source so the archived code matches the local preflight")
    app = modal.App(APP)
    volume = modal.Volume.from_name(VOLUME, create_if_missing=True)
    with tempfile.TemporaryDirectory(prefix="raid-draft-modal-") as temp:
        bundle = Path(temp)
        source, inputs = bundle / "source", bundle / "inputs"
        inputs.mkdir()
        with tarfile.open(fileobj=BytesIO(archive)) as tar:
            tar.extractall(source, filter="data")
        for needed in SOURCE:
            if not (source / needed).exists():
                raise ValueError(f"Missing committed training source: {needed}")
        (inputs / "train-sft.jsonl").write_bytes(payload)
        (inputs / "token-audit.json").write_text(json.dumps(report))
        (inputs / "train.yaml").write_text(yaml.safe_dump(plan["config"], sort_keys=False))
        (inputs / "launch.json").write_text(json.dumps(plan, indent=2))
        image = (
            modal.Image.from_registry(IMAGE)
            .entrypoint([])
            .add_local_dir(source, "/raid-checkout")
            .add_local_dir(inputs, "/raid-input")
        )
        remote_environment = {
            "PYTHONPATH": "/raid-checkout",
            "PYTORCH_CUDA_ALLOC_CONF": "expandable_segments:True",
            "HF_HOME": "/raid-volume/hf-cache",
            "WANDB_DISABLED": "true",
            "HF_HUB_OFFLINE": "1",
            "TRANSFORMERS_OFFLINE": "1",
            "PYTHONUNBUFFERED": "1",
        }

        @app.function(
            image=image,
            gpu=GPU,
            cpu=8,
            memory=98304,
            volumes={"/raid-volume": volume},
            env=remote_environment,
            timeout=plan["timeout_seconds"],
            retries=0,
            max_containers=1,
            include_source=False,
            serialized=True,
        )
        def train(run_dir):
            import shutil  # noqa: PLC0415
            import subprocess as sp  # noqa: PLC0415
            from pathlib import Path as P  # noqa: PLC0415

            run = P(run_dir)
            run.mkdir(parents=True, exist_ok=False)
            for name in ("launch.json", "train.yaml", "token-audit.json"):
                shutil.copy2(P("/raid-input") / name, run / name)
            try:
                with (run / "training.log").open("w", buffering=1) as log:
                    for command in (
                        [
                            "python",
                            "-m",
                            "competition.raidbench.modal_draft_train",
                            "--worker-preflight",
                            "--data-dir",
                            "/raid-input",
                            "--run-dir",
                            run_dir,
                        ],
                        ["python", "scripts/training/sft.py", "/raid-input/train.yaml"],
                    ):
                        with sp.Popen(
                            command, cwd="/raid-checkout", stdout=sp.PIPE, stderr=sp.STDOUT, text=True
                        ) as child:
                            for line in child.stdout:
                                log.write(line)
                                if (
                                    "loss" in line
                                    or "train_runtime" in line
                                    or "Error:" in line
                                    or "Saving model checkpoint" in line
                                ):
                                    print(line.rstrip()[-500:], flush=True)
                            if child.wait():
                                raise sp.CalledProcessError(child.returncode, command)
                        volume.commit()
                if not list((run / "adapter").rglob("adapter_model.safetensors")):
                    raise RuntimeError("Training exited without saving a LoRA adapter")
            finally:
                volume.commit()
            return run_dir

        with modal.enable_output(), app.run(detach=True):
            call = train.spawn(plan["run_directory"])
            print(  # noqa: T201
                f"Modal call {call.object_id}, output {VOLUME}:{plan['run_directory']}",
                flush=True,
            )  # noqa: T201
            print(call.get())  # noqa: T201


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data-dir", required=True, type=Path)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate the local dataset and print the worker plan",
    )
    mode.add_argument("--train", action="store_true", help="Start a billed one-GPU Modal job")
    mode.add_argument("--worker-preflight", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("--run-dir", type=Path, help=argparse.SUPPRESS)
    args = p.parse_args(argv)
    if args.worker_preflight:
        if not args.run_dir:
            p.error("worker preflight requires an output directory")
        worker_preflight(args.data_dir, args.run_dir)
    elif args.train:
        launch(args.data_dir)
    else:
        print(json.dumps(prepare(args.data_dir)[-1], indent=2))  # noqa: T201


if __name__ == "__main__":
    main()
