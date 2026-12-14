# When should the dragons switch sides?

From the Halo checkout, run

```sh
python3 -m unittest competition.raidbench.test_paired_bases
python3 -m competition.raidbench.paired_bases pairs.json --workers 6
```

The module generates Split Keep development seeds 900000–900011 in memory. Each original has four independent variants. Swap the farthest equal-size Town Hall and Army Camp, Air Defense and Gold Storage, or Monolith and Gold Storage. Alternatively remove the wall tile closest to (22,22) with walls on opposite sides. Ties use building order or wall coordinates. Nothing is selected using model outputs. A swap tests both buildings moving together.

For each of 60 layouts, simulate FIXED with CurriculumController from each center entry (slot 2) under five paired simulator tie-breaking seeds. These seeds do not sample model tokens. Actions after deployment can respond to the battle. The 240 original raids are shared across edits. Entries are ranked by stars and then destruction. Within a seed, keep every entry with the most stars and less than five percentage points behind the highest destruction among those leaders.

- **Switch** requires a consistently competitive side for each layout and disjoint sets of ever-competitive sides across the two layouts.
- **Stay** requires one side competitive on both layouts for every seed. This permits score changes.
- **Mixed** covers all other cases.

The five-point tolerance is a design choice. These labels concern four scripted policies, not globally optimal play. The 48 edits share 12 boards and are not independent samples. Keep all edits of each board in the same split. Do not use these dev scores as training targets.

In the JSON, boards are in order 1–12. Each edit lists swapped building IDs or the removed wall coordinate. Runs follow seed order and store [stars, destruction percent] by side. To refresh the browser data, copy the JSON to site/dist/downloads/pairs.json and prefix a compact copy with window.pairedBases= in site/dist/data/pairs.js.

## Follow-up

Run `python3 -m competition.raidbench.confirm_entries pairs.json confirm.json` from the repository root. After inspecting the strict labels, we explored mean stars alone. Six layouts had disjoint sets of leading entries before and after, all Town Hall swaps. We ran those cases again on simulator seeds 301–310 (480 additional raids). A repeat requires disjoint leaders again and at least one matching winner per layout between rounds. Bases 5, 6, 7, 9 and 12 repeated. Base 3 did not. This is exploratory evidence on the same bases, with no claim of significance or universal necessity.

For the website, include confirm.json under downloads and attach its parsed content as the confirmation field of the browser data object before writing data/pairs.js.

## Inkling entry test

Run from the checkout root with Modal 1.7.0 and access to the pinned cached base and adapter. The first command incurs H200 inference costs. The second works offline with base.json and sft.json (the raw arrays from site/dist/downloads/paired-models.json).

```sh
mkdir -p /tmp/paired-decisions
PYTHONPATH=. python3 competition/raidbench/site/scripts/pair_models.py /tmp/paired-decisions
PYTHONPATH=. python3 competition/raidbench/site/scripts/pair_score.py /tmp/paired-decisions
```

The scout prompt adds the fixed army and walls for both models. Only the side matters for scoring. Model samples use the existing constrained scout grammar and temperature 1. The noise key includes board, seed, task, turn, field and option, but excludes model and edit. Each of the 60 original decisions per model is reused for the four edits of that layout.

For each of the 240 pairs, score both choices on the **edited** layout using the same five recorded simulator runs per side. Compare their mean stars. Positive gains count as helped, negative as hurt. Equal stars count as ties regardless of destruction. The separate paired_gain uses only the simulator seed matching the sample. The five repeated Town Hall cases are an exploratory subset selected by scripted results, scored again with ten other simulator seeds. No new model sampling on those ten seeds. All results share twelve dev bases, and no evidence here establishes transfer to unseen layouts.
