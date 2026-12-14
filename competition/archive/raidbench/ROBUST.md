# Can the teacher repeat its three-star raids?

**TH19 update, December 10.** See the [v3 fidelity audit](FIDELITY.md) for current combat rules and replay results. Earlier scores and training labels use the previous simulator at commit `9aea64f1`.

**47 of 60 fresh development raids earned three stars (78.3%).** The previous teacher earned 36 of 60 on the same seeds. The paired gain was 18.3 percentage points, with a 95% layout-bootstrap interval of +3.3 to +35.0 points. The new rate alone has an interval of 66.7%–90.0%. The observed result clears 75%, but twelve maps give limited precision.

| Development policy | Stars | Destruction | Three stars |
| --- | ---: | ---: | ---: |
| Multi-seed teacher | 2.78 | 98.01% | 47/60 |
| Previous teacher | 2.58 | 94.18% | 36/60 |
| Electro-free finalist | 2.15 | 84.35% | 16/60 |

Four maps tripled on every seed, five on four seeds, one on three and two on two. The five seeds produced 9, 8, 9, 12 and 9 triples respectively. On the larger set of 80 training layouts, the new teacher earned 260/400 (65.0%) against 191/400 (47.8%). Selection seeds gave 82/96 on development and 513/640 on training. These are results for a simulator-assisted search teacher with scripted spell targeting. No model weights changed.

## How strong are Electro Dragons?

Electro Dragons were the largest troop by housing on all 12 dev winners and 79 of 80 training winners. The matched controls below use the three screening seeds. Each family has 144 dev runs over four templates. The last two columns isolate just the previous winner's template, with 36 raids per family in each condition.

| Main army | Matched triples | Mean stars | Single template, original stars | Same template, one tick delay for all five families |
| --- | ---: | ---: | ---: | ---: |
| Electro Dragon | 42/144 | 2.01 | 2.36 | 1.69 |
| Dragon | 4/144 | 1.51 | 1.72 | 1.22 |
| Dragon Rider | 7/144 | 1.37 | 1.44 | 1.00 |
| Super Dragon | 0/144 | 0.94 | 1.31 | 0.69 |
| Inferno Dragon | 0/144 | 0.46 | 0.58 | 0.50 |

In a separate sensitivity check on the previous teacher's original full armies, the unchanged probe reproduced all 276 train and dev outcomes. On the 36 dev raids it scored 23 triples. Restricting chains by footprint gap yielded 28, delaying Electro Dragon acquisition by one tick yielded 2, combining those changes yielded 3 and disabling chaining yielded zero. Timing is a large source of uncertainty. The gap change alone does not explain the high scores. These experiments neither measure the true delay nor establish the best army in the live game.

See the [aggregate data](measurements/cpu-robust/report.json) for each control.

## Protocol

The CPU teacher can simulate the layout before choosing its plan. Its scores measure repeatability on a known layout. In the simulator a seed changes tie-breaking among buildings and movement directions. Five fresh seeds on each of twelve development maps give 60 observations clustered within twelve maps. A three-star rate of 75% requires 45 of 60. This is a development result, with no estimate of transfer to live matches.

1. Start with the previous teacher, high-scoring candidates and neighbors from the training-only index. Compare four matched templates per layout, each with five different main air troops. Use the same spells, heroes, pets, donated units, siege machine, slots and deployment order within a template. Fill remaining camp capacity with minions. Reactive targeting follows the same rule, so actual coordinates can change. All five variants use scripts developed largely on Electro Dragon successes.
2. Score these 36 entries on seeds 9011–9013. Change one deployment, support, spell or targeting parameter for each of 20 additional candidates, six descended from electro-free strategies. The first pass sorted Super Dragons after minions. Rerun all four Super Dragon controls with corrected deployment order before ranking. The corrected controls replace the original four. Some entries coincide, and the 56 entries are not necessarily distinct.
3. Give six leading plans and two electro-free candidates five more seeds (9021–9025). Select by triple count across all eight seeds, then average stars and destruction. The electro-free control excludes Electro Dragons from both camps and reinforcements. It gets a smaller search budget, so use the matched comparison to isolate the troop family.
4. Run the new winner, previous teacher and electro-free finalist on the same five unused seeds (9101–9105). Keep the original combat rules frozen throughout. Bootstrap matched per-map differences 10,000 times. Independently replay the 60 winning-policy dev runs through the ordinary Episode interface.

## Which mechanics change the answer?

The [official introduction](https://supercell.com/en/games/clashofclans/blog/news/the-electro-dragon-is-here-to-wreak-devastation/) describes chains through up to five targets including troops and a burst of lightning on death. The [community wiki](https://clashofclans.fandom.com/wiki/Electro_Dragon) documents 20% decay per jump and spacing. [Current level tables](https://keepwatch.gg/troops/electro-dragon) match the level 10 profile used here, with 8,000 HP, 545 DPS and 1,907.5 damage per attack. The interval is 3.5 seconds. [TH19 release notes](https://supercell.com/en/games/clashofclans/blog/release-notes/the-clash-of-titans-update-is-rolling-out/) describe version-specific changes. Published numbers alone cannot validate this implementation.

- The engine uses one-second decisions, discretized movement and individual cooldowns. A troop with no existing cooldown can hit immediately upon reaching range. There is no separate Electro Dragon windup or projectile travel. The delay probe waits at least one tick on new target acquisition without shortening remaining cooldowns. This is a sensitivity check, not an estimate of Supercell's timing.
- The current chain visits up to five buildings with 80% retained damage per hop. It checks the previous building center against the next footprint within three tiles. The alternative uses at most one tile of Euclidean edge gap while preserving the existing target ordering. Diagonal behavior is uncertain. The no-chain control removes only secondary hits.
- Chains through troops, Electro Dragon death bolts and ordinary Dragon and Super Dragon attack splash are incomplete or missing. The layout importer standardizes some defensive modes. These differences can favor different armies and prevent a one-to-one claim.
- Before training against revised physics, collect controlled friendly challenge replays from the same patch. Match placements, levels and spell timing. Check first-hit and retarget timestamps, individual chain paths and HP deltas, deaths, and final stars. Fit mechanics on one set of clips and check others independently. Keep the legacy scorer versioned for comparisons.

## Reproduction

Start with the CPU outputs in [EXPERT.md](EXPERT.md), including the final train-only policy index and previous selections. Run at the repository root with the same Python and Modal client. Each phase checkpoints to its own local directory.

```sh
export PYTHONPATH="$PWD:$PWD/competition/raidbench/site/scripts"
old=/tmp/clashbench-expert
out=/tmp/clashbench-robust
for phase in screen refine probe shared rank hold; do
  python -m competition.raidbench.robust_cpu "$old" "$out" "$phase" || exit 1
done
python -m competition.raidbench.robust_report "$out"
python -m unittest competition.raidbench.test_robust competition.raidbench.test_expert competition.raidbench.test_strategy_abilities
```

The report separates training and development summaries. The local strategy files include the search winners and their outcomes. Replaying a winner requires the targeting rule in expert.run along with the candidate array. Do not substitute the final scores for legal agent observations.
