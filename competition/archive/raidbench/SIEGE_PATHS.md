# Town Hall-bound siege machines

The Log Launcher, Wall Wrecker and Battle Blimp keep heading for the Town Hall's recorded footprint, even if troops have already destroyed it. Reaching the footprint opens the machine and releases the remaining Clan Castle payload once. The others use their own targets or deployment behavior.

| Machine | Max-level behavior in the simulator |
| --- | --- |
| [Log Launcher](https://clashofclans.fandom.com/wiki/Log_Launcher) | Fires every 3 seconds while advancing. A log deals 690 per building or 2,760 per wall on its line, up to 20 tiles or four buildings. A separate 1-tile impact deals 3,600 to buildings and units or 14,400 to walls around the machine. It retains the 156 HP-per-second decay. |
| [Wall Wrecker](https://clashofclans.fandom.com/wiki/Wall_Wrecker) | Encounters the first intact obstacle in its route, then rams it. Each hit deals 871 to a building or 8,710 to a wall at a 1.3-second interval. It resumes its route once the obstacle falls. |
| [Battle Blimp](https://clashofclans.fandom.com/wiki/Battle_Blimp) | Flies over intact structures and walls and looks for targets underneath its swept path. Its bombs hit for 450 every 1.5 seconds when there is a target. Destruction deals 1,200 to a building or grounded defender directly underneath. |

The simulator tests log collisions against actual building footprints. A four-tile building is one building for the hit limit. The wiki describes a four-building limit, which this implementation interprets as excluding wall segments. Walls beyond the fourth building survive the log. Logs use a zero-width ray, instant travel and the recorded grid coordinates. Wall Wrecker collateral and splash beyond contact for Blimp death damage are omitted because the consulted tables did not specify their radii. The Blimp's point selection and the three machines' tile-by-tile motion are approximations. The exact revision, stats and supplemental sources for each machine are in the [combat catalog](data/troop_combat.json).
