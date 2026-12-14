# Train the army draft on Modal

From the private checkout, set `DATA` to the directory containing the final `train-sft.jsonl` and `token-audit.json`.

1. Verify the local plan. This checks the exact byte hash, row counts, full answer lengths and pinned model revision, and prints the worker’s training configuration. It requires Python and PyYAML. No Modal call or GPU allocation occurs.

   ```sh
   python3 -m competition.raidbench.modal_draft_train --data-dir "$DATA" --dry-run
   ```

2. When ready to spend compute credits, run the same command with `--train` in a Python 3.12 environment with the Modal SDK, PyYAML and account authentication. The serialized worker must match the image’s Python version. It uses a private, detached Modal app and prints a call ID. No OpenRouter or White Circle API key is needed.

   ```sh
   python3.12 -m competition.raidbench.modal_draft_train --data-dir "$DATA" --train
   ```

3. Find the adapter and audit records on the private `halo-inkling-raid-drafts` Modal volume under `runs/<run-id>/`. Each invocation gets a fresh directory. It contains the model config, Halo commit, dataset SHA, token audit, loss-mask audit, training log and adapter checkpoints. The launcher never publishes them. To list saved runs, use `modal volume ls halo-inkling-raid-drafts runs/`.

The worker uses one [Modal H200](https://modal.com/docs/guide/gpu), the `public.ecr.aws/whitecircle/halo:hopper-1.3.0` image pinned by its registry digest, and training sources archived from the committed private checkout. Only the train JSONL, audit, derived config and required training code are uploaded. Test seeds, evaluation boards and scores are excluded. The [one-GPU Inkling recipe](../../examples/sft/inkling2/inkling2-mini-1gpu-lora.yaml) measured 81.48 GiB peak allocation for 7,326-token rows on an H200 and 91.53 GiB for 9,843-token rows. Actual peak memory, training time and credit usage are unknown until the first job. The launcher caps the worker at six hours, one epoch, and one GPU with no automatic retry.

Before loading weights the worker reads the JSONL through Halo’s source loader, renders every row with its training processor, and applies its packed completion-only collator. It checks that each final draft and stop tokens receive the loss and that all preceding scout tokens are masked. A failed check stops the job with a log. The local tokenizer audit and dry run do not exercise CUDA; the full collator runs in the official worker environment. No automatic test split, in-training evaluation, tracking service or external publishing is enabled. Actual held-out evaluation is a separate run.
