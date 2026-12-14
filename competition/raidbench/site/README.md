# ClashBench

Scout a simulated village, pick an entry side and compare your decision with a measured raid. The site runs from the checked-in static files and requires no API key or GPU.

## Run locally

From this directory, run the following command and open [the home page](http://127.0.0.1:8000/).

```sh
python3 -m http.server 8000 --bind 127.0.0.1 --directory dist
```

## What you can try

1. **Scout** shows a public board and a fixed dragon army. Commit an entry before the four measured outcomes appear. The 12-base scorecard stays in your browser and can be exported as JSONL.
2. **Raid lab** lets you choose an opening on Base 02 or 03. Inspect the battlefield at seven seconds and target the next Freeze. Each of the 12 selectable continuations was run in the simulator with the same controller. A separate rerun of the original choice on each opening matched its reference score.
3. **Replays** synchronizes four original development raid recordings. Troop and building positions, health and scores come from the recorded simulation frames. The village artwork and board symbols are illustrations.
4. **Results** separates model drafting, fixed entry choices and fixed army experiments. Invalid drafts count as zero. Those slots have no played raid. Download a CSV to inspect the underlying records.
5. **Method** describes the rules and provides a standalone evaluation kit with blind prompts, a scorer and a shuffled-map control. Only send each row’s messages to a model. The kit itself includes outcomes for local grading.

## Evidence and scope

The 12 synthetic Split Keep development layouts are the complete set used here. The 40 held-out layouts are excluded. Scores measure the RaidBench simulator. These recordings do not demonstrate live-game performance. No new model inference is needed to serve the site.

## Verify and regenerate

Run `python3 scripts/metrics_test.py` from this directory to test the packaged evaluator, including invalid responses and the wrong-map comparison. To regenerate against the original development artifacts, set `OUTPUTS` to their parent directory and `REPO` to the Halo checkout.

```sh
python3 scripts/metrics_build.py "$OUTPUTS"
python3 scripts/scout-data.py "$OUTPUTS/raidbench-calibration-v1"
python3 scripts/replay_data.py "$OUTPUTS/raidbench-calibration-v1/entry-probe"
python3 scripts/tactics_data.py "$REPO" "$OUTPUTS/raidbench-calibration-v1"
```

The viewer uses the supplied ClashBench design kit and original SVG illustrations. The locally served Inter font license is included in `dist/fonts`. ClashBench is independent of Supercell.

## Paired legal choices

Run `python3 scripts/score_choices.py` to reproduce the two new tables from the saved four-letter logits and the original army and entry CSVs. Each of 12 development maps has one decision per model per task. The menu order rotates. Ties go to the first legal letter in ABCD or NESW order. No draft repair, fallback army, reasoning budget or additional attempts are used. A constant policy can win the army task, so these results alone cannot establish scouting ability.

To repeat inference on the private Modal volume with the pinned model and checkpoint 229, run the following command with a configured Modal account. It starts one billed H200 with a 900-second function timeout. Only the prompt messages are passed to the worker. The new output must be a fresh path.

```sh
uv run --python 3.12 --with modal==1.7.0 python scripts/legal_choices.py scripts/choice-kit /tmp/clashbench-new-choices.json
```

## Five paired trials

Run `python3 scripts/trials.py && python3 scripts/trial_page.py` to rebuild the sampled report from saved legal-token logits. Seeds 17, 29, 53, 71 and 97 sample from the four options at temperature 1.0. The same Gumbel draws are shared between models for each task, board and seed. This changes the decoding policy from the original greedy comparison. Score each board equally and treat the 12 boards as the independent units. The JSON includes the sample standard deviation of the five run means and the exact probability-weighted score. Each fixed strategy reuses a single outcome per map.

## Recommended next training experiment

1. Generate fresh training and validation layouts with no development or held-out overlap. Reject near-duplicates before running the simulator. Evaluate every entry with the same army and battle seed. Keep the full outcome matrix.
2. Start from base Inkling-2-Mini with Halo's one-GPU attention LoRA recipe on a Modal H200. Train on the winning compass letter, ranking stars first and destruction second. Exclude unresolved ties from hard labels and verify that each training row supervises the exact answer token used in evaluation. Balance winning sides in training and keep validation representative.
3. Compare against the untouched base, checkpoint 229 and every fixed side. Evaluate greedy and sampled scores separately. Compare correct scouts with shuffled scouts and inspect paired differences by board. Require meaningful gains over constant choices on fresh validation maps before moving to held-out evaluation.
4. If the supervised policy plateaus, pilot Halo offline GRPO with four legal completions grouped per scout. Use stars plus destruction percentage divided by 101 as the scalar reward so any additional star wins. Check that the training loss uses the intended legal answers, and compare to supervised learning under a matched compute budget. Mini lacks the adapter synchronization used by the Small environmental example.

The current army menu has zero headroom over always picking Electro Air. The entry task has room to improve destruction at equal stars. Include new training families where the best choice changes by layout. Keep the old benchmark for comparability.

## Checkpoint 239 entry control

Run `python3 scripts/entry_eval.py && python3 scripts/entry_page.py` to rebuild the paired scores and report. The saved logits came from a fresh base and checkpoint 239 run on the 12 development scouts. Run the existing Modal command with a new output path and append `--entry-239` for a billed repeat. No army-selection or test prompts are sent in this mode.

The benchmark kit’s seed-247 cycle assigns each target a different scout. We reindex the 12 measured distributions under this permutation. We use the same random draws for the original target and seed across models and conditions. Each model supplies 60 paired decisions. Reported differences use unrounded means. The 12 layouts and single permutation limit generalization.

## Five-task agent lab

Run `python3 -m competition.raidbench.unified_web` from the Halo repository root and open [Agent lab](http://127.0.0.1:8894/agents.html). Live practice uses a local Python simulator. The static edition offers the 60 scripted traces, results, and the standalone Python evaluator. It has no model API keys. To rebuild the data, run the reference evaluator from the repository root with `python3 -m competition.raidbench.unified_run --out /tmp/clashbench-reference`. Then run `python3 scripts/pack_suite.py "$REPO" /tmp/clashbench-reference` from the site directory.
