# How much can a CPU teacher improve Clash of Clans raids?

**TH19 update, December 10.** See the [v3 fidelity audit](FIDELITY.md) for current combat rules and replay results. Earlier scores and training labels use the previous simulator at commit `9aea64f1`.

The search teacher earned **2.56 stars and 95.36% destruction** on 12 development layouts across three fresh seeds each. It found a perfect attack on every dev base during search. Only four layouts earned three stars on all three fresh seeds. These are simulator outcomes with per-layout search access. A learned Inkling policy has yet to run on these demonstrations.

## Same layouts and fresh seeds

| Method | Mean stars | Destruction | Three-star raids out of 36 |
| --- | ---: | ---: | ---: |
| Fixed east entry with electro dragons | 1.61 | 70.99% | 2 |
| Search over 12 presets | 1.94 | 72.05% | 3 |
| Random search over 256 candidates | 2.08 | 88.55% | 11 |
| Retrieve one training neighbor, no dev search | 2.19 | 86.45% | 17 |
| Freeze the selected teacher plan | 2.39 | 92.78% | 17 |
| Search over 256 candidates and react at each cast | **2.56** | **95.36%** | **22** |

The teacher beat equal-budget random search by 0.47 stars. The paired 95% bootstrap interval was +0.19 to +0.81, resampling the 12 layouts 10,000 times after averaging seeds. Reacting at spell time added an estimated 0.17 stars over freezing the same plan, with an interval of −0.03 to +0.36. The sample leaves uncertainty about that smaller effect. All arms except frozen plans use a scripted spell controller. The retrieval arm transfers a strategy, including its targeting rule.

## Search and selection

The 80 training maps and 12 development maps are published TH19 layouts from the transfer split. The loader admits only those two files and verifies both digests. Each layout starts with 12 preset combinations and 52 random strategies on seed 8101. A nearest-neighbor apprentice indexes the best training strategy per map using the Town Hall position and ten defense coverage features. Each of three rounds refits the index, excludes the map itself, and proposes 64 additional strategies from neighbors, local mutations, crossover and random draws. Only training winners enter the index. The random control shares the initial 64 and adds 192 random draws. Candidate counts measure unique parameter arrays, which can produce equivalent actions.

| Candidates per base | Train layouts with a triple out of 80 | Dev layouts with a triple out of 12 |
| ---: | ---: | ---: |
| 12 | 8 | 2 |
| 64 | 36 | 6 |
| 128 | 62 | 9 |
| 192 | 74 | 12 |
| 256 | 78 | 12 |

Each search arm takes the top six by stars then destruction, breaks ties in proposal order, and selects by mean stars then mean destruction across 8101, 8102 and 8103. Seeds 8211–8213 score the selected strategy without further selection. Search observes simulator outcomes on the exact layout, so fresh seeds measure repeatability on a known map. The nearest-neighbor arm is the direct check of transfer without dev search. These numbers do not establish performance in the live game.

Across 240 fresh training-map raids the reactive teacher earned 2.42 stars, 91.58% destruction and 119 triples. Frozen plans earned 2.29 stars, 89.54% destruction and 98 triples. All 80 training winners and all 12 dev winners used electro dragons as their largest troop by housing. This limits the evidence for learning army composition. Test the value of alternate troop families and score finalists over more seeds before scaling GPU training.

## Which spell choices changed the outcome?

On each training layout, replay the frozen winner on seeds 8311 and 8312 with the chosen entry slot and a neighboring slot. At casts 1, 4 and 7, copy the state and run four distinct targets to completion. Every subsequent scheduled action stays fixed. The 960 decisions produced 3,840 continuations. They share trajectories, so gains across decisions cannot be added together.

| Entry condition | Decisions | Unique best | Improved stars over scheduled | Mean gain in stars with hindsight |
| --- | ---: | ---: | ---: | ---: |
| Original | 480 | 162 | 59 | 0.150 |
| Shifted one slot | 480 | 200 | 49 | 0.117 |
| Combined | 960 | 362 | 108 | 0.133 |

A different cast improved stars on 51 of the 80 layouts at least once. Of 362 unique wins, 356 distinct prompts remained after deduplication, with 230 retarget and 126 keep decisions. Six duplicates agreed. The export also contains 80 army and 80 plan demonstrations, 20,480 scored training candidates, and all raw forks with short future snapshots. The perturbation is a controlled change to the entry slot. No learned dynamics model or Inkling weights were trained.

## Reproduce from the repository root

Use a fresh output directory with the transfer train and dev inputs available. The first three commands use Modal CPU workers with Python 3.12 and the Modal 1.7.0 client. The remaining commands run locally. Completed blocks can be resumed with the same code and input files.

```sh
export PYTHONPATH="$PWD:$PWD/competition/raidbench/site/scripts"
out=/tmp/clashbench-expert
python -m competition.raidbench.expert_cpu "$out" initial
python -m competition.raidbench.expert_cpu "$out" improve
python -m competition.raidbench.expert_cpu "$out" branch
python -m competition.raidbench.expert_export "$out" --data
python -m competition.raidbench.expert_verify "$out"
python -m competition.raidbench.expert_verify "$out" --cases
for f in openings spells; do
  python -m competition.raidbench.strategy_training "$out/dataset/$f-sft.jsonl" --suite \
    --report "$out/$f.json" --out "$out/$f.yaml"
done
```

All 92 selected openings and 72 fresh dev replays (frozen and reactive) matched the original simulator. A deterministic sample of 32 alternative continuations also reproduced their decision prompts and terminal outcomes. The exporter checks every unchanged branch against its original uninterrupted trajectory. Aggregate scores, counts and dataset hashes are in [measurements/cpu-expert](measurements/cpu-expert).

All 516 supervised conversations matched the pinned Inkling inference prefix and answer grammar. Maximum lengths were 6,594 tokens for openings and 5,240 for spells, within the 8,192-token budget.
