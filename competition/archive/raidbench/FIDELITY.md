# TH19 simulator fidelity audit

**December 10, 2026. The old teacher no longer clears these bases.** The November 16 TH19 patch introduced new defenses, a separate Guardian Shrine and limited wall upgrades. The old importer overwrote recorded defense modes. Its 47 triples on 60 dev raids describe the earlier simulator. They are unsuitable as evidence of strength in the live game.

## Fixed-policy experiment

Replay the same 12 previously selected dev strategies on seeds 9101–9105, preserving the draft, schedule parameters and targeting algorithm. A reactive controller chooses coordinates from the state it sees, so its individual casts can differ. No search or training occurred. The five seeds are reused for this comparison. Only the 12 dev layouts are scored. See [paired results](measurements/th19-fidelity/paired.json).

| Condition | Stars | Destruction | Three-star raids |
| --- | ---: | ---: | ---: |
| Previous simulator, archived | 2.78 | 98.01% | 47/60 |
| Updated defenses and mechanics, instant Electro Dragon windup | 1.63 | 73.30% | 3/60 |
| Same changes, one-second windup | 1.10 | 53.28% | 0/60 |
| v3 default, estimated 2.875-second windup | 0.35 | 38.61% | 0/60 |
| v3 with a fixed three-slot deployment | 0.58 | 45.36% | 0/60 |

All 60 default raids also ran through the ordinary Episode interface with identical outcomes. The controls vary one aspect of v3 at a time. The comparison with v2 changes many mechanics together. The drop does not measure accuracy or isolate a single cause. These plans were selected for v2 and send an entire troop family to one point. The spread control divides Electro Dragons among three neighboring entry slots in the same second and leaves the remainder at the original slot. No condition establishes the ceiling for v3.

## Evidence and corrections

