# TH19 squad draft

The strategic rules use level 3 for all 12 permanent squads. Each squad has a fixed composition. Its members inherit their regular troop research levels. The discounted cost is charged once per squad copy in the same 352-space camp as individually trained troops. The donated Clan Castle reserve cannot contain squads.

The [official release table](https://supercell.com/en/games/clashofclans/blog/release-notes/the-clash-of-titans-update-is-rolling-out/) establishes the roster, the one-tap deployment, donation restriction and level-2 ability unlock. Each entry in [the squad catalog](data/squad_combat.json) includes the exact Fandom revision used for its composition, unlock level, level-3 ability strength and housing. To independently reproduce the catalog, run `python3 -m competition.raidbench.build_squad_catalog --out /tmp/squads.json` with network access and Requests and Beautiful Soup installed. The command rejects a changed article revision so a later balance patch cannot silently change an experiment.

| Squad | Members | Camp spaces | Level-3 ability |
|---|---|---:|---|
| Barch | 15 Barbarians, 15 Archers | 15 | At most 5 members hit by a single splash strike |
| Giant Wizard | 3 Giants, 5 Wizards | 25 | At most 4 members hit per splash strike |
| Wall Breaker | 5 Wall Breakers | 8 | Invisible for 4 seconds |
| Minion | 8 Minions | 12 | At most 2 members hit per splash strike |
| Balloon | 4 Balloons | 16 | 20% less trap damage |
| Golem Witch | 1 Golem, 4 Witches | 55 | At most 2 members hit per splash strike |
| Hog Rider | 12 Hog Riders | 48 | 40% less trap damage |
| Miner | 10 Miners | 48 | 40% less trap damage |
| Healer | 1 Balloon, 5 Healers | 70 | Invulnerable for 3 seconds |
| P.E.K.K.A Titan | 1 P.E.K.K.A, 1 Electro Titan | 44 | Members focus on the same target |
| Dragon | 2 Dragons, 2 Dragon Riders | 85 | Invulnerable for 3 seconds |
| Baby Dragon | 3 Baby Dragons | 24 | Members of the same deployment can rage together |

Each deployed copy has a separate identity. Nearby Baby Dragons from a different squad or an ordinary deployment still suppress Tantrum. Splash caps apply separately to each squad struck by the same impact and include the primary victim. Non-squad troops retain their normal behavior.

The game has custom formations and staggered releases. The benchmark initially places members together at the chosen legal entry, so a squad's fine-grained spacing, delays and resulting first target locks can differ from the game. Trap Sense modifies damage only for traps modeled by the environment. No immunity to unmodeled traps or other attacks is implied.
