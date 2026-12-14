# Compare full-budget drafts

Run from the repository root. This optional CPU-only experiment uses the strategic simulator. It leaves the default three-camp benchmark unchanged.

```sh
python3 -m competition.raidbench.strategy_curriculum \
  --family paired_rooms --seeds 0 --axes camp spells --out /tmp/raid-curriculum
```

1. **Choose the comparison.** Use `camp` for regular troops and discounted squads, `cc` for donated troops, `spells` for the home and donated spell mixes, `siege` for the siege choice, or `heroes` for heroes and pets. Each pair runs on the same map and battle seed, with a fresh copy of the same controller. Every field outside the selected group is identical.
2. **Choose the draft seeds.** The default uses each map seed as its draft seed. Use `--seeds 0 1 --draft-seeds 3 50` to cross two layouts with the same two draft comparisons. The first 61 draft seeds cover all 49 trainable troop types, 12 squads, 49 CC troops, 19 home spells, 18 donation-eligible spells, nine siege machines, six heroes and 12 pets across their respective comparisons. Both drafts fill 352 camp, 60 CC troop, 11 home spell, and four CC spell housing, plus one siege and four heroes with distinct pets. Coverage counts distinct options. It does not enumerate every legal composition or pet pairing.
3. **Read the evidence.** `scores.jsonl` records both drafts, both results, casts from each stock, remaining spells, and any changed spell quantity that never got used. The controller chooses the same map-dependent entry for both arms, deploys the available actors, and chooses spell targets from observations. For example, it casts Poison against visible defenders, waits for a fallen hero to cast Revive, and redeploys recalled units immediately. A documented static controller limits what the scores establish. A stronger operator may get a different ranking.
4. **Use the training files.** Strict wins on training families produce `train-preferences.jsonl` and `train-sft.jsonl`. Stars rank first and destroyed buildings break star ties. Exact ties and spell comparisons with unspent changed quantities produce no training row. Draft prompts receive the public scout and strategic rulebook only. Development and test families produce scores only. Published and reference fixtures are excluded. Use a separate output directory per invocation.

To check coverage and these safeguards, run `python3 -m unittest competition.raidbench.test_strategy_curriculum`.
