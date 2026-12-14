---
# The dataset card: this text is README.md of the dataset's Hugging Face repo.
license: other
license_name: halo-license
license_link: LICENSE
pretty_name: Town Hall 18 Clash of Clans attacks for Halo SFT
language:
- en
task_categories:
- text-generation
tags:
- white-circle-halo-competition
- halo
- clash-of-clans
- sft
- planning
size_categories:
- 1K<n<10K
configs:
- config_name: rows
  default: true
  data_files:
  - split: train
    path: rows.jsonl
- config_name: teacher
  data_files:
  - split: train
    path: teacher-nodr.jsonl
---

# Town Hall 18 Clash of Clans attacks for Halo SFT

This dataset was made for the **White Circle Halo Competition**, track `ft-inkling`. It is the full training set of [eddie-c/inkling-2-mini-th18-attack-planner](https://huggingface.co/eddie-c/inkling-2-mini-th18-attack-planner): the SFT rows, their report, the loadout menu their prompts list and the teacher records the rows were built from. The code that builds the rows is in [github.com/0x3ddie/halo](https://github.com/0x3ddie/halo/tree/submission), branch `submission`, folder `competition/cocsim`: the teacher pass's conductor ran `sft.py example`, which attaches the prompt's example to the menu, and `modal_runs.py rows` ran `sft.py rows` at all 8 symmetries. The army tournament's driver, the teacher pass's conductor and the script that ran its selection again without `drider` are not in the code repository. The project's write-up is at [eddie-c-clashbench-th18.static.hf.space/writeup.html](https://eddie-c-clashbench-th18.static.hf.space/writeup.html).

## Contents

| File | What | Count | Bytes |
| --- | --- | --- | --- |
| `rows.jsonl` | SFT rows (config `rows`) | 1,736 (217 at symmetry 0, x 8) | 30,537,663 |
| `rows.report.json` | the rows' report: counts, skips, the menu's pin, the sha256 of the rows and of the client's data tables they were built on, shortest and longest row in tokens | 1 | 598 |
| `fixr1-gated.json` | the loadout menu `fixr1-gated`, with the prompt's example answer | 1 | 14,602 |
| `teacher-nodr.jsonl` | the teacher records (config `teacher`), each with its scores at battle seeds 0 to 7 | 219 | 475,172 |

sha256:

```
69e00dd27f45e8a0c427954b63c3633670b4a922ab60b914c8a0b5ce4dbe9246  rows.jsonl
012cddcaaf6a2f1a1abf5e51974058fe8d7a73a12e642624fea6f80853f3d2c7  rows.report.json
9657f28fc47e30a4da68d5aae1c07de4bfbf08acd561aebd1dd1087e82ed5629  fixr1-gated.json
97ab3abbc77ec2db91a6a1ca12f860a343e956e9e7dc405d7b43103952176419  teacher-nodr.jsonl
```

There are no expert-round rows: no expert round trained the model.

**A row** is one JSON line, `{"messages": [...], "reasoning_effort": "low"}`, the conversational format Halo's SFT reads (`conversation_field: messages`):

- system: the rules, the answer's format, the menu's loadouts (one line each) and its example answer, and the stats of every troop, spell, hero, equipment, pet and siege machine the menu uses; it is the same in every row;
- user: the scouted base (each building with its size and hit points, and each defense's attack: damage or dps, attack speed, range, splash, cone, targets), its walls and its 64 deploy spots with coordinates;
- assistant: as `reasoning_content`, a tally of what the actions spend of the army; as `content`, the answer, `{"loadout": ID, "actions": [...]}`.

A row is one training base under one of 8 symmetries, with a teacher answer turned with the base and labelled with its loadout's id. Every row's answer plays as written, with no rule violation. The rows are one `train` split here; the model's training run drew its 2% test split from them at random (How it was made).

**A teacher record** is one JSON line: `base` (the layout's file in the repository's `competition/cocsim/layouts`, named by its goofygoblins.gg id), `sym` (0), `loadout`, `actions`, `menu` and `menu_sha256` (the menu's digest, below), `method` (`search+refine`), `run` (`pass3`), `expected` (the search plan's score on the planner's fresh guesses at the base's hidden traps and buildings), `search_score_seeds` (the search's plan, before refinement, scored at battle seeds 0 to 2), `score_seeds` and `graded_mean` (the answer's scores at seeds 0 to 2 and their mean), `held_out` (the seeds 3 to 7), and `held_out_seeds` and `held_out_mean` (the answer's scores at those seeds and their mean).

**The menu** is JSON: `format`, `name`, `placeholder`, `export_sha256` (the sha256 of the client's data tables it was built on), `cocsim_sha256`, `searched_on` (the 140 training bases its search played), `loadouts` (3, each `{id, army, stats}`, the army in ClashSim's loadout form) and `example` (one teacher answer on a training base). Its loadouts are `yeti` (ground: 10 Super Yeti and a Wall Breaker, Wall Wrecker), `drider` (air: 14 Dragon Rider and a Minion, Air Troop Launcher) and `loondr` (air: 19 Balloon, 8 Rocket Balloon, 6 Dragon Rider, a Super Dragon and a Minion, Air Troop Launcher), each with camp troops, four heroes, their equipment and pets, spells and the siege machine, and no Clan Castle troops or spells. Each loadout's `stats` are the tournament's, measured on 40 training bases with the Clan Castle troops and spells this menu leaves out. No row teaches `drider`: it is listed because the prompt names it, and it was dropped from the records after its plays in the real game failed the check we had set (How it was made, 2). The example is a `loondr` answer. Its digest, the sha256 of its JSON without `example` (`menu.menu_digest`), is `e5f5374fb14d6c735bd235f8700804b7f8726229e29e813dbe0a26b7db3c7b85`; the file with the example has sha256 `9657f28fc47e30a4da68d5aae1c07de4bfbf08acd561aebd1dd1087e82ed5629`, the same bytes as `competition/cocsim/menus/fixr1-gated.json` in the code repository. Its pins name ClashSim 2561ce8's library (`cocsim_sha256`) and the client's data tables.

## How it was made

1. Layouts: 140 published Town Hall 17 and 18 layouts from goofygoblins.gg form the training split of the suite `th18-v2` (69 TH18, 71 TH17).
2. The menu: an army tournament in ClashSim (its code lives under `competition/cocsim/`), a battle simulator built from the client's data tables (game version 18.600.7, (c) Supercell; their export, extracted from the game client, is included in the code repository at `competition/cocsim/data/coc-18.600.7-th18.json` so the eval can be rerun), on ClashSim 2561ce8 and the 140 training bases. 230 proposal searches made 253 candidate armies, none written by hand: 83 distinct armies the planner found by open search on the 140 bases, 90 seeded random troop draws whose heroes, spells and siege machine the planner searched, and 80 siege-machine variants of the draws. Three stages of successive halving scored the candidates by a search of how to use each, a plan with everything at one deploy spot and random plans: 253 armies on 6 bases, then 60 on 12 bases at 2 seeds, then 12 on 40 bases; 1,518, 1,440 and 480 tasks, $20.48 of Modal CPU in 19 minutes, as its driver counted it. The tournament keeps the best army of each cluster (kind, siege machine, heroes) whose composite score is within 30 points of the best: seven loadouts. Three of them, chosen for budget, written with the attacking Clan Castle left empty and renamed, are this menu. Plain drops of searched armies in the real game, each replayed in ClashSim, decided which of the three are taught, by a rule fixed before the plays: the replay must land within 15 points of the game's destruction, averaged over the army's plays. `yeti` (2 plays, 12 points low) and `loondr` (3 plays, 2.3 points low; one of them with an Ice Hound in place of the Super Dragon) passed; `drider` (2 plays, 18.5 points high) failed. We had first kept `drider` after another Dragon Rider army failed the same rule, a departure from that rule, and dropped it when its own plays failed.
3. The teacher: for each training base at symmetry 0 and each of the menu's three loadouts, a search of how to use the loadout (population 24, 24 iterations, 4 beliefs), its plan moved to the base's 64 deploy spots and written as an answer, then a local refinement of that answer, all on ClashSim 2561ce8. Every answer was replayed at the suite's battle seeds 0 to 2 and at held-out seeds 3 to 7. Each base kept its best answer by mean score at seeds 0 to 2, then by mean at seeds 3 to 7, and up to two more within 15 points whose mean at seeds 3 to 7 was at most 25 points below their mean at seeds 0 to 2; a base whose best scored under 200 of 400 would have been dropped. The pass ran 420 tasks (140 bases x 3 loadouts) and spent $8.67 on Modal under a $20 cap, as its conductor counted it, after a $0.13 smoke test. It kept 326 records, each graded again through the eval's own scorer, which must give its replay score; 326 of 326 did. When `drider` failed the real-game check, the same selection ran again, unchanged, on the same task results with `drider` left out: 219 records on all 140 bases, none dropped. 205 of them are records of the first selection; the other 14 are answers it had passed over, which that grading check did not cover. `drider` had been the best loadout on 55 bases; on 53 of them a `yeti` or `loondr` answer also scored 400, and on the other two the best left scored 296.0 and 292.3. The eval scores at seeds 0 to 2 too, but on other bases; the means at seeds 0 to 2 that chose the records are optimistic for the records themselves, and the seeds 3 to 7 means are reported beside them.
4. In the teacher pass, `python -m competition.cocsim.sft example` attached the example answer to the menu (one teacher answer on a training base). Then `modal_runs.py rows` ran `python -m competition.cocsim.sft rows` on the 219 records, which turned each kept answer into rows under all 8 symmetries; it leaves out the 2 records on the example's base, so no label is the example.

Counts: 140 bases kept, none dropped; 219 records (`yeti` 95, `loondr` 124), whose mean score is 397.4 of 400 at seeds 0 to 2 and 392.4 at seeds 3 to 7; 15 of them score 25 or more points lower at seeds 3 to 7 than at seeds 0 to 2. Rows from 139 bases: 217 at symmetry 0, under all 8 symmetries 1,736 rows of 6,782 to 7,542 tokens each. The model's SFT held out 35 of them at random as its test split and trained on 1,701.

The teacher plans use 5.01 drop spots and 6.5 drop ticks per answer on average for `yeti`, and 7.91 and 12.9 for `loondr`. The model trained on them, sampled at temperature 0.05, mostly does not: in 38 of its 42 heldout answers it drops every unit at one spot at tick 0 and casts every spell at tick 0, in 37 of them on one point (the model's card has the details).

## Limits

Every score in this set is ClashSim 2561ce8's. That build fixes the Ruin Witch and Air Troop Launcher errors of the earlier builds. Replayed on it, 19 plain drops of searched armies on one real base came out 0.7 points low on average, 13.3 points off in absolute value, and matched the game's stars in 24 of 57 replays (3 battle seeds per play); it is unreliable for air and hybrid armies that lean on heroes. On that base the teacher's searched `yeti` plan, the kind of answer these rows hold, won 1 star in both real plays (62% and 58%), against 2 stars in both for the plain drop of the same army; ClashSim put it 32 and 35 points too high. Four short clips of battles on that base, the 62% play of that plan among them, with the account and clan names blurred, are on the [project website](https://huggingface.co/spaces/eddie-c/clashbench-th18). The attacking Clan Castle is empty in every row; the defending castle keeps its troops.

An earlier stage, the training set of our first model, which does not ship, used the menu `tournament-fast1` (three Ruin Witch armies with Clan Castle troops, from a tournament on ClashSim 4e75e06) and a teacher pass on ClashSim 5fbcbc8: 393 records and 3,120 rows. Those builds overrate the Ruin Witch. That set is not part of this dataset.

## Overlap with the eval

No row comes from an eval base. The suite drops a training layout, with its near-copy group, when under any symmetry it matches an eval base: a Jaccard of 0.6 or more on (building type, x, y), or half of each base's non-wall buildings with a same-type building within 2 tiles in the other; 3 of 143 candidates were dropped. The row builder skips records on eval bases or off the training list, and the menu is refused if its search played an eval base.

## What the files contain, and what is not here

The rows, records and menu hold no account, player or clan names or tags, e-mail addresses, local paths, device ids or tokens. The records and the menu name each training layout only by its public goofygoblins.gg id.

The rows carry numbers from the client's data tables as text: in the system turn, one line of stats for each troop, spell, hero, piece of equipment, pet and siege machine the menu uses (41 lines, at the top level), with the tables' internal names of the equipment and pet abilities; in the user turns, each building's size and hit points and each defense's attack stats (damage or dps, attack speed, range, splash, cone, targets), 49 distinct building lines over all rows, and the deploy-spot coordinates. The tables themselves are not in this dataset: their export, extracted from the game client (version 18.600.7), (c) Supercell, is included in the code repository at `competition/cocsim/data/coc-18.600.7-th18.json` so the eval can be rerun.

| Item | Here | Note |
| --- | --- | --- |
| SFT rows | yes, `rows.jsonl` | with the client-derived numbers above |
| The rows' report | yes, `rows.report.json` | |
| Loadout menu | yes, `fixr1-gated.json` | armies in ClashSim's form and their tournament stats |
| Teacher records | yes, `teacher-nodr.jsonl` | ClashSim plans and scores on training bases |
| Base layouts from goofygoblins.gg | no | the rows' user turns describe each training base; the layout files are in the code repository |
| The 3 bases of the eval's `real` set | no | no row uses them |
| The client's data tables | no | in the code repository at `competition/cocsim/data/coc-18.600.7-th18.json`, extracted from the game client (version 18.600.7), (c) Supercell, so the eval can be rerun; ClashSim and the eval read them |

## Provenance and licensing

The files here carry the license of the repository the code lives in, the Halo License: Apache-2.0 with supplemental terms (`LICENSE`; the Apache-2.0 text is `APACHE-2.0.txt`). The training layouts come from goofygoblins.gg, and the numbers in the rows from the client's data tables (game version 18.600.7, (c) Supercell).
