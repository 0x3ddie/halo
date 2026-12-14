
# Teaching Inkling-2-Mini to plan Clash of Clans attacks in a simulator built from the game's own tables

Team lead: @vishruthb

Other member: Eddie Chen, @0x3ddie.

Code: https://github.com/0x3ddie/halo, branch `submission` (https://github.com/0x3ddie/halo/tree/submission). The paths below are relative to its root.

## What we did and why

We post-trained [Inkling-2-Mini](https://huggingface.co/thinkingmachines/Inkling-2-Mini) with Halo to plan attacks in Clash of Clans at Town Hall 18. An attack is a planning problem with a hard budget: before the battle the attacker sees the enemy base and must choose an army, where and when each unit lands, and when each hero ability and spell fires. A strong plan depends on the base, and the result is easy to score: stars and destruction.

A real battle lasts up to three minutes and is played one at a time in the game: far too slow for search or training. So every number comes from the client's data tables (game version 18.600.7), behaviour the tables do not state is a named rule, and every battle, in training and in the eval, is played by ClashSim (its code lives under competition/cocsim/), a battle simulator we wrote in Rust from those tables. A search in ClashSim finds strong attacks on training bases; Halo fine-tunes Inkling on them; ClashSim scores the base model and ours on bases neither the search nor training saw. Real battles in the game (a private-server copy of the game client at the same version, 18.600.7; we do not name the server), attacking our own base by friendly challenge from one account, check the simulator and decide which searched armies the model is taught; they never train or score the model.

The model we submit is one LoRA adapter trained from the released Inkling-2-Mini on attacks that a search found in ClashSim 2561ce8, the build we corrected against real battles, with two searched armies: a Super Yeti army (`yeti`) and a Balloon and Dragon Rider army (`loondr`), each with the attacking Clan Castle left empty. A rule written down before it had any result chose it over our first model on the 15 dev bases: a mean reward of 216.8 of 400 against 180.5, a paired difference of +36.3 [-4.7, +79.5] that 15 bases do not establish, and 15 of 15 rule-clean answers against 9. The two models answered from different menus, so that comparison is of model and armies together (Results, Decisions and deviations).

On the 14 heldout bases (sampling seeds 0, 1 and 2, 42 answers a model, ClashSim 2561ce8, the same menu), the shipped model at temperature 0.05 scores a strict 0.414 of the 400-point maximum against 0.093 for base Inkling-2-Mini at 1.0, the eval's default: a paired difference of +0.320 [+0.248, +0.390], with 41 of its 42 answers rule-clean against 10 of 42. The whole gain is rule-following. Scored as played, with what can be played of a broken answer, the base model's answers attack about as well as ours: a repaired score of 0.440 against our 0.429 (-0.011 [-0.104, +0.073]), a mean reward of 176.0 against 171.5 of 400, and 1.159 stars against 1.119, each difference with an interval that includes 0 (Results).

Our first model, an earlier stage that does not ship, was taught a menu of three Ruin Witch armies. It scored a strict 0.539 of the 400-point maximum on the 14 heldout bases against 0.171 for base Inkling-2-Mini, each model at its better temperature (ours at 0.05, the base model at 1.0; sampling seeds 0, 1 and 2): a paired difference of +0.368 [+0.223, +0.511], with 36 of our 42 answers breaking no rule against 11 of 42. Those battles were played on ClashSim 5fbcbc8, which raised about three times the game's Ruin Knights and let the Ruin Witch attack. Re-graded on the fixed build, 2561ce8, the same saved answers score 0.348 against 0.099, and the difference falls to +0.248 [+0.147, +0.355], about a third less (Results). So we fixed the simulator against 16 recorded real battles, searched the army space again on the fixed build, played the new armies in the real game, and trained again from the base model on the two new armies that passed that check, which gave the model we submit (Simulator fidelity, The real-game check, Decisions and deviations).

## The task

**What the model sees.** One Town Hall 18 base as a scout sees it: the buildings visible before the battle, with no traps or hidden buildings, hero banners kept and Clan Castle troops removed. The system turn lists the loadouts of a menu (by id and contents), one example answer and the stats of every unit; the user turn gives the base's buildings and its 64 deploy spots.

**What it answers.** One JSON object, `{"loadout": ID, "actions": [...]}`, within 8,192 tokens, reasoning included. The loadout is one of the menu's armies, found by search (next sections); the model never writes an army. The actions are timed: troop, hero, siege machine and Clan Castle deploys at deploy spots, hero abilities, the siege machine's opening, and spell casts at points on the map.

**How it is played.** The answer plays the way the game takes taps. A deploy past the troops left is cut to them; a spell cast with none left is dropped, and so is an action at no deploy spot, with a unit the loadout lacks, past the battle's last tick, off the map or out of turn; actions play in time order. Each repair is counted by kind. An answer that is not one JSON object, names no loadout of the menu or keeps no action scores 0.

**How it is scored.** ClashSim plays the plan on the full base (traps included) at three battle seeds. The reward is 100 × stars + destruction percent, out of 400. The headline is the strict score, which follows the eval suite's protocol: an answer with any violation scores 0. Beside it the eval reports the repaired score, which plays what it can of a broken answer and takes nothing off, the share of legal answers (no violation at all), the share cut at the token cap, each violation kind, and which loadout the model picked on each base.

Repairing instead of refusing is deliberate. Our earliest version scored any rule violation 0, and most answers of the base model broke a rule ("What went wrong first", below). Repair gives training a graded signal; the judged score stays strict, so an answer that breaks a rule earns nothing there.

## ClashSim

ClashSim reads every stat (hit points, damage, speeds, ranges, housing, spell timings, hero equipment, pets) from the table export of the 18.600.7 client. Behaviour the tables do not state is a named rule in `competition/cocsim/sim/src/rules.rs`, so a measurement in the real game can settle it. It plays the attacking side (troops, heroes with equipment and abilities, pets, spells, siege machines, Clan Castle troops and summoned units) against defenses, traps, defending heroes and the Clan Castle.

- Speed: about 35 ms per battle on one core, and 493 battles per second on a 32-core Modal container, on the defending side (the team's status notes of December 11). We have not timed the shipped build, which plays the attacking side, the same way.
- Shipping: the Halo image has no Rust toolchain, so the eval loads a prebuilt Linux library, `competition/cocsim/lib/libcocsim.so`. The submission ships the build of ClashSim 2561ce8, 5fbcbc8 with the Ruin Witch and Air Troop Launcher fixes (Simulator fidelity), built with rustc 1.88.0 in manylinux2014 (glibc 2.17); its build record and sha256 sums are beside it (`competition/cocsim/lib/README.md`). Every number for the shipped model, from its teacher to its eval, comes from this build. The earlier library, 8f5277f, matched the Linux command line and a Mac build on 394 check battles and gave the same results again loaded inside Halo's `hopper-1.3.1` image, 0 differences each time; the simulator's own suite then passed 369 tests. Neither the 394-battle check nor the full test suite has been rerun on 2561ce8; the first engine fix it builds on, 154c608, passed the simulator's 412 tests (Simulator fidelity). The source in `competition/cocsim/sim` is still commit 600d2a7, the engine of that earlier build, and does not rebuild the shipped library.
- Known noise: summoned units are placed without the base's symmetry, so a teacher plan scores 3 to 6 points lower on average under the seven turned versions of a base. The eval's heldout set uses each base as published.

## Data

**Layouts.** 99 Town Hall 18 and 96 Town Hall 17 published layouts from [goofygoblins.gg](https://goofygoblins.gg), and 3 Town Hall 18 bases of our own, read in the game.

**Splits** (suite `th18-v2`):

| Set | Bases | Use |
| --- | --- | --- |
| train | 140 (69 TH18, 71 TH17), under all 8 symmetries | search, SFT rows, expert rounds |
| dev | 15 TH18 | model selection, training curves |
| heldout | 14 TH18 | the judged eval |
| heldout_sym | the same 14 under all 8 symmetries | robustness |
| shift | 23 TH17 designs built at TH18 levels | distribution shift |
| real | 3 of our own bases | the bases of the real-game raids, in `competition/cocsim/layouts/nulls_real` |

A training layout is dropped, with its near-copy group, when under any symmetry its buildings match an eval base's: a Jaccard of 0.6 or more on (type, x, y), or half of each base's non-wall buildings with a same-type building within 2 tiles in the other. Menus and SFT rows refuse any eval base: a menu whose search played one, an example answer on one, and a teacher record on one are all rejected.

The shipped model's training set has 1,736 rows: 217 teacher answers on 139 of the 140 training bases (the base of the prompt's example is left out), each under all 8 symmetries, of 6,782 to 7,542 tokens each. Our first model's had 3,120 rows: 390 teacher answers on 139 bases under all 8 symmetries, of 7,399 to 8,058 tokens.

## Finding the army: a searched menu, never a typed one

Our rule for this project: troop composition is searched, never typed in. No army list is written by hand in the teacher, the prompt, its example, the eval or the real raids. The search finds a menu of loadouts across the training bases, the model picks one for each base, and real raids field what the search found.

Why the army matters so much: the first teacher plan on each of the 140 training bases, from the earlier search with typed armies, scores 388.5 of 400 on average as found. Cut to one hero they score 106.1; without pets 269.2; without siege machine and Clan Castle 281.2; and cut to the shape of the armies our earliest version wrote (one hero, no pet, no siege or Clan Castle, four spell casts, drops at two spots) 38.4.

**The loadout search.** The planner described here (ClashSim's `discover` work) is in the builds both tournaments ran, 4e75e06 and 2561ce8; its source is not in this repository, whose `competition/cocsim/sim` holds the older 600d2a7. It searches the whole army with the plan: four troop-kind slots over the troops the export trains at Town Hall 18, with shares splitting the camp housing, plus heroes with equipment and pets, spells, a siege machine and Clan Castle troops and spells. Every candidate decodes to a legal, complete army by construction, and templates that steer the search name no unit.

**The army-discovery tournament.** Successive halving picks the menu. Proposals come from an open search of the whole army on each of the 140 training bases and from seeded random troop draws whose heroes, spells and siege machine the planner then searches; many draws also get a variant with another siege machine. After duplicates merge, stage 1 scores every candidate on 6 bases, stage 2 the best 60 (the best 10 of each family, ground, air and hybrid, then the best of the rest) on 12 bases at two search seeds, and the final stage the best 12 (at least 3 of each family). A candidate's score on a base is 0.5 × a search of how to use it + 0.25 × a plan with everything at one deploy spot + 0.25 × random plans. The menu keeps the best army of each cluster (family, siege machine, hero set) whose composite score is within 30 points of the best, at most 8. The menu file records the table export it was built on and the training bases its search played, and every scored run refuses a placeholder menu.

The first tournament (fast1, on ClashSim 4e75e06) started from 260 proposal searches: 140 open searches, 30 troop lists carried over from an earlier screen of 300 random armies, and 90 random draws. With siege variants added and duplicates merged they made 302 candidates; the final stage played its 12 on all 140 training bases. That is 5,192 searches, $49.71 of Modal CPU in 37 minutes. Its menu, tournament-fast1, holds gro1 (ground, Wall Wrecker), hyb1 (hybrid, Wall Wrecker) and hyb2 (hybrid, Air Troop Launcher), and all three carry Ruin Witches (6, 10 and 9). So did 62 of the 140 open proposals, all of the top 12 after stages 1 and 2, and 9 of the 12 finalists. The simulator it ran on raised about three times the game's Ruin Knights (Simulator fidelity), and the open search, whose population is seeded mostly with one-kind armies of every troop, settled on 13 Ruin Witches, as many as the camp holds, in 29 of its 140 searches (19 distinct armies).

**The re-search on the fixed simulator.** Once the Ruin Witch was fixed, the first menu could not be trusted, so we ran the tournament again on ClashSim 2561ce8 (run fixr1). We dropped the 30 screen lists, which had been ranked on a build with the Ruin Witch error, and ran a reduced schedule: the final stage played 40 of the training bases instead of 140. A local pilot had already shown what to expect: on the first engine fix (154c608, before the launcher change that 2561ce8 adds) the 22 candidate loadouts with Ruin Witches fell from a composite of 251.3 to 200.6 on the one base it searched, and from 239.6 to 164.7 in plays with no search over 6 bases, while the 14 without them held (209.5 and 209.4 with no search). The first menu's hyb2 fell the most, from 305.1 to 138.1.

In the re-search, 230 proposal searches (140 open, 90 draws) made 253 candidates in 71 clusters: 83 distinct open-search armies, 90 draws and 80 siege variants. The three stages ran 1,518, 1,440 and 480 tasks, for $20.48 of Modal CPU in 19 minutes. Ruin Witches all but vanished: they were in 2 of the 140 open proposals (62 before) and 10 of the 253 candidates (65 of 302 before), and in none of the top 12 after stage 1 or 2, none of the 12 finalists and none of the menu. The most common main troop of the 83 distinct open-search armies was now the Super Yeti (15), then the Dragon Rider (14) and the Electro Titan (13). Seven loadouts came within 30 points of the best, in the menu's order:

| Loadout | Kind | Camp troops | Siege machine | Heroes | Composite | Three-star share |
| --- | --- | --- | --- | --- | --- | --- |
| gro1 | ground | 10 Super Yeti, 1 Wall Breaker | Wall Wrecker | Archer Queen, Barbarian King, Dragon Duke, Grand Warden | 263.1 | 32% |
| air1 | air | 19 Balloon, 8 Rocket Balloon, 6 Dragon Rider, 1 Super Dragon, 1 Minion | Air Troop Launcher | Barbarian King, Dragon Duke, Grand Warden, Minion Prince | 261.3 | 56% |
| hyb1 | hybrid | 6 Electro Titan, 4 Lava Hound, 1 Electro Dragon, 1 Baby Dragon | Wall Wrecker | Archer Queen, Barbarian King, Grand Warden, Royal Champion | 252.0 | 44% |
| gro2 | ground | 10 Super Yeti, 1 Wall Breaker | Wall Wrecker | Archer Queen, Barbarian King, Grand Warden, Royal Champion | 259.9 | 31% |
| air2 | air | 10 Baby Dragon, 5 Electro Dragon, 2 Ice Hound, 1 Inferno Dragon, 1 Balloon, 1 Minion | Troop Launcher | Barbarian King, Dragon Duke, Grand Warden, Minion Prince | 256.0 | 40% |
| air3 | air | 14 Dragon Rider, 1 Minion | Air Troop Launcher | Archer Queen, Dragon Duke, Grand Warden, Minion Prince | 255.9 | 52% |
| hyb2 | hybrid | as hyb1 | Troop Launcher | Archer Queen, Barbarian King, Grand Warden, Royal Champion | 245.2 | 40% |

Each loadout also carries Clan Castle troops and spells. Composites are on the final stage's 40 bases and are not comparable with the first menu's, which were played on 140 bases with the error in place. The shipped model is taught two of the seven, with the attacking Clan Castle left empty: gro2 as `yeti` and air1 as `loondr`. Its prompt's menu, fixr1-gated, also lists air3 as `drider`, which we meant to teach and dropped after its real plays failed the gate; no training row teaches it (Decisions and deviations).

**The teacher.** For each training base at symmetry 0 and each loadout, the planner searches how to use the loadout (population 24, 24 iterations, 4 beliefs), its plan is moved to the base's 64 deploy spots and written as an answer, and a local refinement improves that answer. Every answer is replayed at the suite's battle seeds 0 to 2 and at held-out seeds 3 to 7, and each base keeps its best answer by mean at seeds 0 to 2, then by mean at seeds 3 to 7, plus up to two more close to it (DATASET_CARD.md has the rule). For the shipped model this pass ran on ClashSim 2561ce8 with the castle-empty `yeti`, `drider` and `loondr`: 420 of 420 tasks (140 bases × 3 loadouts), 326 records kept, each graded again through the eval's own scorer and equal to its recorded score (326 of 326), $8.67 of Modal CPU under a $20 cap. When `drider` was dropped, we ran the pass's own selection again on the same task results with `drider` left out: 219 records on all 140 bases (`yeti` 95, `loondr` 124), mean 397.4 of 400 at seeds 0 to 2 and 392.4 at seeds 3 to 7. 205 of them are records of the first selection; the other 14 are answers it had passed over. `drider` had been the best loadout on 55 bases; on 53 of them a `yeti` or `loondr` answer also scored 400, and on the other two the best left scored 296 and 292.3. For our first model the pass ran on ClashSim 5fbcbc8 with tournament-fast1: 420 tasks, 393 records (gro1 136, hyb1 126, hyb2 131), mean 400.0 of 400 at seeds 0 to 2 and 399.5 at seeds 3 to 7, $13.72 of Modal CPU. The repository's current teacher file predates the rule: its 347 records on the 140 training bases come from five armies typed into the planner script, and the SFT rows keep only records whose army is a loadout of the menu.

## Training

All training runs in Halo 1.3.1, on Modal.

1. **Warm start (SFT).** Halo LoRA SFT with rank 16 on the text tower's attention, one GPU at EP1, built from Halo's `examples/sft/inkling2/inkling2-mini-1gpu-lora.yaml` (recipe `competition/cocsim/recipes/sft-inkling2-mini.yaml`): learning rate 1e-4, cosine, 8 warm-up steps, 16 accumulation steps of one row, rows up to 11,264 tokens. A row is one training base under one symmetry, with the teacher's answer turned with the base, its loadout id, and as reasoning a tally of what the actions spend.
2. **Expert rounds.** Each round samples the current model on the training rows with Inkling 2's vLLM server and plays every answer in ClashSim. It keeps each row's best legal answers that scored above 0 as SFT rows in the model's own words, fine-tunes a fresh LoRA on the sampled model for one epoch with the same recipe on every row kept so far, and folds it in with Halo's streaming merge. A repaired answer is never kept: it would teach the violation it held. Rounds train on rows up to 18,368 tokens; one H200 step peaked at 136 GiB.
3. **No GRPO and no expert round in the final chain.** The shipped model has no offline GRPO round (recipe `competition/cocsim/recipes/offline-grpo-inkling2-mini.yaml`) and no expert round: it is one SFT pass from the release. Our first model was the warm start alone. Environmental GRPO (draft recipe `competition/cocsim/recipes/env-grpo-inkling2-mini.yaml`) has not run.

The shipped model is one adapter trained with that recipe from the released Inkling-2-Mini (commit fcd43a42), not from our first adapter (Decisions and deviations): 1,736 rows, of which Halo held out 35 as its test split and trained on 1,701, one epoch of 107 steps of 16 rows, data parallel on 4 H200s with 4 accumulation steps a GPU. Training took 1,299 s with a mean training loss of 0.2505, and the test loss went from 0.2635 at step 25 to 0.2084 at step 107. The adapter is the run's last checkpoint, checkpoint-107 (adapter sha256 50e8d3a25ef2), published at [eddie-c/inkling-2-mini-th18-attack-planner](https://huggingface.co/eddie-c/inkling-2-mini-th18-attack-planner), revision 3fa4dd0f77afe26a7e8c03beadc2d59a639baeb6. By its log the training container held its 4 H200s for about 27 minutes, from the start of training at 03:27 UTC on December 14 to the saved merge at 03:55 UTC: about 1.8 H200-hours. Modal's bill for it was not read.

Our first model, the earlier stage, was that warm start on 3,120 rows (390 teacher answers on 139 bases under 8 symmetries; Halo held out 63 as its test split and trained on 3,057), one epoch of 192 steps of 16 rows, data parallel on 4 H200s with 4 accumulation steps a GPU. Training took 2,503 s and its container 2.95 H200-hours; the test loss went from 0.2619 at step 25 to 0.1952 at step 192.

## Results

**The shipped model on heldout.** 14 bases, think mode, sampling seeds 0, 1 and 2 (42 answers a model), battle seeds 0 to 2, ClashSim 2561ce8, menu fixr1-gated for both models; ours at temperature 0.05, base Inkling-2-Mini at 1.0, the eval's default. Each interval is a 95% percentile bootstrap over bases (10,000 draws), and the paired difference matches rows by sampling seed and row, as `compare.py` computes it.

| | Base, T 1.0 | Ours, T 0.05 | Ours − base (paired, 95% CI) |
| --- | --- | --- | --- |
| strict score | 0.093 [0.046, 0.143] | 0.414 [0.341, 0.484] | +0.320 [+0.248, +0.390] |
| protocol score | 0.102 [0.057, 0.150] | 0.414 [0.341, 0.484] | +0.311 [+0.238, +0.384] |
| repaired (clamped) score | 0.440 [0.365, 0.505] | 0.429 [0.364, 0.491] | -0.011 [-0.104, +0.073] |
| mean reward, of 400 | 176.0 [146.1, 201.9] | 171.5 [145.6, 196.4] | -4.5 [-41.6, +29.4] |
| stars | 1.159 [0.897, 1.389] | 1.119 [0.889, 1.341] | -0.040 [-0.365, +0.270] |
| destruction % | 60.1 | 59.6 | -0.5 [-7.5, +6.2] |
| three-star share % | 0.0 | 0.0 | |
| rule-clean answers | 10 of 42 | 41 of 42 | +0.738 [+0.619, +0.857] (share) |
| cut at the token cap | 1 of 42 | 0 of 42 | |
| strict score by sampling seed 0, 1, 2 | 0.104, 0.066, 0.111 | 0.364, 0.481, 0.396 | |
| loadout picks | `yeti` 21, `loondr` 18, `drider` 2, none (cut) 1 | `yeti` 28, `loondr` 14 | |
| one-spot, tick-0 template answers | 0 of 42 | 38 of 42 | |

The whole gain is rule-following. The strict score gives an answer with any violation 0, and 32 of the base model's 42 answers were not rule-clean (31 broke a rule and one was cut at the token cap), against 1 of ours. Scored as played, with what can be played of a broken answer (the repaired score), the base model's answers attack about as well as ours: the repaired score, the mean reward, the stars and the destruction are level, and every one of those intervals includes 0. Base by base, our strict score is higher on all 14 bases; our repaired score is higher on 8 and lower on 6. The shift and real sets were not scored for the shipped model.

**The swap rule's selection eval.** Dev set, 15 bases, think mode, temperature 0.05, sampling seed 0, battle seeds 0 to 2, ClashSim 2561ce8. The shipped model answered from its menu, fixr1-gated; our first model's saved dev answers, from its menu, tournament-fast1, were re-graded on 2561ce8 with nothing sampled again.

| | Our first model, re-graded | Shipped model | Shipped − first (paired, 95% CI) |
| --- | --- | --- | --- |
| mean reward, of 400 | 180.5 | 216.8 | +36.3 [-4.7, +79.5] |
| strict score | 0.292 | 0.542 | |
| stars | 1.16 | 1.51 | |
| destruction % | 64.9 | 65.7 | |
| rule-clean answers | 9 of 15 | 15 of 15 | |
| loadout picks | hyb2 13, gro1 1, hyb1 1 | `yeti` 10 (mean reward 240.5), `loondr` 5 (169.4), `drider` 0 | |

The shipped model scored more than our first on 9 bases, the same on 1 (both 400) and less on 5. The interval of the difference includes 0: on 15 bases the gain is not established. The rule asked only that the difference be 0 or more and that the shipped model give no more than 2 fewer rule-clean answers (Decisions and deviations). The two models chose from different menus, our first among three Ruin Witch armies with Clan Castle troops, the shipped one among castle-empty armies, so the difference is of model and menu together.

**One template.** At temperature 0.05 the shipped model's answers are nearly one template. In 14 of its 15 dev answers it drops every unit at one deploy spot at tick 0 and casts every spell at tick 0 on one point, with the hero abilities on a trigger below 50% hit points; the spot and the cast point vary by base. The 15th, its lowest-scoring answer (40.0), spreads its deploys over 13 spots and its actions over time. On heldout, 38 of its 42 answers drop every unit at one spot at tick 0 and cast every spell at tick 0, 37 of them on one point; the base model wrote no such answer. The teacher plans it learned from are not: on average they use 5.01 drop spots and 6.5 drop ticks with `yeti`, and 7.91 drop spots and 12.9 drop ticks with `loondr`. Our reading: its reward comes from the army it picks and that template, not from timing fitted to each base.

**Temperature 1.0 instead.** Once we saw the template, at 04:56 UTC on December 14 and before any result of the shipped model at temperature 1.0 existed, we wrote down a check: the shipped model on the 15 dev bases at temperature 1.0, sampling seeds 0, 1 and 2 (45 answers), think mode, ClashSim 2561ce8, menu fixr1-gated, each base's reward the mean of its three answers. 1.0 would replace 0.05 in the judged command only if (1) its mean dev reward, paired by base, was at least the 216.8 of the 0.05 run and (2) its rule-clean rate was at least 13 of 15. It failed both: a mean reward of 179.9 against 216.8, a paired difference of -36.9 [-77.4, +3.6], and 21 of 45 answers rule-clean. So 0.05 stays. At 1.0 the plans do vary, with 6.3 drop spots, 10.0 drop ticks and 7.8 cast ticks per answer and no answer in the template, but they break rules more often and score lower.

**Our first model, an earlier stage.** The tables down to the re-grade are our first model's, scored on ClashSim 5fbcbc8 before we knew that build overrated Ruin Witches. The re-grade at the end of the section replays the same saved answers on the fixed build.

Every heldout and dev figure below comes from the eval's result files; the training-base figures in the last two paragraphs come from the team's logs. Base and ours answer the same rows with the same menu (tournament-fast1, sha256 3d5bf561cd19, digest ba6cce0d), ClashSim build (5fbcbc8, library sha256 caf05b75) and battle seeds (0, 1 and 2): one answer per base at each sampling seed, at most 8,192 new tokens, top_p 1.0, batches of up to 16 rows. Both models at temperature 1.0 and ours at 0.05 ran at sampling seeds 0, 1 and 2 (42 heldout answers a model); the base model at 0.05, plan mode and the dev set ran at sampling seed 0 only. The three-seed runs' seed-0 answers are those of the seed-0 runs. Ours is one LoRA adapter (rank 16, the text tower's attention) on Inkling-2-Mini at commit fcd43a4241eb71e9f56f5f4d4bb125438cc613d9 after one epoch of SFT: checkpoint-192, `adapter_model.safetensors` sha256 164db1dbc0df. Each model was sampled at temperature 1.0 and at 0.05; the sampler refuses temperature 0, so near-greedy is 0.05. Scores are shares of the 400-point maximum. Rows average within a base, bases weigh equally, and each interval is a 95% percentile bootstrap over bases (10,000 draws). A paired difference matches rows by sampling seed and row, as compare.py does; we pair runs sampled at different temperatures the same way, which `compare.py run` refuses and its `pair` step does.
Sampling seeds 1 and 2 of the base model at 0.05, of plan mode and of dev were not run; those stay seed-0 points.

Heldout set, 14 bases, think mode. The first three columns cover sampling seeds 0, 1 and 2; the base model at 0.05 covers sampling seed 0 only:

| | Base, T 1.0 | Ours, T 1.0 | Ours, T 0.05 | Base, T 0.05 |
| --- | --- | --- | --- | --- |
| sampling seeds (answers) | 0, 1, 2 (42) | 0, 1, 2 (42) | 0, 1, 2 (42) | 0 (14) |
| strict score | 0.171 [0.105, 0.238] | 0.166 [0.076, 0.274] | 0.539 [0.424, 0.653] | 0.000 [0.000, 0.000] |
| repaired (clamped) score | 0.426 [0.365, 0.491] | 0.545 [0.466, 0.630] | 0.617 [0.520, 0.708] | 0.238 [0.089, 0.401] |
| protocol score | 0.191 [0.126, 0.252] | 0.182 [0.083, 0.298] | 0.578 [0.476, 0.682] | 0.000 [0.000, 0.000] |
| stars | 1.127 [0.937, 1.333] | 1.476 [1.214, 1.746] | 1.698 [1.381, 2.000] | 0.643 [0.214, 1.143] |
| destruction % | 57.7 [51.0, 64.3] | 70.5 [62.5, 78.5] | 76.9 [68.8, 84.0] | 31.0 [12.4, 50.9] |
| three-star share % | 10.3 [3.2, 19.0] | 16.7 [4.8, 31.0] | 24.6 [11.9, 38.1] | 0.0 [0.0, 0.0] |
| rule-clean answers | 11 of 42 | 11 of 42 | 36 of 42 | 0 of 14 |
| cut at the token cap | 1 of 42 | 0 of 42 | 0 of 42 | 8 of 14 |
| loadout picks | hyb1 29, gro1 5, hyb2 2, none 6 (1 cut, 5 not JSON) | gro1 16, hyb2 15, hyb1 10, none (not JSON) 1 | hyb2 33, hyb1 9 | hyb1 6, none (cut) 8 |

Paired differences on the same 14 heldout bases, first minus second (95% CI), over the sampling seeds each row names:

| Pairing | sampling seeds | strict | repaired (clamped) | protocol |
| --- | --- | --- | --- | --- |
| ours at 0.05 − base at 1.0, each at its better temperature (the headline) | 0, 1, 2 | +0.368 [+0.223, +0.511] | +0.191 [+0.083, +0.298] | +0.387 [+0.262, +0.511] |
| ours − base, both at 1.0 | 0, 1, 2 | -0.006 [-0.119, +0.114] | +0.119 [+0.026, +0.214] | -0.009 [-0.128, +0.117] |
| ours − base, both at 0.05 | 0 | +0.519 [+0.343, +0.690] | +0.369 [+0.141, +0.580] | +0.563 [+0.406, +0.720] |
| ours at 0.05 − ours at 1.0 | 0, 1, 2 | +0.374 [+0.216, +0.518] | +0.071 [-0.044, +0.193] | +0.396 [+0.285, +0.517] |
| base at 0.05 − base at 1.0 | 0 | -0.223 [-0.435, -0.046] | -0.318 [-0.533, -0.109] | -0.223 [-0.435, -0.046] |

In stars, the same bootstrap gives +0.571 [+0.222, +0.929] for the headline pairing and +0.349 [+0.056, +0.651] for both at 1.0 (sampling seeds 0, 1 and 2). Part of the repaired-score gain in both pairings is that the base model at 1.0 wrote no playable plan in 6 of its 42 answers (5 not JSON, 1 cut at the token cap), and each of those scores 0; ours wrote a playable plan in all 42 at 0.05 and in 41 of 42 at 1.0.

Dev set, 15 bases, think mode, both models at 0.05, sampling seed 0 only: the run that chose the temperature.

| | Base | Ours | Ours − base (paired, 95% CI) |
| --- | --- | --- | --- |
| strict score | 0.054 [0.000, 0.163] | 0.380 [0.196, 0.572] | +0.326 [+0.082, +0.555] |
| repaired (clamped) score | 0.366 [0.206, 0.519] | 0.548 [0.394, 0.696] | +0.182 [-0.049, +0.406] |
| protocol score | 0.054 [0.000, 0.163] | 0.482 [0.295, 0.665] | +0.428 [+0.177, +0.654] |
| stars | 0.956 [0.533, 1.400] | 1.489 [1.000, 1.978] | |
| destruction % | 50.7 [30.7, 69.3] | 70.2 [57.1, 82.2] | |
| three-star share % | 2.2 [0.0, 6.7] | 15.6 [0.0, 35.6] | |
| rule-clean answers | 1 of 15 | 9 of 15 | |
| cut at the token cap | 5 of 15 | 0 of 15 | |
| loadout picks | hyb1 10, none (cut) 5 | hyb2 13, gro1 1, hyb1 1 | |

Plan mode (the answer with no reasoning), heldout, both models at 1.0, sampling seed 0 only. It scores below think mode at the same temperature on every score, for both models, whether think is taken at seed 0 or over seeds 0, 1 and 2. Think was the answer mode before any result and stays it.

| | Base | Ours | Ours − base (paired, 95% CI) |
| --- | --- | --- | --- |
| strict score | 0.048 [0.000, 0.144] | 0.000 [0.000, 0.000] | -0.048 [-0.144, +0.000] |
| repaired (clamped) score | 0.274 [0.151, 0.402] | 0.219 [0.096, 0.356] | -0.055 [-0.252, +0.156] |
| protocol score | 0.048 [0.000, 0.144] | 0.000 [0.000, 0.000] | -0.048 [-0.144, +0.000] |
| stars | 0.690 [0.333, 1.071] | 0.571 [0.214, 1.000] | |
| destruction % | 40.6 [24.5, 57.3] | 30.5 [14.0, 47.9] | |
| three-star share % | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | |
| rule-clean answers | 1 of 14 | 0 of 14 | |
| cut at the token cap | 1 of 14 | 1 of 14 | |
| not one JSON object | 3 of 14 | 6 of 14 | |
| loadout picks | hyb1 7, hyb2 3, none 4 | gro1 4, hyb1 2, hyb2 1, none 7 | |

These results show that training raised the repaired score at temperature 1.0 (sampling seeds 0, 1 and 2) and at 0.05 (sampling seed 0 only), and at 0.05 the share of answers that follow the rules (12 of 14 against 0 of 14, sampling seed 0 only). At the same temperature 1.0, over sampling seeds 0, 1 and 2, ours has the higher repaired score, +0.119 [+0.026, +0.214], and the same strict score, -0.006 [-0.119, +0.114], with 11 of 42 answers rule-clean for each model. From 1.0 to 0.05, on the same seeds, our model's strict score rises by +0.374 [+0.216, +0.518] and its rule-clean answers go from 11 to 36 of 42, while the same change breaks the base model (sampling seed 0 only): its repaired score changes by -0.318 [-0.533, -0.109], and 8 of its 14 answers run to the 8,192-token cap without a plan. Against the base model at its better temperature, with three sampling seeds a side, ours leads on all three scores: strict +0.368 [+0.223, +0.511], protocol +0.387 [+0.262, +0.511] and repaired +0.191 [+0.083, +0.298]. Both at 0.05 (sampling seed 0 only) the gap is larger (strict 0.519 against 0.000), but most of it is the base model breaking at near-greedy, so it is not our headline. Every heldout cell rests on 14 bases, one answer per base for each sampling seed it covers.

How far our first model's attacks are from its teacher's, as far as we measured it on 14 training bases and the saved answers (sampling seed 0): the centre of its troop entry spots is about as far from the teacher's as a random spot at temperature 1.0 and somewhat closer at 0.05 (15.5 spots apart on average at 1.0 and 13.1 at 0.05, against 16.0 for a random spot; 14 bases, no interval), and no answer reproduces a teacher action. On those bases the teacher scores 400 and our first model about 251 to 261. All three loadouts reach 400 after refinement on all 140 training bases, so the loadout labels carry no per-base signal; at 0.05 the model picks hyb2 in 33 of 42 heldout answers (sampling seeds 0, 1 and 2).

The setting was chosen in this order. Think was the default answer mode before any result. We ran and read the heldout evals in think and in plan mode at temperature 1.0 (sampling seed 0) first. We then tried temperature 0.05 with our model alone on 14 training bases (mean reward 261 against 251 at 1.0, and 13 of 14 answers rule-clean against 5 of 14), chose it on the dev set (sampling seed 0), where ours beat the base model on the strict score by +0.326 [+0.082, +0.555], and ran it on heldout for both models at sampling seed 0. Sampling seeds 1 and 2 of ours at both temperatures and of the base model at 1.0 ran after that choice; the base model at 0.05 has seed 0 only. The temperature was chosen on dev, but both models' heldout results at 1.0 (sampling seed 0) had been seen before the choice.

**Re-grading the first model on the fixed simulator.** The fix (Simulator fidelity) changes only battles with a Ruin Witch or an Air Troop Launcher, and every loadout of the first menu has Ruin Witches. We replayed the 126 saved heldout answers of the three-seed runs on ClashSim 2561ce8 at battle seeds 0, 1 and 2, sampling nothing again and keeping each answer's recorded legality. Replayed on 5fbcbc8 the same way, all 126 gave exactly their recorded reward. Heldout, think mode, sampling seeds 0, 1 and 2, the value on 5fbcbc8 and then on 2561ce8 with its 95% interval:

| | Base, T 1.0 | Ours, T 1.0 | Ours, T 0.05 |
| --- | --- | --- | --- |
| strict score | 0.171 → 0.099 [0.057, 0.143] | 0.166 → 0.106 [0.033, 0.194] | 0.539 → 0.348 [0.255, 0.442] |
| repaired (clamped) score | 0.426 → 0.267 [0.211, 0.322] | 0.545 → 0.353 [0.266, 0.447] | 0.617 → 0.385 [0.302, 0.467] |
| stars | 1.127 → 0.651 [0.460, 0.849] | 1.476 → 0.873 [0.587, 1.190] | 1.698 → 0.968 [0.675, 1.262] |
| destruction % | 57.7 → 41.7 [37.3, 45.6] | 70.5 → 54.0 [46.9, 61.5] | 76.9 → 57.2 [51.4, 63.0] |

Paired differences on 2561ce8, first minus second (95% CI), with the value on 5fbcbc8 in parentheses:

| Pairing | strict | repaired (clamped) | stars |
| --- | --- | --- | --- |
| ours at 0.05 − base at 1.0 (the headline pairing) | +0.248 [+0.147, +0.355] (was +0.368) | +0.118 [+0.018, +0.222] (was +0.191) | +0.317 [-0.024, +0.683] (was +0.571) |
| ours − base, both at 1.0 | +0.006 [-0.080, +0.104] (was -0.006) | +0.086 [-0.012, +0.191] (was +0.119) | +0.222 [-0.103, +0.571] (was +0.349) |
| ours at 0.05 − ours at 1.0 | +0.242 [+0.106, +0.370] (was +0.374) | +0.032 [-0.092, +0.153] (was +0.071) | +0.095 [-0.349, +0.532] (was +0.222) |

The error inflated every score, ours at 0.05 most: our strict score at 0.05 was 0.191 too high, about 35% of what the eval reported, and the base model's at 1.0 was 0.072 too high. On the fixed build our lead over the base model at its better temperature is a third smaller and its interval still excludes 0, and near-greedy decoding still raises our strict score. At the same temperature 1.0 the repaired lead shrinks to +0.086 and its interval now includes 0, as do the intervals in stars. On the 15 dev bases (both models at 0.05, sampling seed 0) the re-grade gives ours a strict 0.292 against 0.037 (+0.256 [+0.073, +0.441]) and a mean reward of 180.5 against 122.7 of 400; those are the first model's figures in the swap rule (Decisions and deviations).

There is no dev curve to show: neither the shipped model nor our first has an expert round.

## Simulator fidelity

The simulator is checked against the game itself. Our runner, attacking our own base by friendly challenge from one account, plays a ClashSim plan in the game (a private-server copy of the game client at the same version, 18.600.7; we do not name the server), tapping each action at its game tick, and records the plan as executed (unit, tile and tick), not as intended, so ClashSim replays exactly what the game played. Four short clips of these battles, with the account and clan names blurred, are on the project website.

- The runner lands units where planned: median distance from the planned point 0.03 to 0.10 tile per battle, 0.41 tile at worst. The result it records equalled the result screen in every battle checked (four, from 36% and 0 stars to 100% and 3 stars).
- Eleven test plans (not model plans) replayed in ClashSim's shipped build from their executed form: the destruction differs by 7.1 points on average, stars agree in 7 of 11 battles, and the Town Hall result in 8 of 11.

**Probe battles.** Battles that each test a few mechanics (ground troops against walls, pathing, traps, hero abilities, defending heroes, the Clan Castle) found gaps, and each became a change to ClashSim or to the runner:

| What the game showed | Change | Where it stands |
| --- | --- | --- |
| A battle lasts 11,250 ticks of 16 ms after it starts (a battle with no drop ended at tick 13,125 = 1,875 of scouting + 11,250); ClashSim played 10,800 ticks at 60 a second | ClashSim [C] 9f45ebd: 16 ms ticks everywhere, 11,250-tick battles | in 5fbcbc8 and 2561ce8 |
| A hero whose ability button was never pressed falls without using it; ClashSim fired it at the fall | ClashSim [C] 1587a80: player abilities no longer start as a hero falls. One probe base: 39% → 30% (game: 30%); over 13 replayed battles the mean destruction error went from 6.69 to 6.00 points | in 5fbcbc8 and 2561ce8 |
| Defending heroes are often below top level (one defending King had 1,556 hit points); ClashSim played every defender at top level | ClashSim [C] d0b6331: a layout from the runner carries the defenders' levels, equipment and Clan Castle contents. Training and eval layouts carry no such record and play as before | in 5fbcbc8 and 2561ce8 |
| A sleeping Clan Castle keeps its troops in | runner: the layout gives the castle troops only when it is awake; with that, the two probes on such bases match ClashSim's destruction exactly (11% and 17%) | runner |
| Under load the runner's taps land up to 96 ticks late in large batches, and a median 0.03 to 0.10 tile from the planned point | ClashSim [C] 05e8901: score a plan under K jittered copies, each action delayed by the runner's measured lateness and moved within a 0.2-tile disc | ClashSim branch, not in 2561ce8 |
| Wall Breakers pick other walls than ClashSim's: they choose a wall by the building behind it, not the nearest wall piece | ClashSim [C] 5f23229 and 527fe59: a Wall Breaker heads for the nearest building it reaches more cheaply by breaking walls than by walking round, and hits the wall piece facing that building. Walls destroyed in common with the game rose in four of five ground probes (from 2 to 12 of 16 in one) | in 5fbcbc8 and 2561ce8 |

The build our first model was trained and scored on, ClashSim 5fbcbc8, holds all of these but the jitter. The build of the final training and eval, 2561ce8, is 5fbcbc8 with two more changes, to the Ruin Witch and the Air Troop Launcher, which the battles below found.

**Sixteen battles with our first menu.** The runner played 16 battles on our base with the first menu's armies. Three were plain drops, the camp troops released at four points along one edge and the heroes and siege machine between them, with no searched plan; thirteen were the first model's answers for that base, one of them played eight times (The real-game check lists each). Replayed from their executed plans at battle seeds 0 to 2 on 5fbcbc8, they missed the game's destruction by 21.4 points on average, and every miss over 15 points was too high: three battles that ended in the game at 39%, 46% and 64% came out at 100% and 3 stars. The stars matched in 26 of 48 replays.

**The Ruin Witch.** Every loadout of that menu carried Ruin Witches, and 5fbcbc8 got them wrong. We read what the game does from 190 Ruin Knights and 96 Ruin Witches in the first 12 of those battles, keeping the last four (fc16 to fc19) back to check the result. A Ruin Witch never deals damage, and stands where she is until a building that is not a wall is destroyed. She then walks to the nearest unused rubble she can reach without crossing a wall and keeps to it until it is used up. Once she has stood within 0.3 tiles of its edge for 4 seconds, one Ruin Knight rises on it, and she holds 4 seconds more. Each rubble yields one knight, and witches that chose the same rubble share it. The shipped build let her attack, and each summon took the nearest unused rubble anywhere on the field without her walking there, so it raised about three times the game's knights: in one battle 49 against the game's 13 (battle seed 0), where the fixed build raises 15. A stand-in that cut each witch's lifetime knights in the table export from 10 to 2 brought the error down to 8.4 points, but only by killing the witches about 3,000 ticks early; the fix is in the engine, and the table export is unchanged.

**The Air Troop Launcher.** In one of those battles the game's launcher brought its barrels' Minions at battle ticks 382, 888 and 1,382; 5fbcbc8 brought them at 1,130, 1,873 and 2,373, because when its target fell during a shot's windup it chose a new target and started the shot again. Now, once a shot's windup has begun, it fires at the place its target stood; between shots it still retargets when its target falls (a first version that held the target through the whole gap between shots sent later barrels onto rubble 126 to 397 ticks after the building fell, in three battles). The barrels now come at 383, 883 and 1,383.

Replayed from the executed plans at battle seeds 0 to 2, mean absolute error of the final destruction percentage:

| ClashSim | All 16 battles | The 4 kept back (fc16 to fc19) | Stars matched, of 48 replays |
| --- | --- | --- | --- |
| 5fbcbc8, as our first model used it | 21.4 | 22.3 | 26 |
| 5fbcbc8 with the export stand-in | 8.4 | 7.9 | 24 |
| 154c608, the first engine fix | 7.4 | 6.3 | 29 |
| 2561ce8, the final build | 7.1 | 5.8 | 32 |

In review, the first engine fix (154c608) changed only battles with a Ruin Witch or an Air Troop Launcher, gave the same result for the same seed every time, ran 1.19 to 1.41 times as fast as 5fbcbc8 on these battles, and passed the simulator's 412 tests. Its 0.3-tile reach is the 90th percentile of the witch-to-rubble distances we read in the game, not a value tuned on these battles: a reach of 0.1 tiles, the median distance, would have scored better on them (7.0 and 3.7 instead of 7.4 and 6.3).

**The Dragon Rider gap.** The gate (The real-game check) played a Dragon Rider army (G2) twice, with the same plan: the game gave 2 stars, 71% and 59%; 2561ce8 gives 1 star, 32% and 38%. Averaged over 8 slightly nudged copies of each plan, two separate runs gave 34% and 36% for the first battle and 32% and 34% for the second: 25 to 37 points low. It is not the Dragon Rider's numbers: the simulator plays it at level 6, the Town Hall 18 cap, with 5,900 hit points, and every defense, trap and defender hit on it matches the table export. We traced three places where the simulator departs from the game, and fixed none of them before the retrain:

1. **The Grand Warden in air mode does not follow the Dragon Riders.** He follows the nearest unit whose group is heavy enough, and in the simulator that is the Minion Prince's pet, the Crow, standing at the Town Hall; so his Eternal Tome shields no Dragon Rider. In the game 9 of the 12 Dragon Riders were within the Tome's 9 tiles of him; in the simulator none was.
2. **The attacking Barbarian King dies at tick 893 instead of 2,971.** The Air Sweeper's push moves the Dragon Riders 4 tiles in one tick, out of a single-target Inferno's 9-tile range, and the Inferno turns to the King.
3. **The attacking Dragon Duke dashes to the middle of the base** at tick 1,429 (the game's priority for that dash is not simulated), sets off the central Seeking Air Mines and dies at 1,587; in the game it flew to the north-east corner and lived to 3,135.

With the Tome covering every unit and the King immune to the Inferno, as diagnostic switches rather than fixes, the two battles reach 51% and 57% over the nudged copies (game 71% and 59%), and about as many Dragon Riders are alive at tick 2,500 as in the game (8.1 and 7.0 against 8). About 20 points of the first battle remain: late in the battle the simulator's Dragon Riders stay near the middle and die there, where the game's flew north.

**A change we rejected.** In the game the Air Sweeper's wave carries air troops away at about 0.1 tiles a tick, the speed of its projectile in the table export (0.096), with no jump; the simulator moves them the full 4 tiles in one tick. We wrote that as a rule and tested it, and did not ship it. Over the 8 nudged copies it moved the two Dragon Rider battles from 34.2% to 32.9% and from 34.2% to 34.1%. It changed 20 of the 27 real battles we can replay, armies without Dragon Riders among them: on the 16 battles above, the mean error went from 7.34 to 7.20 points but the stars matched in 66 of 128 nudged replays instead of 74. The patch also let a wave that is still carrying troops catch more beyond the sweeper's reach, a fault that did not occur in the five battles we checked for it. So the retrain uses 2561ce8 as it is, and at that point we read the simulator's scores for Dragon Rider armies as about 20 to 37 points low. The menu's own Dragon Rider army, played later (G9 under The real-game check), went the other way, 18.5 points high, and it was dropped from training (Decisions and deviations).

## The real-game check

These tables give every completed real battle we played with an army from a search, all on our own base. Each simulator column replays the executed plan at battle seeds 0 to 2 and shows the stars (one value a seed where they differ) and the mean destruction percentage. "Castle" in the tables is the attacker's Clan Castle. The defending Clan Castle of our base was never empty: in every battle it held 2 Headhunters (level 4), a Witch (level 8) and 2 Ice Golems (level 9), and ClashSim plays them at those levels from the defender's record in the layout.

**The first model's answers in the real game.** Thirteen battles played the first model's answers for our base, numbered as we stored them; answer 6, of loadout hyb2, was played eight times, the last three with castle troops (2 Dragons, a Baby Dragon and a Balloon). The answers were made and played before the Ruin Witch fix.

| Battle | Answer | Castle | Game | ClashSim 5fbcbc8 | ClashSim 2561ce8 |
| --- | --- | --- | --- | --- | --- |
| fc6 | hyb2, answer 0 | empty | 0★ 46 | 3★ 100 | 1★ 53 |
| fc7 | gro1, answer 12 | empty | 1★ 30 | 2★ 66 | 2★ 50 |
| fc8 | hyb2, answer 1 | empty | 0★ 42 | 0★ 39 | 0★ 37 |
| fc10 | gro1, answer 11 | empty | 1★ 65 | 2/1/1★ 73 | 1/1/2★ 65 |
| fc11 | hyb2, answer 6 | empty | 2★ 63 | 2★ 66 | 2★ 57 |
| fc12 | hyb2, answer 6 | empty | 2★ 56 | 2★ 72 | 2★ 63 |
| fc13 | hyb2, answer 6 | empty | 1★ 52 | 2★ 83 | 1★ 55 |
| fc14 | hyb2, answer 6 | empty | 1★ 56 | 2★ 80 | 1★ 57 |
| fc15 | hyb2, answer 6 | empty | 2★ 63 | 2★ 60 | 2★ 59 |
| fc16 | hyb2, answer 6 | troops | 2★ 62 | 2★ 69 | 2★ 69 |
| fc17 | hyb2, answer 6 | troops | 2★ 65 | 2★ 77 | 2★ 57 |
| fc18 | hyb2, answer 6 | troops | 1★ 64 | 3★ 100 | 2★ 61 |
| fc19 | gro1, answer 2 | empty | 1★ 52 | 2/3/2★ 87 | 0★ 46 |

The game gave these answers 1.23 stars and 55% on average. 5fbcbc8 put them 19.6 points too high and matched the stars in 20 of 39 replays; 2561ce8 puts them 1.0 point too high (5.8 points off on average) and matches the stars in 26 of 39. None of them reached 3 stars in the game.

**The first menu's armies as plain drops.** Three battles released a first-menu army at four points along one edge, with no searched plan.

| Battle | Loadout | Castle | Game | ClashSim 5fbcbc8 | ClashSim 2561ce8 |
| --- | --- | --- | --- | --- | --- |
| fc3 | gro1 | empty | 1★ 33 | 1★ 41 | 1★ 44 |
| fc5 | gro1 | an Archer and a Bowler | 1★ 32 | 1★ 38 | 1★ 37 |
| fc9 | hyb2 | empty | 1★ 39 | 3★ 100 | 2★ 60 |

Here 2561ce8 is still 12 points high on average (5fbcbc8: 25), mostly from hyb2's drop.

**The gate: the new armies in the real game.** To check the re-search's armies in the game, we played candidates as plain drops in the same way, castle-empty, and compared the game with 2561ce8's replay of each executed plan. The rule, fixed before the plays: an army passes if the replay (mean of battle seeds 0 to 2) lands within 15 points of the game's percentage, averaged over the army's plays. G1 to G4 came from the pilot's searches on the first engine fix (154c608) and are not in the menu; G5 to G9 are menu loadouts. The two air armies we wrote into the taught menu, G6 and G9, were played only after that menu had been written (below and Decisions and deviations).

| Army | Camp troops, siege machine | In the menu | Battle | Game | ClashSim 2561ce8 | Sim − game |
| --- | --- | --- | --- | --- | --- | --- |
| G1 | 19 Yeti, Valkyrie, Wall Breaker; Wall Wrecker | no | fc21 | 1★ 31 | 1★ 29 | −2 |
| | | | fc22 | 1★ 40 | 1★ 32 | −8 |
| G2 | 14 Dragon Rider, Minion; Stone Slammer | no | fc23 | 2★ 71 | 1★ 32 | −39 |
| | | | fc24 | 2★ 59 | 1★ 38 | −21 |
| G3 | 11 Dragon Rider, 3 Super Hog Rider, 2 Super Valkyrie, Archer; Wall Wrecker | no | fc25 | 2★ 54 | 2★ 50 | −4 |
| | | | fc26 | 1★ 49 | 1★ 46 | −3 |
| G4 | 8 Super Witch, 6 Hog Rider, Wall Breaker; Wall Wrecker | no | fc27 | 1★ 39 | 1★ 37 | −2 |
| | | | fc28 | 2★ 52 | 1★ 32 | −20 |
| G5 | 10 Super Yeti, Wall Breaker; Wall Wrecker | gro2, taught as `yeti` | fc29 | 2★ 56 | 1★ 44 | −12 |
| | | | fc30 | 2★ 56 | 1★ 44 | −12 |
| G6 | 19 Balloon, 8 Rocket Balloon, 6 Dragon Rider, Super Dragon, Minion; Air Troop Launcher | air1, taught as `loondr` | fc32 (an Ice Hound for the Super Dragon) | 2★ 50 | 1★ 45 | −5 |
| | | | fc33 | 1★ 46 | 1★ 49 | +3 |
| | | | fc34 | 2★ 54 | 1★ 49 | −5 |
| G7 | 6 Electro Titan, 4 Lava Hound, Electro Dragon, Baby Dragon; Wall Wrecker | hyb1, not taught | fc37 | 2★ 52 | 2★ 75 | +23 |
| | | | fc38 | 1★ 47 | 2★ 74 | +27 |
| G8 | 10 Baby Dragon, 5 Electro Dragon, 2 Ice Hound, Inferno Dragon, Balloon, Minion; Troop Launcher | air2, not taught | fc39 | 1★ 45 | 2★ 59 | +14 |
| | | | fc41 | 1★ 49 | 2★ 65 | +16 |
| G9 | 14 Dragon Rider, Minion; Air Troop Launcher | air3, listed as `drider`, dropped from training | fc35 | 2★ 55 | 1★ 63 | +8 |
| | | | fc36 | 1★ 40 | 1★ 69 | +29 |

By army, the replay is off by −5 (G1), −30 (G2), −3.5 (G3), −11 (G4), −12 (G5), −2.3 (G6), +25 (G7), +15 (G8) and +18.5 (G9) points: G2, G7 and G9 fail the rule, G8 sits exactly on its 15-point line, and the others pass. Over these 19 plays 2561ce8 is 0.7 points low on average and 13.3 points off; over the first 15, before G7, it was 6.2 points low. It gives one star fewer than the game in 8 plays and one star more in 3 (fc38, fc39 and fc41); 5fbcbc8 gives the same as 2561ce8 except in fc33 and fc36 (45% and 68% instead of 49% and 69%). One more play, fc20 (G1), is left out: a mistake in our ordering of the troop bar meant the client played only 1 of the 19 Yetis (game 1★ 18%, replay 25%). A play of G8 between fc39 and fc41 left no result. In fc32 the army held an Ice Hound in place of the Super Dragon; the rule's figure for G6 counts that play, as the gate was run. G1 to G5 were played before the taught menu was written (02:43 UTC on December 14); every later play finished after it: G6's second to G8's first (fc33 to fc39) while the full teacher pass was running (02:49 to 03:15 UTC), and G8's second (fc41) at 03:33 UTC.

**The teacher's plan against the plain drop.** By 03:06 UTC on December 14, before the plays, we had written down how to read a searched plan for our base against the plain drop of the same army, the Super Yeti army `yeti` (G5: 2★ 56% twice): better if the mean is above 2.0 stars, or 2.0 stars and 66% or more; the same if 2.0 stars and 46% to 66%; worse below 2.0 stars or under 46%. The teacher's search, with the teacher pass's settings on 2561ce8 and the castle empty, searched a plan with `yeti` for our base, and the client played that plan twice, each action as planned:

| Battle | What was played | Game | Town Hall | ClashSim 2561ce8, battle seeds 0, 1, 2 | Sim − game |
| --- | --- | --- | --- | --- | --- |
| fc42 | the teacher's plan | 1★ 62 | standing | 3★ 100, 1★ 81, 3★ 100 | +32 |
| fc43 | the teacher's plan | 1★ 58 | standing | 3★ 100, 2★ 97, 1★ 82 | +35 |
| fc29, fc30 (G5) | plain drop of the same army | 2★ 56, 2★ 56 | destroyed both times | 1★ 44 in each | −12 |

By the criteria the searched plan is worse: it beat the plain drop on percent, 60% against 56% on average, but lost a star, and it left the Town Hall standing. Our reading, which two plays do not prove: on this base the search finds plans that the simulator overrates, here by 32 and 35 points. The criteria also said that a worse result would be reported before the retrain's GPU step started. That order was not kept: the retrain's training had started at 03:27 UTC, before these two plays, which finished at 03:39 and 03:41 UTC.

**The shipped model's own answer.** We had also written down, before the plays, a check of the shipped model in the game: its answer at temperature 0.05 for our base, played twice castle-empty, passes if it averages 2.0 stars or more, and is reported beside the plain drop of the same army. The answer picks `loondr` and has 28 actions. The client executed all 28 in both plays; in fc46 two deploys were one unit off (7 units where the plan had 6, and 5 where it had 6). An earlier attempt crashed, and before the two plays below we changed the runner to cap each wave of deploys at 24 units.

| Battle | What was played | Game | Town Hall | ClashSim 2561ce8 | Sim − game |
| --- | --- | --- | --- | --- | --- |
| fc46 | the shipped model's answer | 2★ 50 | destroyed | 1★ 46 | −4 |
| fc47 | the shipped model's answer | 1★ 48 | destroyed | 1★ 39 | −9 |
| fc33, fc34 (G6) | plain drop of the same army | 1★ 46, 2★ 54 | destroyed both times | 1★ 49, 1★ 49 | +3, −5 |

The answer averaged 1.5 stars and 49% over its two plays (107 and 75 seconds), so it fails the check. The plain drop of the same army averaged 1.5 stars and 50% over its two plays, fc33 and fc34, so the model's answer did no better than the plain drop; fc32, G6's other play (2★ 50%), fielded an Ice Hound in place of the Super Dragon and is not the same army. The answer puts 24 of its actions at tick 0, which taps cannot land in one tick: in the game the troops landed in ticks 0 to 18 (the Super Dragon and the Minion at about 90 to 120, after a retried tap), the siege machine and all 8 spells at about ticks 133 to 184, 2 to 3 seconds after the first drop, and the four hero abilities on time. Here the simulator was close: its replays of the executed plays came out 4 and 9 points below the game.

## Decisions and deviations

These were made on the night of December 13 to 14 (UTC), after the re-grade, the 16 battles and the gate plays of G1 to G5. The taught menu was written at 02:43 UTC, before any play of G6 to G9; `drider` was dropped after G9's plays, and the swap rule was applied at 04:15 UTC.

- **The retrain uses the fixed simulator, 2561ce8, for search, teacher, selection and the final eval.** 5fbcbc8 overrated every army of our first menu; on 2561ce8 the Ruin Witch armies fall and none is left in the menu.
- **We first kept a Dragon Rider army after a Dragon Rider army failed the gate, a departure from the pre-registered plan, and then dropped it by the gate's own rule.** Under the rule as set, G2 failed: 2561ce8 put it 30 points low on average, 39 and 21 points in its two plays (25 to 37 over nudged copies, The Dragon Rider gap), while the game gave it 2 stars both times. Once we had those results we changed the rule to keep Dragon Rider armies, because the simulator underrates them by about 20 to 37 points and they reached 2 stars in both real plays, and we wrote air3 (`drider`) into the taught menu. Its camp troops are G2's, with a different siege machine and hero (Air Troop Launcher and the Archer Queen for Stone Slammer and the Barbarian King) and other spells and equipment. air3 itself was played only afterwards (G9): the game gave it 2★ 55% and 1★ 40%, and 2561ce8 1★ 63% and 1★ 69%, 18.5 points high. It failed the gate on the high side, which contradicts the reason we had given for keeping it, so by the pre-registered gate rule `drider` came out of training. The teacher pass was already running with it; we ran the pass's selection again without it (Finding the army), and no training row teaches `drider`. The menu was left as written, so the prompt still lists `drider`; on the 15 dev bases the shipped model never picked it. The call was made during the run, by the coding agent orchestrating it, under the pre-registered rule, and has not been reversed. air1 (`loondr`) was also written into the menu before its own plays (G6), which then passed.
- **The taught armies leave the attacker's Clan Castle empty.** The menu's loadouts were searched with Clan Castle troops and spells, but the gate played every army without them, so the teacher and training use the same armies with the attacking castle left out, as the game played them. The retrain's menu, fixr1-gated, holds no castle troops or spells; its teacher pass warns that the castle's 55 troop and 4 spell housing are unused. Only the attacker's castle is empty: the defending castle of our base held troops in every real battle, and ClashSim plays them (The real-game check).
- **Two armies are taught.** For budget we wrote three into the taught menu, gro2 as `yeti`, air3 as `drider` and air1 as `loondr`, and the gate then took out `drider` (above). gro2 is the Super Yeti army the gate played (G5); gro1, with the Dragon Duke for the Royal Champion, scored 3.2 composite points more and was not played. hyb1, hyb2 and air2 are not taught.
- **The retrain starts from the base model.** It trains one adapter on the released Inkling-2-Mini rather than warm-starting from our first model's adapter, which had learned the three Ruin Witch loadouts. One epoch of SFT on 4 H200s, with no expert round.
- **Which model ships was fixed before the retrain had a result, and the rule shipped the retrain.** Written down at 02:48 UTC on December 14: the retrained model ships only if, on the 15 dev bases (sampling seed 0, think mode, temperature 0.05, battle seeds 0 to 2, on 2561ce8), its mean reward minus our first model's, paired by base, is 0 or more, and it gives at least as many rule-clean answers as our first model minus 2 of 15. Our first model's saved dev answers, re-graded on 2561ce8, score 180.5 of 400 with 9 rule-clean answers; the base model's, 122.7. Otherwise our first model ships. The retrained model scored 216.8 with 15 rule-clean answers, a paired difference of +36.3 [-4.7, +79.5]: both conditions hold, and it ships (Results). Its interval includes 0, and the two models answered from different menus, so the rule chose between model-and-menu pairs, and 15 bases do not show that the retrained model plans better. Either way the judged command loads 2561ce8, and the heldout figures are reported on it.
- **The judged command keeps temperature 0.05.** After we saw the one-spot, tick-0 template, we wrote down at 04:56 UTC, before any result at 1.0, when temperature 1.0 would replace it. On the dev set 1.0 failed both conditions (Results).
- **The teacher's plan on our base was read after the retrain's training had started.** The criteria for that check (The real-game check) said a worse result would be reported before the GPU step started. Training started at 03:27 UTC; the two plays finished at 03:39 and 03:41 UTC and came out worse.
- **The re-search differs from the first tournament** in two ways, both stated under Finding the army: the 30 troop lists carried over from a screen on the old build were dropped, and the final stage played 40 training bases instead of 140.

## What went wrong first

Our earliest version, before both models above, scored about 6 of 400 on dev. In that version the model wrote its own army as well as the plan, the prompt showed one fixed example (a Dragon army, Rage spells and the Barbarian King with one piece of equipment, dropped at spots 55 to 57), answers were cut at 3,072 tokens, and any rule violation scored 0.

On the 15 dev bases, 8 answers each, the mean reward was 4.58 for the base model, 6.16 after the first expert round and 9.88 for the SFT warm start, against about 390 for the teacher. Three causes stood out:

1. **Armies anchored on the example.** Of the base model's 99 answers with an army, 98 brought Rage, 91 brought exactly one hero, 64 brought no pet and 64 used spot 55, 56 or 57. The teacher's own plans, cut to that shape, fall from 388.5 to 38.4.
2. **All-or-nothing legality.** Of the base model's 120 answers, 21 were cut at the token cap and 79 broke an army or action rule (34 over the troop housing of 352, 24 over the spell housing of 11), all scored 0; the 20 legal ones averaged 27.5. The warm start was much stronger when legal (its 6 legal answers averaged 197.6) but legal only 5% of the time.
3. **Round 1 started from the base model.** The first expert round was launched in the same minute as the warm-start fine-tune, so it sampled the base model; the 276 answers it kept averaged 43.8, and none reached 200.

What we ruled out: grading (re-grading all 120 answers locally gave exactly the recorded scores), the turned bases (3 to 6 points), and the two format rules on hero modes and action order (worth 2.39 to 4.00 points of mean reward).

What changed: the model now picks a searched loadout by id instead of writing an army; violations are repaired and counted, with the strict score beside; the token budget is 8,192; and expert rounds keep only legal answers and are launched from the warm start. In the end no expert round trained the shipped model or our first model (Training).

## How to reproduce

The eval, from a checkout of the submission branch in Halo's 1.3.1 image on one H200, which batches of 16 need: on an 80 GB H100 it runs out of memory at the first prefill, since the model's experts load as bfloat16, about 49 GiB. `compare.py` scores base Inkling-2-Mini and ours under the same flags, prints both side by side with the paired difference, and writes `base.json`, `trained.json` and `comparison.json` into the output folder. Its `--temperature` and `--top_p` flags came in at commit 371c99d9 (`evaluate.py` always had them). The sampler refuses temperature 0, so near-greedy is `--temperature 0.05` with top_p 1.0. Its `pair` step (as of commit 4a9c3d94) tables two saved evals that differ only in temperature and top_p, and refuses any other difference or different rows. These three steps reproduce two of the heldout pairings: `fair/` holds the headline pairing, ours at 0.05 against the base model at 1.0, and `t005/` holds both models at 0.05 and their paired difference:

```bash
D=$(mktemp -d)
python -m competition.cocsim.compare run --adapter eddie-c/inkling-2-mini-th18-attack-planner --adapter_revision 3fa4dd0f77afe26a7e8c03beadc2d59a639baeb6 \
  --menu competition/cocsim/menus/fixr1-gated.json --set heldout --seed 0 1 2 --answer_mode think \
  --temperature 0.05 --output "$D/t005"
python -m competition.cocsim.evaluate \
  --menu competition/cocsim/menus/fixr1-gated.json --set heldout --seed 0 1 2 --answer_mode think \
  --temperature 1.0 --output "$D/base-t1.json"
python -m competition.cocsim.compare pair --trained "$D/t005/trained.json" --base "$D/base-t1.json" --output "$D/fair"
```

The checkout's `competition/cocsim/lib/` must hold the build of ClashSim 2561ce8 (library sha256 49622c20), as the submission's does. The menu, `competition/cocsim/menus/fixr1-gated.json`, is the teacher pass's file byte for byte (sha256 9657f28f).

These commands sample seeds 0, 1 and 2, the seeds of our headline. For the shipped model the heldout evals are ours at 0.05 and the base model at 1.0 on its menu, the two evals `fair/` pairs; the base model at 0.05 on that menu has not run, so `t005/`'s base side is new. They do not run ours at 1.0; that needs a fourth eval, not in the commands above: `compare.py run` with `--adapter` at `--temperature 1.0` and `--base "$D/base-t1.json"`, which reuses the saved base eval and tables both models at 1.0.

Timings on one H200, heldout at 0.05, sampling seed 0, for our first model and its menu: ours alone took about 11 minutes cold, from container start to result; the base model about 26, because 8 of its 14 answers ran to the 8,192-token cap; the two one after the other took 37 minutes and cost $3.17. The shipped model's heldout evals were not timed; its longest heldout answer at 0.05 is 1,256 tokens, while the base model at 1.0 ran one of its 42 answers to the 8,192-token cap.

Give each run a new, empty output folder: the eval resumes from rows it finds there.

Training, on Modal (each step's command is in the docstring of `competition/cocsim/modal_runs.py`):

1. The army tournament, the teacher pass and the selection rerun without `drider`: their driver scripts are not in this repository, and neither is the source of the planner they call, which is in ClashSim builds 4e75e06 and 2561ce8 (The loadout search). Finding the army gives their settings and results.
2. SFT rows: `python -m competition.cocsim.sft rows TEACHER --menu MENU --out ROWS --symmetries 0 1 2 3 4 5 6 7`.
3. SFT. The shipped model builds its rows with `modal run --detach competition/cocsim/modal_runs.py::rows --teacher TEACHER --menu MENU --out ROWS --symmetries "0 1 2 3 4 5 6 7"`, where TEACHER is the teacher pass's records selected again without `drider` (219 records) and MENU is fixr1-gated, and trains from the release with `modal run --detach competition/cocsim/modal_runs.py::sft --work WORK --rows ROWS --menu MENU --epochs 1 --train-gpus 4 --split '' --dev-answers 0`, which trains and merges. Our first model: `modal run --detach competition/cocsim/modal_runs.py::conduct --folder FOLDER --wait FOLDER/DONE --symmetries '0 1 2 3 4 5 6 7' --epochs 1 --train-gpus 4`, which builds the rows, trains and merges.
4. Expert rounds (`modal_runs.py::expert`) trained neither model, so the chain ends at step 3.
5. The shipped adapter is checkpoint-107 of the shipped model's run (adapter sha256 50e8d3a25ef2), published at [eddie-c/inkling-2-mini-th18-attack-planner](https://huggingface.co/eddie-c/inkling-2-mini-th18-attack-planner), revision 3fa4dd0f77afe26a7e8c03beadc2d59a639baeb6.

The training set is published at [eddie-c/th18-attack-plans](https://huggingface.co/datasets/eddie-c/th18-attack-plans), revision d5a1e1720ebcee318f27666dca9758fa1de5b017. The table export the eval and the training read is included at `competition/cocsim/data/coc-18.600.7-th18.json`: the client's data tables, extracted from the game client (version 18.600.7), (c) Supercell, included so the eval can be rerun.

## Third-party material

| What | Version | Use |
| --- | --- | --- |
| thinkingmachines/Inkling-2-Mini | commit fcd43a4241eb71e9f56f5f4d4bb125438cc613d9 | the base model |
| Halo | 1.3.1, competition branch at b9da225f; images `hopper-1.3.1` and `vllm-0.34.0rc1.dev1133-1.3.1` | training, merging, sampling |
| goofygoblins.gg layouts | fetched by December 12, 2026 (the newest was published on December 11) | train, dev, heldout and shift bases |
| Clash of Clans client data tables, (c) Supercell | game version 18.600.7; extracted from the game client and included at `competition/cocsim/data/coc-18.600.7-th18.json` so the eval can be rerun | every number in ClashSim |
| Rust | 1.88.0 | building ClashSim |

## Platforms used

- **Modal.** Halo SFT on H200s and the judged eval in Halo's Hopper image (the eval logs that name a GPU, those of the sampling-seed-0 runs at 0.05, name H200s; the others do not name one), Inkling 2 sampling for expert rounds on B200s (Halo's vLLM image), and ClashSim on CPU containers for the search, the SFT rows and the scoring of sampled answers. Why: Halo needs Hopper or Blackwell GPUs, and the search and the scoring of sampled answers fan battles out over many CPU containers. How much: on the earlier answer format, one warm start (2,776 rows, one epoch on one H200, with its merge and a dev score) took 2 h 46 min and $15.23, and one expert round on one B200 and one H200 took 69 min and $7.74. For the menu pipeline: the first army tournament took $49.71 of CPU in 37 minutes and the first teacher pass $13.72, and our first model's SFT 2.95 H200-hours. For the shipped model, on the same workspace: the re-search on the fixed build took $20.48 of CPU in 19 minutes, the teacher pass $8.67 in 26 minutes and its smoke test $0.13, as their drivers counted them; its SFT trained for 1,299 s on 4 H200s (the container, with its merge, about 27 minutes, 1.8 H200-hours by its log), its selection eval ran on one H200, and its two heldout evals ran on one H200 each. Modal's bill for the night's GPU runs (the rows step, the shipped model's SFT and merge, its selection eval and its heldout evals) was not read, and we did not total the project's GPU-hours by type, CPU-hours or dollars.
- **OpenRouter.** Base Inkling-2-Mini dev baselines on ClashSim: OpenRouter served the model and ClashSim scored its plans. $0.01359 of inference for first responses, and $0.02260 for 55 responses with validator feedback, as OpenRouter reported. OpenRouter served the base model through its API, so these baselines needed no GPU container of ours. They ran on an earlier, free-army interface of ClashSim, and their code and records are on another team branch, not in this repository; this repository's archive holds an earlier OpenRouter run on the raidbench simulator (`competition/archive/raidbench/measurements/inkling-central-cc`, $0.00578 across six calls, as OpenRouter reported).
- **Halo** (White Circle): SFT, the streaming LoRA merge and the model loaders the eval samples with. No offline GRPO round trained the shipped model or our first.
- **Hugging Face.** The adapter at [eddie-c/inkling-2-mini-th18-attack-planner](https://huggingface.co/eddie-c/inkling-2-mini-th18-attack-planner) (revision 3fa4dd0f77afe26a7e8c03beadc2d59a639baeb6), the training set at [eddie-c/th18-attack-plans](https://huggingface.co/datasets/eddie-c/th18-attack-plans) (revision d5a1e1720ebcee318f27666dca9758fa1de5b017) and this page at https://eddie-c-clashbench-th18.static.hf.space/writeup.html, on the static Space [eddie-c/clashbench-th18](https://huggingface.co/spaces/eddie-c/clashbench-th18), the project website.

## Limits

- ClashSim is not the game. Behaviour the tables do not state is a named rule, and only part of it has been measured. The submission ships 2561ce8, which no longer fires unpressed hero abilities when a hero falls and plays 11,250-tick battles. Every real battle we replayed on it was on one base layout, our own: plain drops of searched armies, six different answers of our first model, one searched plan played twice and the shipped model's own answer played twice. On it the first model's answers are off by 5.8 points on average, plain drops of the new armies by 13.3 (0.7 points low, 19 plays), the searched plan by 32 and 35 points, too high, and the shipped model's answer by 4 and 9 points, too low.
- The simulator is unreliable for air and hybrid armies that lean on heroes: of the nine armies the gate played, the Dragon Rider army with a Stone Slammer is 30 points low (G2), the Dragon Rider army with an Air Troop Launcher 18.5 points high (G9), the Electro Titan army 25 points high (G7) and the Baby and Electro Dragon army 15 points high (G8) (Simulator fidelity, The real-game check). The three causes we traced for the low side are not fixed. Two separate pieces of work are still under way, an audit of every unit, equipment and pet mechanic and a fix of hero behaviour; nothing from them is in the submitted build.
- On heldout the shipped model's whole lead over the base model is rule-following: scored as played, the base model's answers attack about as well (repaired score -0.011 [-0.104, +0.073], mean reward 176.0 against 171.5 of 400, stars 1.159 against 1.119). The shift and real sets were not scored for it.
- The shipped model's gain over our first model is not established: on the 15 dev bases its mean reward is +36.3 of 400 higher, with a 95% interval of [-4.7, +79.5], and the two models chose from different menus. 
- At temperature 0.05 the shipped model mostly writes one template rather than a plan for the base: every unit dropped at one deploy spot at tick 0 and every spell cast at tick 0, on one point in all but one, in 14 of its 15 dev answers and 38 of its 42 heldout answers, though the teacher plans it learned from spread over several spots and times (Results). At temperature 1.0 its plans vary, but on the dev set they score lower (179.9 against 216.8) and fewer of them are rule-clean (21 of 45).
- On our base the teacher's searched plan for `yeti` scored 1 star in both real plays, against 2 stars in both for the plain drop of the same army, while the simulator gave the plan 3 stars in 3 of its 6 replays.
- One menu serves every base, so the model cannot field an army outside it. The shipped model is taught two armies, `yeti` and `loondr`; its prompt's menu lists a third, `drider`, that no training row teaches.
- The scout sees no traps or hidden buildings; the battle has them.
- Real battles calibrate the simulator and decide which searched armies are taught; they never train or score the model. Thirteen real battles played our first model's answers for our base, six different answers in all. The shipped model's own answer for our base, played twice, averaged 1.5 stars and 49%, short of the 2.0 stars we had set as a pass, and no better than the 1.5 stars and 50% of the two plain drops of the same army (The real-game check).
- The taught armies leave the attacker's Clan Castle empty, and two of the re-search's seven loadouts are taught (Decisions and deviations). We first kept a Dragon Rider army after a Dragon Rider army failed the pre-registered gate, then dropped it when its own plays failed the gate on the high side.
- Our first model, an earlier stage that does not ship, scored on 5fbcbc8 (on 2561ce8 see Results): at the same temperature, 1.0, over sampling seeds 0, 1 and 2, its strict score is the same as the base model's (-0.006 [-0.119, +0.114]) and its repaired score is higher (+0.119 [+0.026, +0.214]). Its strict lead comes from following the rules at 0.05, a temperature chosen after the heldout results at 1.0 (sampling seed 0) had been seen. On 14 training bases (sampling seed 0) its troop entry spots are about as far from the teacher's as a random spot at 1.0 and somewhat closer at 0.05, and at 0.05 it picks hyb2 in 33 of 42 heldout answers. None of its 84 heldout think answers (both temperatures, sampling seeds 0, 1 and 2) was cut at the token cap; in plan mode (sampling seed 0) none was rule-clean. The heldout figures rest on 14 bases: three answers per base (sampling seeds 0, 1 and 2) for both models at 1.0 and ours at 0.05, one (seed 0) for the base model at 0.05 and for plan mode.
