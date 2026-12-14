# Published base defenses

**TH19 update, December 10.** See the [v3 fidelity audit](FIDELITY.md) for current combat rules and replay results. Earlier scores and training labels use the previous simulator at commit `9aea64f1`.

The Central CC & Longshot layout records two Spell Towers, five defensive Builder's Huts, two Firespitters and two Air Sweepers. All eleven buildings keep their published positions and their own health. The separate B.O.B's Hut has no weapon or repair worker at its recorded level-one profile.

## Rage towers

Both towers omit a spell selection. The [Goofy Goblins editor](https://goofygoblins.gg/_nuxt/C4VJePMX.js) lists Rage as the default mode. The [pinned Fandom Spell Tower table](https://clashofclans.fandom.com/wiki/Spell_Tower?oldid=626656) supplies a 9-tile activation radius, a 1.2-second dwell for one attacker, a 5-tile effect radius, 18-second duration, 60% damage bonus and 70-second recharge. [Supercell's TH16 notes](https://supercell.com/en/games/clashofclans/blog/game-updates/december-2023-town-hall-16/) confirm the reduction from 90% to 60%.

A live, visible attacker must meet the dwell requirement. A loaded tower also casts on destruction. Overlapping auras do not multiply the bonus. The buff applies to direct defensive building attacks and defending troops in range. The simulation tests building footprints against the aura and units by center. It observes movement once per second. For example, an attacker first observed at time zero can trigger the tower at second two. A disabled tower pauses recharge. The duration of an already-active aura is unaffected by destruction of its tower.

The simulator does not increase defending troop speed or Battle Builder repair from defensive Rage. Fandom confirms that defensive Rage also speeds up builders, but the exact current boost to repair is unclear in the consulted sources. Poison, Invisibility and Earthquake modes are inactive; if supplied, the observation explicitly identifies their omitted mode.

## Builder repairs

Each level-nine [Builder's Hut](https://clashofclans.fandom.com/wiki/Builder%27s_Hut?oldid=626797) retains its gun. Its [Battle Builder](https://clashofclans.fandom.com/wiki/Builder?oldid=625828) can walk to a damaged structure within seven tiles of the hut. It repairs 75 HP per hit every 0.75 seconds, up to the target's original maximum HP. The builder keeps that target until full, destroyed or hidden, cannot repair walls or rubble, and stops when its own hut falls.

The published contributions for multiple builders on one target are 100%, 100%, 90%, 90% and 70% in order. The simulation uses a stable order for simultaneous assignments. It chooses the nearest eligible building when multiple targets need repair, models straight-line travel at 20 movement units (2.5 tiles per second) to the target footprint, and starts repairing on a subsequent tick. It does not model the individual worker as a separately targetable unit. Freeze pauses work using the hut's position and hidden structures cannot be selected. Exact worker pathing, poison debuffs and startup animations are omitted.

## Facing

The [layout fixture](data/central_cc_longshot.json) lists directional angles in map coordinates, with x increasing right and y increasing down. The [editor's targeting and cone definitions](https://goofygoblins.gg/_nuxt/C4VJePMX.js) and [geometry code](https://goofygoblins.gg/_nuxt/ahRnpdv6.js) specify the default −90° angle, the arc width and the `cos/sin` conversion.

| Building | Source tile origin | Facing | Acquisition sector |
| --- | --- | ---: | ---: |
| Air Sweeper | (25, 31) | 225° northwest | 105° |
| Air Sweeper | (25, 11) | 135° southwest | 105° |
| Firespitter | (20, 31) | 270° north, editor default | 150° |
| Firespitter | (20, 11) | 90° south | 150° |

The [Firespitter article](https://clashofclans.fandom.com/wiki/Firespitter?oldid=626611) describes a roughly 150° sector. The [Air Sweeper article](https://clashofclans.fandom.com/wiki/Air_Sweeper?oldid=626043) gives differing descriptions of its acquisition sector, tracking rotation and puff width. The simulator uses the publisher's explicit 105° sector for target acquisition. These angles apply from the geometric footprint center. Individual gust width, aiming delay, projectile spread and piercing remain approximations.
