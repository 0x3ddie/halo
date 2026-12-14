# Inkling entry GRPO pilot

Base Inkling and checkpoint 142 each start one independent, rank-16 attention LoRA run. The warm branch updates an in-memory copy of 142 and saves to a new directory. The original adapter SHA-256 remains 25e89f5ff61b1a39b981369a165d20927920e98ea3dae10d960eeb35887b76e4.

## Protocol

Generate 48 train-only synthetic layouts (3100000–3100047) across paired rooms, central keep and broken lanes. Rotate and reflect before swapping the Town Hall with the farthest army camp. Simulate all four entries on both maps with the fixed army and seeds 501, 502 and 503, including newly simulated transformed coordinates. Average stars plus destruction percentage divided by 1000. Rank pairs by the minimum total reward lost if one side has to cover both maps. Select the highest 18 and lowest six. This is training selection only, with no access to dev rewards.

Each branch makes 24 optimizer updates on the same shuffled pairs. Generate a constrained greedy six-field scout prefix, then sample 32 actions per layout from the current four-way distribution. Only the sampled final side contributes to the policy gradient. The reward is a deterministic lookup from the training simulations. The single forward per layout shares logits across draws. Halo group-relative advantages use a standard deviation floor of 0.1. One on-policy update per pair means the ratio is one at gradient evaluation and clipping is inactive. No KL penalty. AdamW learning rate 0.00002, global norm clip 1. This custom synchronous runner uses Halo's model patches, relative attention and advantage function in the pinned Halo image. It does not use the unsupported Mini adapter sync server or the White Circle Events scorer.

## Reproduction

Run from the private checkout root with Python, Modal 1.7.0, a configured Modal account and the pinned model and original adapter in the volume named in suite_modal.py. The GPU commands cost money. The fresh adapter paths and digests are recorded in the output training logs. The run directory must be new. Torch kernels can vary with hardware.

```sh
export PYTHONPATH=.:competition/raidbench/site/scripts
S=competition/raidbench/site/scripts
OUT=$(mktemp -d)
python "$S/grpo_data.py" "$OUT/train.jsonl"
python "$S/entry_grpo.py" "$OUT"
python "$S/grpo_eval.py" "$OUT"
for name in grpo sft-grpo; do
  python "$S/suite_score.py" "$OUT/$name-suite.json" "$name"
done
python "$S/grpo_report.py" "$OUT" --suite
```

## Interpretation

The paired test uses the same 12 development bases with four edits per base and the five model seeds in PAIRED_BASES.md. Average over the five simulator outcomes independently of the model sample. For uncertainty on the SFT plus GRPO minus SFT gain, average paired differences per board, then resample 12 boards with replacement 10,000 times using Python Random(222). Sorted means at indices 250 and 9749 give the approximate interval. The five repeated Town Hall cases are exploratory. Their ten fresh simulator seeds use the same model decisions.

The separate capability suite keeps its original prompts, including the original scout prompt without walls. Base and SFT scores are reused from the frozen runs. Compare across models within a task. Comparing absolute stars across tasks mixes different decisions and controllers. This pilot has one training run per initialization, a single synthetic development family and no held-out results.
