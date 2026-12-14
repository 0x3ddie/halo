# Strategic trap rules

The model can read the [revision-pinned trap data](data/trap_combat.json) before the raid. It cannot see a map's hidden trap placements. The Giga Bomb is visible while scouting in the game and the simulator. A sprung trap then exposes its type, location, time and state. Traps give no destruction credit. Custom layouts without trap placements have none. The synthetic training and evaluation families use their own seeded, non-overlapping trap inventory. The generator reserves every occupied building and wall tile and excludes the deployment border.

| Trap | Max TH19 rule |
|---|---|
| Bomb | Ground trigger at 1.5 tiles, 200 damage in 3 tiles after a roughly 1.5-second fuse. The article summary also says 1 tile; the benchmark follows the table. |
| Giant Bomb | Ground trigger at 2 tiles, 490 damage in 4.2 tiles. |
| Air Bomb | Triggers within 4 tiles, 450 splash damage in 3 tiles centered on the selected aerial target. |
| Seeking Air Mine | Triggers at 4 tiles, 3,350 damage to one eligible air target. Small flying troops below 5 housing cannot draw it. Airborne heroes, pets and siege machines are eligible. |
| Giga Bomb | Visible, needs 18 housing in 3.5 tiles. A second later it deals 1,400 damage in 4.5 tiles to ground and air. |
| Spring Trap | Ejects one regular ground unit of up to 18 housing. Heavier units take 1,500 damage. Heroes, pets and siege machines take half. |
| Tornado Trap | 3-tile trigger and damage radius, 55 total damage across 7 seconds. The per-second table rounds this to 8. |
| Skeleton Trap | Four source placements on Central CC are air mode. Each triggers within 5 tiles and spawns six level-2 skeleton defenders of that mode. |

The map provides placements and modes, while the ruleset assumes fully upgraded traps. Collision and fuses run on the simulation's one-second clock. Air projectile travel, knockback, spring stun and tornado displacement are outside this version. Unverified trigger weights for actors without a housing value count as zero toward the Giga Bomb threshold. When an area blast lands, the squad's per-impact splash cap is applied before per-member Trap Sense damage reduction. A spring ejection is distinct from taking damage.
