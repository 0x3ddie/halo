# TH19 friendly challenges on one reconstructed base

**No verified replay and copy-link pair was found.** These are measurements on a manual reconstruction. The simulator missed both recorded clears by large margins. The run does not isolate simulator error from reconstruction error.

[CLASHING ADDA’s stream](https://www.youtube.com/watch?v=UwCbW3C6toE&t=7471s) shows the defender attacking their own layout. [Tony's replay](https://www.youtube.com/watch?v=UwCbW3C6toE&t=8660s) shows the same central Town Hall, nearby Clan Castle, diagonal compartments and outer resource line. The [challenge leaderboard](https://www.youtube.com/watch?v=UwCbW3C6toE&t=8763s) confirms the two attacks, both three stars, taking 147 and 168 seconds. Both were among the top three of 50 attempts. This sample is biased toward successful attacks.

The stream description contained a CopyArmy link. It did not identify the layout. We also checked [published base views](https://www.youtube.com/watch?v=-QR-FyUqy6k&t=50s), [a single-base defense video](https://www.youtube.com/watch?v=8sISpCWhWZ0) and the [creator’s Legends layouts](https://www.youtube.com/watch?v=f5Fuu7uvriA). No verified link from those sources could be assigned to these challenges. An orientation search over 80 train and 12 dev maps using same-type landmarks found no close match.

## Results on the reconstruction

| Attack | Game | Mean simulated stars | Mean destruction | Absolute final error | No generated traps |
|---|---|---:|---:|---:|---:|
| Self, timing fit | 3 stars, 100% | 0.20 | 47.84% | 52.17 points | 56.70% |
| Tony, timing check | 3 stars, 100% | 0.00 | 31.96% | 68.04 points | 33.20% |

Ten main runs averaged 0.10 stars and 39.90% destruction. None matched the real star count. Five seeds per attack vary synthetic trap placement and simulation randomness. There is one layout, one fit attack and one subsequent check from the same stream. These are not ten independent real raids. Neither score is a percentage of game parity.

At 87 seconds Tony had destroyed 33% versus a simulated mean of 26%. At 131 seconds the gap grew to 79% versus 32%. All five simulated attacks finished within 129–136 seconds. In four of five self-attack runs the Warden was unavailable at the planned Tome activation. Inspect hero survival and main-group movement before changing damage values.

## Method and limits

1. [Manual annotations](data/friendly_th19.json) contain 14 damage checkpoints, video times, estimated building centers and wall paths. Some elapsed times are interpolated from video time. Tony's replay switches speed, so use the on-screen countdown. Pixel coordinates are relative to the game crop. Building positions are projected onto 44×44 tiles and snapped to avoid overlap. Of 97 estimated centers, 40 moved during snapping, by up to 7.62 tiles. The reconstruction has 254 wall cells out of 350 expected.
2. [Attack scripts](friendly.py) use the visible roster and deployment waves. Each fills 352 camp spaces. Unit identification, spells, hero equipment, level scaling, directions, garrison and siege cargo are uncertain. The probes use catalog levels, assumed pets and defenses, two defending Ice Golems, two Witches and six Archers, and no attacking siege cargo. Traps use synthetic placements. Drop times and edge slots are approximate. The one-action clock serializes simultaneous drops. If the Warden is unavailable the script waits and records the skipped action.
3. Fit a common spell and Tome timing offset on the first raid only. For 0, −2 and +2 seconds the mean absolute checkpoint errors were 16.43, 16.97 and 18.28 percentage points. Zero won. No combat constants were changed. Applying that choice to Tony gave 23.77 points of checkpoint error. The no-trap control retained defensive buildings including Teslas. It gives one sensitivity check, not a bound.
4. Run `python3 -m competition.raidbench.friendly` from the repo root for per-seed JSON. Run `python3 -m unittest competition.raidbench.test_friendly` for checks. Both use only the reconstructed board. No training, GPUs or test layouts are required.

To turn this into a matched evaluation, obtain an exact export or identifiable publisher coordinates plus the copy link, a full replay with army and equipment, and the defending garrison. Include failed attacks and hold out entire bases. A layout ID by itself does not supply tile coordinates to this loader.
