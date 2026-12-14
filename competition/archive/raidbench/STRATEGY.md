# Learning to draft a TH19 army

**TH19 update, December 10.** See the [v3 fidelity audit](FIDELITY.md) for current combat rules and replay results. Earlier scores and training labels use the previous simulator at commit `9aea64f1`.

From the repository root, run `python3 -m competition.raidbench strategy`. Open `/tmp/raidbench-strategy/replay.html`. This uses a scripted controller and makes no network calls. Provide `--loadout path.json` to try a different composition. The model and the simulator validate the same loadout and use the same versioned combat profiles.

## What a player can choose

| Reserve | Rules for this benchmark |
|---|---|
| Camps and squads | 352 spaces, 49 individual troop types, 12 discounted squads and at most two trained Super Troop types. A squad deploys in one action. |
| Clan Castle | 60 separate reinforcement spaces. Choose camp troops at the maximum allowed donation level. The same attack and healing profiles govern donated troops. |
| Spells | 11 home spell spaces and 4 donated spaces. All 19 permanent spells have stat cards and cast actions. The donation table lists 18. Heroic remains home-only in this benchmark until its donation eligibility is verified. Revive requires a hero. |
| Siege | Choose one of 9 machines to field. Deploying the Clan Castle directly uses the reinforcement slot. A deployed machine can release its passengers. Barrel machines can drop individual passengers. |
| Heroes and pets | Up to 4 of 6 heroes. Each may take one distinct pet from 12. The profiles use base hero statistics with no equipment bonuses. |

[Clan Castle statistics and donation table](https://clashofclans.fandom.com/wiki/Clan_Castle) · [combat source revisions](COMBAT_SOURCES.md) · [spell rules](SPELL_COMBAT.md) · [siege behavior](SIEGE_PATHS.md)

## What the model sees

The draft prompt contains the scouted building footprints and stats, every wall and legal deployment tile, capacity limits, and compact cards for every draftable category. Each troop row distinguishes damage per hit, attack interval, DPS, healing, range, movement, targets and housing. The model can inspect a complete card for revision-linked numbers, special attacks and known omissions before committing. Looking up a card does not advance the clock. During play it sees the field, active spells, surviving units, revealed defenders, and its remaining reserves. It never receives the map family, random seed, future outcomes or hidden trap positions. A Giga Bomb is visible under the game rules.

Use a served model to scout, draft and deploy:

```bash
python3 -m competition.raidbench strategy --model "$SERVED_MODEL" --endpoint "$MODEL_BASE_URL" --out /tmp/inkling-strategy
```

For a remote HTTPS endpoint the client reads `RAIDBENCH_API_KEY`. There are no substitute expert actions for invalid model decisions. The same public prompt builder is used for training examples. The old saved 8/97 Inkling run uses v1. Never compare its score directly with a v2 episode as a measurement of improvement.

## Ground truth and limits

For combat numbers, use the pinned English Fandom Home Village table rows. For map geometry, use the publisher's original coordinates. Central CC & Longshot does not report every building or troop level, so the benchmark assumes permanent, fully upgraded TH19 profiles and no temporary supercharges. The source labels an Inferno as multi-target and an X-Bow as ground-mode. The Clan Castle codes decode to one Ice Hound, two Minions, one Archer and one Inferno Dragon. Defenders only become visible to the attacker when activated. Values do not use the legacy 1/10 scale or its defensive damage factor. A level-9 Super Witch strikes for 357 every 0.7 seconds, averaging 510 DPS. A level-20 wall has 15,000 HP.

Source tables establish statistics. They do not establish exact live raid outcomes. This simulator uses discrete tile movement, one decision per second and ordered combat resolution. Some projectile paths, splash, ground fire, trap displacement and special abilities are simplified. Hero equipment, seasonal/event bonuses and full live-client physics are outside this version. Each spell, siege and specialty card separates source data from simulated behavior. Test tactical claims against held-out raids before reporting a result.

## Measuring composition

```bash
python3 -m competition.raidbench.strategy_learning --seeds 0 1 --out /tmp/raidbench-composition
```

The exporter scouts full-size generated boards and tries three armies on the **same map, seed, deployment policy, siege, CC and spell reserves**. Each camp uses exactly 352 housing. It ranks by stars and then destruction. Ties create no preference. A unique best draft produces one supervised example. `train-sft.jsonl` contains conversations, `train-preferences.jsonl` contains chosen/rejected draft pairs, and `scores.json` records the outcomes. Only the three training families can produce labels. Dev and test families produce diagnostic scores. The original published layout stays separate. The labels measure composition under this particular controller. They do not establish an optimal army.

Static cards are a reference. Learning requires training on outcomes, then comparing base and trained checkpoints with the same information and sampling settings on unseen layouts. The stronger claim is a model selecting different successful armies for different bases, beyond a fixed best-army baseline. No post-trained checkpoint is claimed here.

### Verified smoke experiment

The [24 map/seed comparisons](measurements/strategy-v2/composition-scores.json) contain 72 scripted episodes over seeds 0–3. The air army won 21 comparisons and the Witch/Yeti army won three. On the training family Central Keep, the air army earned two stars at seed 0 to the Witch/Yeti army's zero. At seed 2 the Witch/Yeti army earned two stars to the air army's one. All three candidate armies have identical camp housing and support reserves. The imbalance is a meaningful fixed-army baseline for future work.

These runs produced 36 strict preference pairs and 12 unique-best supervised examples from training maps only. All 12 complete conversations fit the shipped Inkling recipe's 8,192-token limit, including the assistant's final draft. See the [training preflight and Halo configuration](STRATEGY_TRAINING.md) and [experiment summary](measurements/strategy-v2/summary.json). This dataset verifies the training interface. Measuring learned strategy and live-game fidelity requires separate evaluations.

Use the [full-roster draft curriculum](CURRICULUM.md) to vary camps, Clan Castle troops, spells, siege machines and hero/pet pairings independently on the same layout.
