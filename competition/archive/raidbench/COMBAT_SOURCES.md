# TH19 combat statistics

The strategic environment reads [89 pinned profiles](data/troop_combat.json) offline. The primary sources are the English Clash of Clans Wiki's Home Village statistics tables on Fandom, retrieved December 7, 2026 through its public MediaWiki API. Each profile links to its article and the exact revision used. For units with Clan Capital or Builder Base variants, the source is the underlying Home Village article. No Fandom artwork or article prose is needed at runtime.

| Group | Profiles | What the values describe |
| --- | ---: | --- |
| Camp troops | 49 | Maximum permanent TH19 research, including permanent Super Troops. The same stat cards apply to Clan Castle reinforcements at that level. |
| Siege machines | 9 | Direct attack, multi-part attacks, barrels or spawned units depending on the machine. |
| Summoned units | 13 | Skeleton, Big Boy, Firemite, Yetimite, Electromite, Golemite, Lava Pup, Ice Pup, Bear, Ruin Knight, Super Hog, Super Rider and Meteormite. |
| Heroes | 6 | Maximum TH19 base statistics without equipment modifiers. |
| Pets | 12 | Maximum TH19 statistics and the named ability or effect columns published by the wiki. |

## Reading a stat card

Hitpoints and damage are in game units. The regular fields distinguish damage per second, damage per hit, attack interval, healing per second, and healing per pulse. Movement speed is in the wiki's movement units. Attack range is in tiles. A missing numeric value is `null`. Source-specific text or ranges remain in `wiki_constants` and `wiki_level_stats`. Those maps retain special columns such as the [Inferno Dragon's lock-on tiers](https://clashofclans.fandom.com/wiki/Inferno_Dragon/Home_Village), the [Electro Titan's aura](https://clashofclans.fandom.com/wiki/Electro_Titan), the [Ice Hound's different pup counts on offense and defense](https://clashofclans.fandom.com/wiki/Ice_Hound) and the [Sky Wagon's barrel payload](https://clashofclans.fandom.com/wiki/Sky_Wagon). A number in a reference card does not establish that a given simulator implements the effect.

The [Super Witch](https://clashofclans.fandom.com/wiki/Super_Witch) has 510 direct DPS and hits for 357 every 0.7 seconds at level 9. [Big Boy](https://clashofclans.fandom.com/wiki/Super_Witch/Big_Boy) has a distinct 700-damage hit every 2 seconds. A [Ruin Witch](https://clashofclans.fandom.com/wiki/Ruin_Witch) uses her vacuum while defending. Her offensive direct DPS is zero. Her Ruin Knights have their own hitpoints and attacks. A [Furnace](https://clashofclans.fandom.com/wiki/Furnace) produces Firemites and has no direct hit. For disposable units, use the impact and death columns as applicable. For bursts, apply the published per-projectile timing and burst counts. Multiplying a nominal DPS by a burst interval does not recover an individual hit.

The default assumption for donated troops is a fully upgraded TH19 recipient and max-level reinforcements. The catalog also includes [504 lower-level records](data/combat_levels.json.gz) for camp troops, siege machines and summons, excluding starred event-only profiles. For a scripted barrel, pass the wiki's payload level to `combat_at_level(slug, level)`, e.g. `combat_at_level("balloon", 12)` for a max-level Sky Wagon. Hero equipment, limited-time transformations, temporary camp troops and troops from other game modes are outside the catalog. The Grand Warden can use either movement layer on offense. His default profile is ground.

## Evidence and reproducibility

The wiki is a community source. Its values can differ from rounded game exports. The profile uses the wiki's value where the two differ, and does not silently fill uncertain damage amounts. For example, the Stone Slammer retains the wiki's uncertainty for its second hitbox. Some articles omit the target domain or range in their statistics table. A field marked `pinned_game_data` uses the [Goblins Farm export of game build 19.32.5](https://github.com/GoblinsFarm/clash-of-clans-data/tree/25ebfb777bf7aab497fc23873bc3fc2298f4cc39/data). An entry's `data_sources` identifies derived or supplemental values, including a hit calculated from a rounded initial DPS or an effective interval derived from damage per hit and DPS. Movement layers are categorical classifications. [Supercell's siege machine reference](https://support.supercell.com/clash-of-clans/en/articles/siege-machines-3.html) confirms siege machines' blanket spell immunity. This flag does not imply immunity to hero equipment or every defense effect.

With Python, `requests` and `beautifulsoup4` installed, run the extractor from the repository root. It writes the level sidecar beside the requested output.

```sh
mkdir -p /tmp/raidbench-combat
python3 -m competition.raidbench.build_combat_catalog --out /tmp/raidbench-combat/troop_combat.json
python3 -m unittest competition.raidbench.test_combat_catalog
```

Source facts and attribution are preserved separately from the original simulator code. Clash of Clans belongs to Supercell. This unofficial research environment is not endorsed by Supercell.
