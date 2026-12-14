# Fit an Inkling army draft into Halo SFT

Run these commands from the repository root. The first two steps use CPU only. Choose the same mounted data path that the eventual GPU worker can read.

1. Generate demonstrations and held-out scores.

   ```sh
   DATA="$PWD/outputs/strategic-v2/learning"
   python -m competition.raidbench.strategy_learning --seeds 0 1 2 3 --out "$DATA"
   ```

   Only train-family scouts with one highest-scoring scripted army become SFT examples. The answer is the entire winning draft. Dev and test families stay out of the JSONL. This small export is a pipeline check. It cannot establish that the model learned a strategy. Expand the map families, seeds and candidate armies before interpreting a held-out improvement.

2. Audit the complete examples and generate the local training config.

   ```sh
   python -m competition.raidbench.strategy_training "$DATA/train-sft.jsonl" \
     --out "$DATA/inkling-lora.yaml" --report "$DATA/token-audit.json"
   ```

   Use Halo's Transformers 5.24 environment. For a standalone CPU check, install `transformers==5.24.1`, `jinja2` and `pyyaml`. The checker downloads only four public tokenizer files from a [pinned Inkling release](https://huggingface.co/thinkingmachines/Inkling-2-Mini/tree/fcd43a4241eb71e9f56f5f4d4bb125438cc613d9). Pass `--tokenizer-dir DIR` to use the same files offline. It checks the file hashes, renders the published chat template without truncation, decodes each complete assistant JSON payload and checks both closing tokens. The report records each row length and the SHA-256 of the exact input.

   The four-seed export verified on December 7, 2026 contained 12 complete drafts at 7,357–7,424 tokens including the turn markers. Each JSON answer was 100–111 tokens. The longest example fit exactly in the generated 7,424-token window. The input SHA-256 starts with `bd375692fcf7`. Later rules or prompts can change those counts.

   The config points `dataset` at the **absolute JSONL filename in a one-item YAML list** and uses `conversation_field: messages`. Halo's [source loader](../../halo/data/sources/loading.py) dispatches this file to the Hugging Face JSON builder. Evaluation inside SFT is disabled because Halo's [fallback test split](../../halo/data/sources/corpus.py) reuses training rows. Evaluate trained and base weights on identical held-out raids instead.

   The default ceiling is 8,192 tokens. The checker fits `max_length` to the longest complete row, rounded up to a multiple of 256 within that ceiling. If one token would be cut, it reports the failure and leaves the config untouched. Regenerate after changing the scout, answer or game rules. Do not launch a stale config after a failed check.

3. On a GPU worker with Halo installed, run the checked config when ready.

   ```sh
   CUDA_VISIBLE_DEVICES=0 PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True \
     python scripts/training/sft.py "$DATA/inkling-lora.yaml"
   ```

   Re-run step 2 on the worker if its dataset path changed. The config inherits Halo's [one-GPU attention LoRA recipe](../../examples/sft/inkling2/inkling2-mini-1gpu-lora.yaml) and uses one epoch, batch size one and loss on the final assistant turn. The upstream measurements on an H200 capped at 94 GiB reached 81.48 GiB allocated at 7,326 tokens and ran out of memory around 12,800. Different hardware and workloads need their own memory check. Only pass a higher `--ceiling` after budgeting for the longer sequences. Generating the config does not train a checkpoint.
