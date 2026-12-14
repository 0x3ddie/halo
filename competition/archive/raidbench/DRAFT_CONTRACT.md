# Inkling army drafts

Training and draft evaluation use `raidbench-draft-dict-v1`. The two public scouting messages come from `draft_contract.draft_messages`. The final assistant message is one JSON dictionary with exactly these keys:

```json
{"army":{"dragon":1},"cc_spells":{},"cc_troops":{},"heroes":{},"siege":null,"spells":{},"squads":{}}
```

Count fields map each unit, squad or spell name to a positive integer. Heroes map a hero name to a distinct pet name or null. Training calls `assistant_message` to validate the complete loadout and serialize with sorted keys and no extra whitespace. Inference calls `parse_draft`, which accepts different key order or whitespace and rejects duplicate keys, arrays of picks, missing fields and illegal quantities. An inspection is a separate JSON message with `type`, `group` and `id`.

On inference, `run_draft(obs, send)` calls `send(messages)` and accepts plain assistant JSON text or an already-decoded object. The first two messages are byte-identical to the SFT prefix for that scout. The model may inspect six stat cards and gets at most two validator corrections. No fallback army is substituted. A transport or serving error interrupts the run and never counts as a failed draft.

## Paired evaluation

Serve the exact base weights and the tuned adapter on the same OpenAI-compatible chat-completions endpoint under different model IDs. Pin their revisions in your run record. Inference needs context for a scout, possible stat lookups, validation feedback and up to 4,096 generated tokens, beyond the SFT window. Verify this on development boards before using the frozen test split.

```bash
python3 -m competition.raidbench.draft_evaluate \
  --endpoint http://127.0.0.1:8000/v1 --base-model inkling-base --tuned-model inkling-lora \
  --split dev --dev-seeds 900000 --out /tmp/raid-draft-dev
```

Both arms get identical public prompts and correction rules. Three decoding seeds are fixed in the [manifest](experiments/draft-v1/manifest.json). Each accepted draft and the fixed-air comparator use the same deterministic deployment controller and battle seed. `run.json` records the run setup. Per-board outputs record accepted drafts, rejected attempts, spell usage and outcomes. `summary.json` reports paired changes in stars and destruction, invalid-draft rates and board-level stratified bootstrap intervals. Resume an interrupted evaluation with the same arguments, weights and directory. A board interrupted before all arms finished will be recomputed. No label exporter reads evaluation output.

For a final measurement, explicitly pass `--split frozen` with a new output directory after checkpoint and decoding choices are settled. Development is the default. The published demo recordings predate this contract, so they are excluded from the aligned evaluation.
