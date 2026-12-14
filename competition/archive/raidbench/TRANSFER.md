# Better raids, or better map reading?

**Team lead** @vishruthb

An attacker in Clash of Clans chooses an army before seeing how the fighting unfolds. After deployment, troops pick their own targets. A good army can therefore hide a bad plan. ClashBench tests the two separately with a deterministic simulator, a complete action log and a control that moves a plan to the wrong map.

## The main result

On 16 previously unused player-built Town Hall 19 layouts, base Inkling averaged 0.354 stars and 33.31% destruction. Checkpoint 142 averaged 1.229 stars and 56.12% destruction. All 96 raids were legal. The gain was 0.875 stars per raid, with a paired 95% bootstrap interval of 0.604 to 1.146. The model had trained entirely on synthetic layouts.

| Simulator and decoding seed | Base stars | SFT stars | Base destruction | SFT destruction |
| --- | ---: | ---: | ---: | ---: |
| 17 | 0.2500 | 1.1875 | 32.73% | 55.93% |
| 29 | 0.3125 | 1.2500 | 29.83% | 55.48% |
| 53 | 0.5000 | 1.2500 | 37.37% | 56.96% |

To isolate the opening plan, we disabled reactive decisions and replayed each draft and plan on its own base and on the next base in a fixed cyclic permutation. The base model got 0.333 stars in both conditions. SFT scored 1.250 versus 0.979. Its advantage of 0.271 stars has a 95% interval of −0.021 to 0.563. The evidence supports better raids. We still cannot confidently attribute that improvement to reading the correct map.

We averaged matched differences across three seeds within each layout, then resampled 16 layouts with replacement 10,000 times using Python Random(222). Each interval describes layout uncertainty for fixed weights. It omits training-run variation. The second control reuses decisions, so a layout contributes to two pairings. Its interval is descriptive.

## Method

The base is thinkingmachines/Inkling-2-Mini at revision fcd43a4241eb71e9f56f5f4d4bb125438cc613d9. Halo trained a rank-16 attention LoRA with 7,716,864 parameters on one H200. Training used one epoch, seed 42, cosine decay from a peak of 0.00005 and four accumulated microbatches per update. Only assistant completions contributed to loss. The 566 demonstrations cover 192 synthetic layouts. The teacher searched seven air armies and proposed deployment schedules. See [the generator and training protocol](ARMY_SFT.md).

At inference the model gets structured building and wall coordinates, public stats and a legal action grammar. It generates two troop types, counts, donations, heroes, pets, siege and spell packs, then seven deployment groups, timing and nine spell targets. It can revise individual casts from live observations. The grammar masks illegal choices for every model. Legality here tests the complete system. It cannot establish that a model learned the game rules without assistance. The simulator awards stars for destroying the Town Hall, half the buildings and all buildings.

