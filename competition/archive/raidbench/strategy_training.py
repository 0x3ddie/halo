"""Audit the exact Inkling SFT conversation tokens and write a local Halo LoRA config."""

import argparse
import hashlib
import json
from pathlib import Path

MODEL = "thinkingmachines/Inkling-2-Mini"
REVISION = "fcd43a4241eb71e9f56f5f4d4bb125438cc613d9"
TOKENIZER_FILES = {
    "tokenizer.json": "7f332727f9a3f093dd452a39cc978e6757627e5dad1b0673aa4e75174f236dd6",
    "chat_template.jinja": "53a9035f3255945704b5857657cfb00c1165090c0641c4f782a0cbf268cc16dc",
    "tokenizer_config.json": "bf09342d285139fd37ce10c70878af1d52cb390e9901e10248654293a80ee636",
    "special_tokens_map.json": "c16f44b3594563d82743ddb0417a2be1bfe3e2000dfad2da4b8f32554593e1a0",
}
ASSISTANT = "<|message_model|>"
TEMPLATE = Path(__file__).resolve().parents[2] / "examples/sft/inkling2/inkling2-mini-1gpu-lora.yaml"


def load_tokenizer(directory=None):
    from transformers import AutoTokenizer  # noqa: PLC0415 - optional CPU tokenizer check

    if directory is None:
        from huggingface_hub import snapshot_download  # noqa: PLC0415 - optional online tokenizer download

        directory = snapshot_download(MODEL, revision=REVISION, allow_patterns=list(TOKENIZER_FILES))
    for name, digest in TOKENIZER_FILES.items():
        if hashlib.sha256((Path(directory) / name).read_bytes()).hexdigest() != digest:
            raise ValueError(f"{name} differs from the pinned {MODEL} revision {REVISION}")
    return AutoTokenizer.from_pretrained(directory, local_files_only=True, trust_remote_code=False)


def valid_suite_label(values, question):
    if not isinstance(values, list) or not all(type(x) is int for x in values):
        return False
    if "Choose whether to keep the scheduled spell target" in question:
        return len(values) == 3 and values[0] in (0, 1) and all(0 <= x < 44 for x in values[1:])
    return len(values) in (15, 31)


def measure(row, tokenizer, *, entry=False, suite=False):
    """Check the actual serialized question, complete JSON answer and model stop, without truncation."""
    msgs = row["messages"]
    if [m["role"] for m in msgs] != ["system", "user", "assistant"]:
        raise ValueError("expected system, user, then one final assistant draft")
    if any(not isinstance(m["content"], str) or not m["content"] for m in msgs):
        raise ValueError("expected non-empty text for every message")
    answer = msgs[-1]["content"]
    if entry:
        if answer not in {"N", "E", "S", "W"}:
            raise ValueError("expected a single legal compass direction")
    elif suite:
        values = json.loads(answer)
        if not valid_suite_label(values, msgs[1]["content"]):
            raise ValueError("expected a numerical army, plan or legal spell decision")
    elif not isinstance(json.loads(answer), dict):
        raise ValueError("assistant draft must be a JSON object")
    ids = tokenizer.apply_chat_template(
        msgs, tokenize=True, return_dict=True, add_generation_prompt=False, truncation=False, padding=False
    )["input_ids"]
    marker, text, closer, stop = (
        tokenizer.convert_tokens_to_ids(s)
        for s in (ASSISTANT, "<|content_text|>", "<|end_message|>", "<|content_model_end_sampling|>")
    )
    if ids.count(marker) != 1:
        raise ValueError("expected exactly one assistant turn marker in the rendered conversation")
    i = ids.index(marker)
    if ids[i + 1 : i + 2] != [text] or ids[-2:] != [closer, stop]:
        raise ValueError("assistant content marker or final model stop is missing")
    prefix = tokenizer.apply_chat_template(
        msgs[:2], tokenize=True, return_dict=True, add_generation_prompt=True, truncation=False, padding=False
    )["input_ids"]
    if prefix != ids[:i]:
        raise ValueError("inference prefix token IDs differ from the submitted training example")
    payload = ids[i + 2 : -2]
    if entry and (len(payload) != 1 or payload != tokenizer.encode(answer, add_special_tokens=False)):
        raise ValueError("entry must match a single legal inference token")
    if suite:
        pieces = ["["] + [part for i, x in enumerate(values) for part in ([",", str(x)] if i else [str(x)])] + ["]"]
        chunks = [tokenizer.encode(piece, add_special_tokens=False) for piece in pieces]
        if any(len(chunk) != 1 for chunk in chunks) or payload != [chunk[0] for chunk in chunks]:
            raise ValueError("numeric assistant tokens differ from the inference grammar")
    controls = {token_id for token_id, token in tokenizer.added_tokens_decoder.items() if token.special}
    if any(t in controls for t in payload):
        raise ValueError("assistant draft contains a control token")
    if tokenizer.decode(payload, skip_special_tokens=False, clean_up_tokenization_spaces=False) != answer:
        raise ValueError("rendered assistant tokens do not reproduce the entire draft")
    return {"tokens_before_assistant": i, "assistant_json_tokens": len(payload), "total_tokens": len(ids)}


