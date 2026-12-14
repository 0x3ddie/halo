# TH19 replay calibration

**Eight seconds of Grand Warden protection fits both validation raids.** The average distance to the midpoint of each observed window is 0.42 seconds. Full-raid accuracy is unknown.

[APK Series Pro’s TH19 Electro Dragon replays](https://www.youtube.com/watch?v=5_Sb-dipFnc) supply four raids from one edited video. [The annotations](data/th19_replays.json) include 41 readings of the replay clock, damage and stars, four gold protection windows and one isolated dragon sequence. No video frames are redistributed. The split is by raid within a single upload. It does not establish generalization to other creators, strategies or patches.

| Raid | Use | Visible protection interval in seconds | Midpoint | Error at 8 s |
|---|---|---:|---:|---:|
| [1](https://www.youtube.com/watch?v=5_Sb-dipFnc&t=54s) | Fit | 7.03–8.27 | 7.65 | 0.35 |
| [2](https://www.youtube.com/watch?v=5_Sb-dipFnc&t=169s) | Fit | 7.45–8.28 | 7.87 | 0.13 |
| [3](https://www.youtube.com/watch?v=5_Sb-dipFnc&t=319s) | Validation | 6.19–8.26 | 7.22 | 0.78 |
| [4](https://www.youtube.com/watch?v=5_Sb-dipFnc&t=410s) | Validation | 7.44–8.68 | 8.06 | 0.06 |

## How to reproduce

From the private repo root run `python3 -m competition.raidbench.calibration`. Run `python3 -m unittest competition.raidbench.test_calibration` for the regression checks. The probes construct a small board in memory. They require no benchmark maps, model calls or GPU.

Video times use the player clock on continuous sections where the replay timer decreases at about one second per video second. HUD times count down to the end of the replay. They do not measure time since the first deployment. Each transition is bounded by two sampled frames. Subtract the latest onset from the earliest expiry for the lower bound and the earliest onset from the latest expiry for the upper bound. Timestamp decimals locate samples. They do not imply millisecond precision. Golden highlights are a proxy for protection. Visual fading, occlusion and unseen equipment levels limit accuracy.

The mean of the first two midpoints is 7.7575 s. Rounding to the one-second decision clock gives 8 ticks. A stationary ally takes a damage probe every tick. Its first HP loss occurs at tick 8. The previous ruleset omitted the ability, equivalent to zero protected ticks. The 7.64 s baseline midpoint error measures that omission. It says nothing about changes in stars or destruction.

[Supercell’s balance notes](https://supercell.com/en/games/clashofclans/blog/release-notes/welcome-to-lets-get-crafty-update/) increased duration by 0.2 s. [The November equipment table](https://keepwatch.gg/equipment/eternal-tome) lists 8.2 s at level 18, also consistent with all four windows. The footage cannot resolve that fractional difference reliably.

## Simulator scope

In strategic ruleset v4, deploy the Grand Warden and submit `{"type":"eternal_tome"}` once when `eternal_tome.available` is true. The action consumes one decision. Nearby deployed allies and the Warden are protected from ordinary damage. Targets remain visible. The simulation assumes a 10-tile radius at activation, checks departures at tick boundaries and allows one second of grace after leaving, following the [Tome description](https://clashofclans.fandom.com/wiki/Eternal_Tome). Radius, membership, exceptional damage, movement and AI were not measured here. Existing fixed plans need an explicit activation to benefit. Historical scores remain v3.

[Right-flank check](https://www.youtube.com/watch?v=5_Sb-dipFnc&t=32s). One Electro Dragon appears and a gold mine falls 2.48–3.31 s later. An adjacent collector falls another 4.55–5.38 s later. The reconstructed scene assumes an in-range spawn, two 3×3 buildings and no interference. The existing 2.875 s release destroys the mine by tick 3. At center spacings of 5, 6 and 7 tiles the next collapse takes 5, 5 and 6 s respectively. Spacing is a sensitivity check. One clip cannot identify the true geometry or separate charge time from animation and movement. The dragon constants remain unchanged.

## What would establish full-raid accuracy?

Record 1× friendly challenges with an export of the same layout including trap positions and defense modes, troop and equipment levels, garrison, drop coordinates and action times. Reserve entire unseen layouts and players for validation. Replay the recorded actions without changing them. Compare damage at matched elapsed times, final percentage, stars and time to key building losses. The 41 HUD readings are reference observations only. No unseen deployments or hidden defenses were inferred to reproduce the final scores.
