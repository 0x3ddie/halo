# Inkling entry-side ablation

One public scout goes to both learners. The fixed dragon army and the deployment controller match the development entry benchmark. Set DATA to a fresh directory, then run from the repository root with Python 3.11 or later.

```sh
python3 -m competition.raidbench.entry_dataset "$DATA"
python3 -m competition.raidbench.entry_export "$DATA"
python3 -m competition.raidbench.entry_audit "$DATA"
```

The scorer uses 12 local workers. It resumes from complete sequential rows in scores.jsonl. Use a fresh directory after changing simulator code. The three training families alternate for seeds 2100000 through 2101999. No test family can pass the training assignment check. The only test information needed for exclusion is the existing reserved seed list. No held-out geometry is generated or compared. The 12 development prompts serve as a formatting reference and duplicate check. No development outcome is a training target.

Each layout has four center-slot raids with identical battle seeds and controller rules. Labels rank stars before destruction. The overlap check counts identical building types at identical footprints across training and development. The highest overlap was 26 of 91. This check does not establish independence from every possible transformation.

| File | Rows | Purpose |
|---|---:|---|
| train-sft.jsonl | 1,909 | One strict winner per scout. The natural label counts are 269 north, 553 east, 716 south and 371 west. |
| train-grpo-matched.jsonl | 1,909 | Same scouts in the same order, with all four completions and rewards. Use for the controlled GRPO arms. |
| train-grpo.jsonl | 2,000 | All training boards, including 91 tied winners. |
| origins.jsonl | 2,000 | Join by one-based line numbers to the original seed, family, winner set and prompt hash. |
| scores.jsonl | 2,000 | The measured stars and destruction of all 8,000 raids. |

The offline GRPO reward is stars plus destruction percentage divided by 101. This preserves lexicographic order for every individual outcome. GRPO groups use north, east, south, west order. Training observes no seed or score in the prompt.

## Supervised run

Use Transformers 5.24.1, Jinja2 and PyYAML for the local audit. The tokenizer files are checked against the pinned revision. Pass an optional local directory with the tokenizer-dir flag. The Modal launch needs Python 3.12, Modal 1.7.0, PyYAML, and the private volume with the cached model. The last command starts one billed H200.

```sh
python3 -m competition.raidbench.strategy_training "$DATA/train-sft.jsonl" --entry --ceiling 10240 --report "$DATA/token-audit.json" --out "$DATA/inkling-lora.yaml"
python3 -m competition.raidbench.modal_draft_train --data-dir "$DATA" --dry-run
python3.12 -m competition.raidbench.modal_draft_train --data-dir "$DATA" --train
```

The worker trains a fresh attention LoRA from Inkling-2-Mini for one epoch with eight microbatches per update. Peak learning rate is 0.00005 with 12 warmup steps and cosine decay. The longest training conversation has 9,709 tokens and the packing limit is 9,728. Halo's actual collator supervised one answer letter and four template tokens per example. No development or test evaluation runs inside the trainer. Compare future adapters on development scouts using identical decoding settings, and include the fixed-side and shuffled-scout controls before interpreting strategy improvements.