| Evidence | Implemented | Remaining uncertainty |
| --- | --- | --- |
| [Supercell TH19 release](https://supercell.com/en/games/clashofclans/blog/release-notes/the-clash-of-titans-update-is-rolling-out/) and pinned Firecracker Tower revision 626944 | Corrected the rocket from 385 to 501.76 HP every 1.792 seconds, consistent with the rounded release figures. Added impact splash and rear sparks. Spiky Towers take a second to arm when a troop enters 11 tiles and return 9% on surviving max-level hits. Spell damage bypasses retaliation. | A one-tile impact, five-tile spray, 60-degree cone and linear spark falloff approximate the [described spray](https://clash-of-clans.1337wiki.com/firecracker-tower/). Some indirect damage paths lack an attacker identity. |
| [X-Bow balance notes](https://supercell.com/en/games/clashofclans/blog/release-notes/balance-changes-august21/), [Inferno](https://clash-of-clans.1337wiki.com/inferno-tower-home-village/) and [Tesla](https://clashofclans.fandom.com/wiki/Hidden_Tesla/Home_Village) | Preserved 25 explicit dual-domain X-Bows at 11.5 tiles, single-target Inferno lock and ramp, long-range Multi-Gear mode and Tesla concealment until proximity or 51% destruction. Added group displacement to Air Sweepers. | 21 dev X-Bows have no mode and default to ground. Eight unspecified Infernos use multi. Sweeper width and trigger sampling are approximate. |
| [Supercell Guardians](https://support.supercell.com/clash-of-clans/en/articles/guardians-2.html), [Logger](https://goblinsfarm.com/wiki/guardians/logger.html), [Smasher](https://goblinsfarm.com/wiki/guardians/smasher.html) | Preserved eight Loggers and three Smashers. Added piercing and pushback, splash, Smasher buffs, Longshot splash and defending heroes from banners. The remaining dev Shrine defaults to Longshot. | Hero levels are max assumptions. Patrol, leash, Smasher aura lifetime and Logger displacement are approximations. Equipment, defensive abilities and some shrine interactions remain incomplete. |
| [Spell Tower](https://clash-of-clans.1337wiki.com/spell-tower-home-village/) | Preserved two Poison and three Invisibility modes, with damage, slows, concealment and cooldowns. Added tower modes and banner locations to scout information. | Poison ramp and launch timing, Invisibility trigger ordering, Earthquake towers and some special crafting, mortar and cosmetic hall modes remain approximate or unmodeled. |
| [TH19 wall cap](https://supercell.com/en/games/clashofclans/blog/release-notes/the-clash-of-titans-update-is-rolling-out/) and [wall stats](https://goblinsfarm.com/wiki/buildings/wall.html) | On 350-wall layouts, 150 segments have 15,000 HP and 200 have 14,000. | The imports omit wall levels. A stable coordinate hash determines which 150 segments are upgraded across seeds. This is a legal max allocation, not a reconstruction of the player's levels. |
| [Electro Dragon announcement](https://supercell.com/en/games/clashofclans/blog/news/the-electro-dragon-is-here-to-wreak-devastation/), [wiki](https://clashofclans.fandom.com/wiki/Electro_Dragon?oldid=626672), [Super Dragon](https://clashofclans.fandom.com/wiki/Super_Dragon) | Delayed charge, mixed troop and building chains, 20% decay, five-target limit, footprint gaps, deterministic death lightning, Dragon and Super Dragon splash. Corrected six fractional air-unit ranges using the TH19 reference. | Death scatter, diagonal jumps, projectile travel and subsecond scheduling remain approximations. Simultaneous troop attacks resolve in list order. |

### Timing evidence

The [TH19 stat extract](https://github.com/GoblinsFarm/clash-of-clans-data) supports the 3.5-second repeat period. The [older community catalog](https://github.com/Sir-Teo/web-coc/blob/cd63a353e951b3fc0a25f71dc5b030b1a5b18be2/reference/characters/catalog.json) identifies its client as 18.400.21. It supplies a 625 ms recovery field and 128 ms chain delay. Subtracting recovery from the attack period gives the provisional 2.875-second windup. The same earlier catalog suggests a 2.5-tile random scatter, two-tile radius and 400 ms spacing. The level 10 damage comes from TH19, six strikes of 155 each. We use a seeded uniform disk and 1.1 seconds to the first bolt. This older evidence cannot confirm exact TH19 timing. The engine tracks fractional due times but still updates movement, decisions and most interactions once each second.

### Footage check

In [Apk Series Pro's TH19 war replay](https://www.youtube.com/watch?v=5_Sb-dipFnc), the first attack shows separate Electro Dragons on the left and lower-right edges with seven still available at 1:40 **remaining on the replay clock**. At 1:30 the Electro Dragon and Balloon reserves are exhausted and the main group is concentrated near the lower-left approach. By 1:24 another spell charge has been consumed. These are qualitative observations of a human deployment, not a timestamped damage trace or a matching dev layout. The full JSON interface now accepts simultaneous groups, with all placements validated before any troops are spent. Smaller staggered groups are also legal. The compact 31-integer baseline still schedules one group per troop type.

```json
{"type":"deploy_split","unit":"electro_dragon","groups":[{"side":"W","slot":3,"count":1},{"side":"S","slot":3,"count":1}]}
```

### What is actually verified

The [catalog check](measurements/th19-fidelity/catalog.json) compared 382 numeric fields across 156 matched entries in the local wiki-derived catalog and the 19.32.5 snapshot dated November 27. No differences appeared in those fields. The check covers selected HP, direct DPS, housing, trap triggers, damage and level columns where comparable. It skips ramp and burst DPS, ambiguous level numbering, missing values and four unmatched building rows. These sources may share underlying data. The cross-check does not validate whole raids, all secondary mechanics or pathfinding. Direct wiki API refresh returned HTTP 403 during this audit, so the existing revision-pinned tables were used alongside search excerpts, Supercell updates and the separate snapshot.

Before generating new training data, record matched friendly challenges on a known layout with explicit levels, modes, equipment and exact drop points. Start with one Electro Dragon and film deployment, first hit, target loss, chain order and death. Repeat with grouped and split attacks, then with the Sweeper and Firecracker Tower in range. Compare the timestamps and HP deltas on separate clips from those used to calibrate. No such matched live trace has been verified yet.

## Reproduce on CPUs

Use commit 9aea64f1 for the old rules and its existing development strategies from ROBUST.md. Keep the raw competition run files separate. The new cache stamp prevents accidental reuse of unversioned search blocks. The following commands run locally from the repository root. The catalog directory is the data subdirectory from the 19.32.5 Goblins Farm snapshot.

```sh
python3 -m competition.raidbench.fidelity_catalog /path/to/data
python3 -m competition.raidbench.fidelity_audit /path/to/dev-strategies.jsonl
python3 -m unittest competition.raidbench.test_th19_fidelity competition.raidbench.test_unified
```
