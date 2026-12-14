# Paired development evaluation

This run evaluates army drafting on the 12 Split Keep development bases used during dataset preparation. Both models see the same public scout, use the same inference stack and draft with seeds 17, 29 and 53. A single deterministic controller deploys every legal army. The fixed air army runs once per board. Each illegal final draft scores zero stars and zero destruction and has no replay. A serving failure interrupts evaluation.

From the repository root, set `DATA` to the generated training dataset directory and `OUT` to a new output directory outside the checkout. Use the saved Modal volume containing the pinned base model and checkpoint 229. Use Python 3.12 and the Modal client on the host to launch the GPU worker. The first command checks the original 12 geometry hashes and scout prefixes before writing a development-only bundle.

```sh
EVAL=competition/raidbench/experiments/draft-v1/dev_eval
python3 "$EVAL/prepare.py" "$PWD" "$DATA" "$OUT/bundle"
python3.12 "$EVAL/inference/modal_dev.py" --bundle "$OUT/bundle" --out "$OUT"
```

The second command prints the plan locally. Add `--launch` to run inference on one billed H200. Every completed response round is saved privately in the volume. A retry with identical code, bundle, and batch size can reuse those responses.

The base arm disables the trained attention adapter on the same model used by the tuned arm. Both apply the checkpoint tokenizer, native thinking and text channels, a generic JSON-object grammar on the text channel, temperature 0.2, top-p 1 and a 4,096-token completion limit. The grammar allows arbitrary keys and values. The shared validator handles inspections and corrections and checks the final army. Initial prompts, grammar, limits and seeds are identical across model arms. This native Transformers and PEFT sampler implements the published decoding settings. Bit-for-bit agreement with another serving engine is untested.

No frozen-test scout, map, label or score is sent to the worker.

## Score the raids and open the replays

After the inference step downloads `drafts.json`, run the following from the same working directory. The simulation and replay verification run on CPU. No additional model sampling occurs.

```sh
RAIDBENCH_REPO="$PWD" RAIDBENCH_DATASET_DIR="$DATA" RAIDBENCH_EVAL_DIR="$OUT" \
    python3 "$EVAL/build_replays.py"
python3 "$EVAL/audit_scores.py" "$OUT"
```

Open `$OUT/index.html` to compare the results by base, or unzip `$OUT/dev-raid-replays.zip` and open its index offline. Repeated samples that choose exactly the same army on the same board link to the same verified battle. Rejected drafts have an error entry in the gallery.