def audit(dataset, tokenizer, cap=8192, *, entry=False, suite=False):
    if cap < 1:
        raise ValueError("token ceiling must be positive")
    dataset = Path(dataset)
    if dataset.suffix.lower() != ".jsonl":
        raise ValueError("expected the local train-sft.jsonl export")
    digest = hashlib.sha256()
    rows = []
    with dataset.open("rb") as stream:
        for line_no, line in enumerate(stream, 1):
            digest.update(line)
            try:
                rows.append({"line": line_no, **measure(json.loads(line), tokenizer, entry=entry, suite=suite)})
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError(f"{dataset.name}, line {line_no}: {exc}") from exc
    if not rows:
        raise ValueError(f"{dataset.name} contains no demonstrations")
    peak = max(row["total_tokens"] for row in rows)
    return {
        "task": "entry" if entry else "suite" if suite else "draft",
        "model": MODEL,
        "revision": REVISION,
        "dataset_sha256": digest.hexdigest(),
        "exact_inference_prefixes": len(rows),
        "ceiling": cap,
        "rows": rows,
        "max_total_tokens": peak,
        "rows_fitting": sum(row["total_tokens"] <= cap for row in rows),
        "config_max_length": min(cap, ((peak + 255) // 256) * 256) if peak <= cap else None,
    }


def build_config(dataset, audit_result, output_dir):
    if audit_result["config_max_length"] is None:
        raise ValueError(
            f"{audit_result['max_total_tokens']} tokens needed, above the {audit_result['ceiling']}-token ceiling. "
            "No config written. Compact the shared scout and regenerate the export, or audit with a tested larger budget."
        )
    import yaml  # noqa: PLC0415 - optional when only auditing tokens

    config = yaml.safe_load(TEMPLATE.read_text())
    config.update(
        model_revision=REVISION,
        dataset=[str(Path(dataset).resolve())],
        conversation_field="messages",
        train_on_completions_only=True,
        train_on_last_assistant_only=True,
        max_length=audit_result["config_max_length"],
        dataset_num_proc=1,
        test_size=None,
        eval_strategy="no",
        gradient_accumulation_steps=1,
        warmup_steps=0,
        save_strategy="epoch",
        report_to="none",
        output_dir=str(output_dir),
    )
    if audit_result.get("task") == "entry":
        config.update(
            gradient_accumulation_steps=8,
            learning_rate=5e-5,
            warmup_steps=12,
            save_strategy="steps",
            save_steps=50,
            save_total_limit=2,
        )
    if audit_result.get("task") == "suite":
        config.update(gradient_accumulation_steps=4, learning_rate=5e-5, warmup_steps=6, save_strategy="epoch")
    config.pop("eval_steps", None)
    return config


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("dataset", type=Path)
    p.add_argument("--out", required=True, type=Path, help="Write a launch config only if all rows fit")
    p.add_argument("--report", type=Path, help="Write per-row counts even when rows exceed the budget")
    p.add_argument("--tokenizer-dir", type=Path, help="Offline directory with the four pinned tokenizer files")
    p.add_argument("--suite", action="store_true")
    p.add_argument("--entry", action="store_true", help="Audit a single legal entry token instead of an army draft")
    p.add_argument("--ceiling", type=int, default=8192, help="Hardware sequence budget (default 8192)")
    p.add_argument("--output-dir", default="checkpoints/inkling-raid-draft", help="Halo checkpoint destination")
    args = p.parse_args(argv)
    paths = [path.resolve() for path in (args.dataset, args.out, args.report) if path is not None]
    if len(set(paths)) != len(paths):
        p.error("input, config and report paths must be distinct")
    try:
        report = audit(
            args.dataset, load_tokenizer(args.tokenizer_dir), args.ceiling, entry=args.entry, suite=args.suite
        )
        if args.report:
            args.report.parent.mkdir(parents=True, exist_ok=True)
            args.report.write_text(json.dumps(report, indent=2) + "\n")
        config = build_config(args.dataset, report, args.output_dir)
        import yaml  # noqa: PLC0415 - only the config writer needs PyYAML

        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(yaml.safe_dump(config, sort_keys=False))
    except (ValueError, OSError) as exc:
        p.exit(1, f"{exc}\n")
    print(  # noqa: T201 - CLI output
        f"{len(report['rows'])} complete examples, longest {report['max_total_tokens']} tokens; "
        f"wrote max_length={config['max_length']} to {args.out}"
    )


if __name__ == "__main__":
    main()