We screened publicly shared [Goofy Goblins layouts](https://goofygoblins.gg/) and verified two encodings of each accepted placement list. Each has 500 placements including 350 walls. We joined layouts by credited handle or at least 280 common wall tiles after aligning bounding boxes over all rotations and reflections. We excluded components connected to the earlier 12 published diagnostics, discarded anonymous representatives and retained one layout per group. Sorting the representatives by SHA-256 of their slug yielded 16 evaluation layouts, 12 development layouts and 80 training layouts. The original 40 reserved bases remain untouched. We cannot detect copying under another handle with sufficiently different walls.

These are player creations, with no verified competitive ranking. Upgrade levels are assumed at simulator maximum. Some modes are standardized. Movement, abilities, spell effects and combat differ from Supercell’s game. These scores describe offline simulations. No game account or game install was used.

## Does more training data help?

We compared 20 training layouts shown four times with 80 shown once. Both runs started from the same base model. Each had 160 examples, 40 optimizer updates, 8,160 supervised tokens and 991,416 masked prompt tokens. Changing the number of distinct training layouts changed stars by −0.042, with a paired interval from −0.188 to +0.083. There is no clear benefit or harm at this budget.

| Training | Stars | Destruction | Exact match to dominant teacher draft |
| --- | ---: | ---: | ---: |
| Base Inkling | 0.354 | 33.31% | 0/48 |
| 20 layouts, 40 steps | 0.375 | 33.12% | 0/48 |
| 80 layouts, 40 steps | 0.333 | 33.14% | 0/48 |
| 192 synthetic layouts, 142 steps | 1.229 | 56.12% | 20/48 |

The exact match requires all 15 fields, including hero and pet ordering. A looser measure tells the same story. Base, 20-layout, 80-layout and 142-step policies included electro dragons in 5, 4, 6 and 39 of 48 armies respectively. The teacher recommended them on 95% of both new datasets. Neither short run reliably copied the teacher. The longer run differs in data source, number of demonstrations, teacher and step count. We cannot identify the effect of training duration from this comparison.

Only 68 of 2,880 training candidate raids and one of 576 evaluation candidate raids earned three stars. The evaluation count includes 12 candidates, 16 layouts and three simulator seeds. The best fixed choice averaged 1.708 stars and choosing the best strategy separately per layout in hindsight averaged 1.958. This bounds the menu under these seeds. The unrestricted simulator may admit much stronger strategies. Checkpoint 142 earned three stars once in 48 full raids, on [Base 1](https://goofygoblins.gg/base/Hy5ZW33KyE) with seed 29 at second 131.

## What does RL change?

We restricted the action to a choice of three air armies and four entry directions. A common script handles the rest, including spell targeting. The table reports the greedy decision on each layout, averaged over three simulator seeds. These scores belong to a different task from autonomous raids.

| Policy | Stars | Destruction | Stars when given other maps’ choices |
| --- | ---: | ---: | ---: |
| Base | 0.98 | 54.5% | 0.93 |
| GRPO | 1.00 | 54.3% | 0.96 |
| PPO | 0.94 | 53.7% | 0.94 |
| SFT | 1.56 | 63.8% | 1.55 |
| SFT + GRPO | 1.60 | 65.6% | 1.68 |
| SFT + PPO | 1.56 | 64.9% | 1.66 |
| Fixed electro dragons from east, selected on training | 1.71 | 69.6% | 1.71 |
| Best per map after seeing the results | 1.96 | 74.2% | — |

Each pair of RL runs starts from identical weights. The warm start is a separate 20-update menu SFT adapter. For each training map the policy samples 32 choices from its current probabilities. A CPU table supplies the three-seed mean of stars plus destruction percentage divided by 1,000. Only sampled returns enter the RL loss. All 80 maps appear once in batches of four. Two updates reuse each batch with frozen old probabilities, a 0.8–1.2 ratio clip, a 0.02 penalty on KL from the old policy to the current policy, and a 0.005 entropy bonus. Each optimizer starts fresh.

GRPO uses Halo’s group-relative advantages with a 0.1 standard-deviation floor. PPO uses an independent value network on the pre-action logits, trained on sampled mean returns. With a one-step episode there is no temporal credit assignment. PPO’s critic must learn a baseline that GRPO can estimate directly from the other attempts. Neither experiment tests PPO on a long sequence of deployments.

Warm GRPO gained 0.042 stars over SFT, with an interval of −0.146 to 0.229. Warm PPO tied SFT, with an interval of −0.313 to 0.250. On the second update, 48% and 51% of ratios respectively fell outside the clip range on average. The cold runs exceeded 63%. Smaller updates deserve a fresh experiment on development data. We did not adjust them after scoring. Greedy selection favors frequent options, and fixed option numbering can bias a small model. The probability-weighted scores are also available in the results file.

Electro dragons won on 76 of 80 training layouts. On evaluation, SFT chose one entry on 15 of 16 bases. GRPO after SFT varied entry more often. Reassigning other maps’ choices to each base increased its mean by 0.078 stars. Higher policy diversity alone is a poor measure of adaptation.

## Platforms used

White Circle Halo provided the pinned training image, model patches, attention implementation, SFT trainer and group-relative advantage function. The custom synchronous RL loop uses PyTorch and PEFT. The White Circle Events scoring API was not used. Modal ran the H200 jobs and CPU simulation workers. The three-seed candidate table contains 3,888 simulations, of which 960 ran locally and 2,928 on Modal CPUs. The two new SFT controls each took about 6.4 minutes of trainer time, excluding startup. OpenRouter served six earlier base Inkling inference calls for a diagnostic. Those calls do not contribute to the headline score.

## Reproduction

From the repository root, use the Halo image `public.ecr.aws/whitecircle/halo@sha256:aaeab65bf047504335f83964f88e41575e0d7d4b7e3562392b68f297701425c5`. Supply the six files listed in [checksums.json](transfer/checksums.json) in the transfer directory or pass a Hugging Face dataset ID with --dataset. The eval command also accepts a local adapter or Hugging Face model ID and one or more new seeds. The training and evaluation commands require a GPU.

```sh
python -m competition.raidbench.reproduce check
python -m competition.raidbench.reproduce train
python -m competition.raidbench.reproduce eval --model thinkingmachines/Inkling-2-Mini --seed 17 29 53 --out base.json
python -m competition.raidbench.reproduce eval --model checkpoints/clashbench-142/checkpoint-142 --seed 17 29 53 --out tuned.json
```

To audit saved decisions without a GPU, run the following from the checkout root. The report combines results for every verified model present. It needs the CPU score tables, with no model download or external service.

```sh
D=competition/raidbench/transfer
python -m competition.raidbench.transfer_replay "$D" primary/base primary/sft 20/eval/transfer 80/eval/transfer
python -m competition.raidbench.transfer_report "$D" competition/raidbench/site/dist
python -m unittest competition.raidbench.test_transfer competition.raidbench.test_unified
```

[Source attribution and assumptions](ROSTER.md) cover unit statistics and [the layout importer](CENTRAL_CC.md) describes the conversion. Supercell owns Clash of Clans. This project is independent and unofficial. The private viewer uses local game art. The export excludes those files.

## Rebuilding the smaller experiments

Use a new working directory containing the three map packs and the frozen score tables. Recreate the initial seed-711 rollouts with transfer_data. The other two training seeds are 712 and 713. The supervised label maximizes mean stars across all three seeds, then mean destruction. Spell targets come from the seed-711 trajectory for that strategy. The first 20 maps are a fixed subset of the 80. The recommended army was electro dragons for 19 of 20 and 76 of 80 layouts, exactly 95% in each case. Expanding the dataset adds examples of where to enter without changing the dominant army. The supervised controls are trained from base weights, separately from checkpoint 142.

```sh
D=competition/raidbench/transfer
WORK=$(mktemp -d)
cp "$D"/*-maps.json "$D"/tables.jsonl "$WORK"/
python -m competition.raidbench.transfer_data "$WORK" score
python -m competition.raidbench.transfer_labels "$WORK"
for N in 20 80
do
    python -m competition.raidbench.strategy_training "$WORK/$N/train-sft.jsonl" --suite --report "$WORK/$N/token-audit.json" --out "$WORK/$N/train.yaml" --output-dir "$WORK/$N/adapter"
done
python -m competition.raidbench.menu_data "$WORK"
```

For a local GPU run, add seed 42 and data_seed 42 to each generated SFT config, then run the Halo trainer separately for each. For the original Modal runs, the launcher sets those seeds and validates all completion masks before training. The menu runner starts two billed workers and reuses each loaded model across algorithms. Both Modal commands require a populated private cache of the pinned model. The primary evaluation uses no private cache. The first 20- and 80-layout evaluations exceeded H200 memory when batching 24 long combat observations. Both were restarted from the saved weights with a 106,000 padded-token cap and retry-by-splitting. The 142 and base results predate this change. The random draw keys do not depend on batch size, but floating-point differences can change sampled decisions.

```sh
export PYTHONPATH=.:competition/raidbench/site/scripts
python -m competition.raidbench.modal_draft_train --data-dir "$WORK/20" --train
python -m competition.raidbench.modal_draft_train --data-dir "$WORK/80" --train
python -m competition.raidbench.menu_train "$WORK"
```

The menu arms share rollout and update counts within each initialization. SFT alone has fewer total updates than SFT followed by RL. This design cannot isolate RL from the effect of additional optimization steps. An equal-step continuation of SFT and multiple independent training seeds would help resolve small differences.

## Can a policy recover from a misplaced deployment?

The [DART paper](https://arxiv.org/abs/1703.09327) perturbs a supervisor during demonstration collection and adapts the noise to the learner’s errors. We tested a fixed one-slot disturbance in the simulator. This is a DART-inspired feasibility check. The disturbance distribution has not been calibrated against Inkling.

On each of 80 training layouts, we chose the highest-scoring army and entry from seeds 711–713. On fresh seed 714, the controller averaged 1.838 stars with clean placement. Moving the entry one slot left or right and keeping the original spells reduced that to 1.463. Retargeting from the live state brought the mean to 1.700. The change of +0.238 stars had a layout-bootstrap interval of +0.088 to +0.400. Retargeting recovered 63% of the lost stars on average and hurt six layouts.

A second experiment asked whether training on disturbances teaches a policy when to intervene. We fixed electro dragons from the east, generated the spell plan on seed 711 and scored on 714 for training and 715 for development. A five-parameter contextual bandit chooses between keeping the plan or handing all spells to the scripted controller. It sees the entry displacement and the difference between the scheduled and suggested first target. Each update uses 16 sampled returns with group-relative normalization. We matched four passes through 160 examples, either repeated clean examples or half clean and half shifted, across five optimizer seeds. No Inkling weights changed.

On 12 separate development layouts with both shift directions, adding disturbances changed stars from 1.833 to 1.875. The paired interval was −0.167 to +0.250. On unshifted development entries both scored 1.667. The mixed policy always handed off, exactly matching the always-retarget script. A useful next test would vary the timing and magnitude of mistakes and train on cases where the best decision changes between keeping and revising a spell. These pilots do not establish a benefit for model RL.

Reproduce on CPU with the local dataset pack. The runs use only the new training and development layouts.

```sh
python -m competition.raidbench.recovery competition/raidbench/transfer
python -m competition.raidbench.recovery_policy competition/raidbench/transfer
```
