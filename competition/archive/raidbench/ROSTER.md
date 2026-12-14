# Legacy Town Hall 19 camp troops

These profiles reproduce v1 recordings. For new drafts, use the [strategic rules](STRATEGY.md) and [revision-pinned Fandom combat statistics](COMBAT_SOURCES.md).

The catalog includes 49 individual troop types available for selection at a fully upgraded Home Village on December 6, 2026. The benchmark assumes every required building, research level and regular Super Troop variant is unlocked. A chosen army must still fit **352 camp spaces**, four level-14 camps of 88. Clan Castle reinforcements have a separate 60 spaces in the game and are excluded from this camp.

| Category | Count | Included |
| --- | ---: | --- |
| Barracks | 19 | All regular Elixir types through Meteor Golem |
| Dark Barracks | 13 | All regular Dark Elixir types through Ruin Witch |
| Super Troops | 17 | Permanent variants, including Sneaky Goblin, Rocket Balloon, Inferno Dragon and Ice Hound |
| Squads | 12 | Separate reference table with their component troops and level-three housing discounts |

`ROSTER[slug]` gives the housing cost, simulation HP, damage or healing rate, range, movement speed, ground or air domain and targeting role. `DEFAULT_ARMY` is one mixed, legal 352-space loadout. `validate_army(army)` accepts a dictionary of individual troop slugs and positive integer counts, and returns the housing used. It rejects over-budget armies, unknown types and more than two distinct Super Troop types. A Super Troop can share an army with its regular version.

## Fidelity

* **Game facts.** Individual names and housing costs use Goblins Farm’s [troop data](https://github.com/GoblinsFarm/clash-of-clans-data/blob/25ebfb777bf7aab497fc23873bc3fc2298f4cc39/data/troops.json), from game build 19.32.5, read November 27, 2026. The camp limit is recorded in their [Town Hall capacity table](https://goblinsfarm.com/blog/army-camp-space-by-town-hall.html). Supercell documents [the two-type Super Troop limit](https://support.supercell.com/clash-of-clans/en/articles/what-are-super-troops-3.html), with a temporary event exception. This benchmark uses the regular limit.
* **Simplified combat.** HP and rates use the source’s highest listed profile divided by ten. The exceptions are Furnace and Ruin Witch, whose rates and ranges approximate the contribution of their summons. Healer and Druid have healing rates. Roles are broad preferences and movement speeds are chosen for the simulation. Targeting overrides, spawn timing, auras, transformations, charges, delayed attacks, death effects, level progression and cloaking are not encoded in these profiles. A name in the roster does not imply its complete in-game behavior.
* **Squads.** `SQUADS[slug]` is a separate pair containing the discounted housing and a dictionary of member counts. A reference entry alone does not grant a squad ability or enable deployment. [Supercell’s November release notes](https://supercell.com/en/games/clashofclans/blog/release-notes/the-clash-of-titans-update-is-rolling-out/) list every group, composition and ability. Heroes, pets, spells, Siege Machines, summoned units and seasonal troops are separate from individual camp troops. They do not use this catalog. See the [December schedule](https://supercell.com/en/games/clashofclans/blog/news/the-winter-hunt-has-begun/) for temporary event units.

## Attribution

Source data by [Goblins Farm](https://goblinsfarm.com/wiki/), published under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) for its data layout. This implementation selects camp troops, uses new identifiers and converts values for an independent, offline simulator. Clash of Clans and related game identities belong to Supercell. This material is unofficial and is not endorsed by Supercell. See the [Supercell Fan Content Policy](https://supercell.com/en/fan-content-policy/). No game binary, artwork, or online play is used here.
