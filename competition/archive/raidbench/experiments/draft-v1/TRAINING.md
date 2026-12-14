# Inkling draft training data

The first supervised run teaches max-level TH19 army drafting. A scout describes visible buildings, walls, deployment tiles and legal units. The target is the legal army with the best simulator outcome among five candidates on that board, with a single deterministic deployment controller. No model demonstrations or paid API labels are mixed into these rows.

## Reproduce the dataset

Use Python 3.11+ in the private checkout. Set `DATA` to a new or matching output directory. No network, model weights or GPU are needed for the first two commands.

```sh
python3 -m competition.raidbench.draft_dataset --train-per-family 80 --dev-count 12 --workers 9 --out "$DATA"
python3 -m competition.raidbench.draft_dataset_audit "$DATA" --out "$DATA/data-audit.json"
python3 -m competition.raidbench.strategy_training "$DATA/train-sft.jsonl" \
  --report "$DATA/token-audit.json" --out "$DATA/inkling-lora.yaml"
python3 -m competition.raidbench.modal_draft_train --data-dir "$DATA" --dry-run
```

The tokenizer step needs Transformers 5.24.1, PyYAML and Jinja2. It can use a cached copy via `--tokenizer-dir`. The hash must match the pinned tokenizer. The [Modal guide](../../MODAL_DRAFT_TRAINING.md) describes the explicit billed launch command and where the private adapter will be saved.

## Dataset card

| Split | Families | Boards scored | Raids | Training or development examples |
|---|---|---:|---:|---:|
| Train | Paired Rooms, Central Keep, Broken Lanes | 240 | 1,200 | 229 |
| Development | Split Keep | 12 | 60 | 12 |
| Frozen test | Staggered Courts, Crossroads | 0 | 0 | 0 |

The 40 [frozen assignments](manifest.json) stay separate. Generation admits train and development families only and rejects every test seed before map construction. No test prompts, geometry or scores were generated in preparing the dataset. The 252 training and development boards have distinct visible geometry under the documented check. Geometric near-duplication against the unopened test boards remains unmeasured.

Each comparison includes the fixed air draft, a Witch/Titan ground draft, two rotating named armies and one sampled full-roster draft. Each has 352 camp spaces, 60 donated troop spaces, 11 home and four donated spell spaces, a siege and four heroes with pets. Every candidate shares the map, battle seed, and deployment controller with its opponents. Rank first by stars, then by buildings destroyed. Eleven boards had ties for best and produced no training row.

The 229 winners contain 13 distinct full armies. Fixed air won 119 of those examples. This is a first supervised pilot for predicting which army will work on a given board. The five candidates are a finite menu and the simulator approximates live combat. These labels do not establish an optimal army, a benefit to training, or a real-game benchmark score.

## Artifacts

* `train-sft.jsonl` and `dev-sft.jsonl` contain the shared scout prompt and validated canonical JSON response. Only `train-sft.jsonl` is sent to the trainer.
* `scores.jsonl` and `origins.jsonl` connect each demonstration to its generator family, seed, candidates and outcomes. Those identifiers and outcomes are excluded from the model prompt.
* `generation.json`, `data-audit.json` and `token-audit.json` record source hashes, split checks, label counts and complete token lengths.
* For the verified training data, the SHA-256 is `226c82ace8d3b782f5cf6d7a2aac091899387e5861686e5594970998bb64ebc1`. The 229 rows span 7,408–7,553 tokens. The run config allows 7,680 tokens. The final assistant turn and closing tokens remain intact on every row.

Use the [development evaluator](../../DRAFT_CONTRACT.md) to compare served base and tuned models after the first training run. Reserve the final 40 boards until the checkpoint and settings are fixed.

## First completed run

The [run record](sft-run-01.json) identifies the private Modal checkpoint, verified weights and exact training inputs. One H200 completed 229 optimizer steps in 652.5 seconds of trainer time. Mean training loss was 0.1145. No development or frozen test raids were played with this checkpoint.
