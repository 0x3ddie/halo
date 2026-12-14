# Central CC & Longshot

Play [@moyitch’s published TH19 base](https://goofygoblins.gg/base/KCbDwM5Yc8) offline from the repo root.

```bash
python3 -m competition.raidbench demo --family central_cc_longshot --policy west --seed 0 --out /tmp/central-cc
python3 -m competition.raidbench verify /tmp/central-cc/replay.json
```

Open `/tmp/central-cc/replay.html` to watch. Click a building tile to inspect its identity, footprint and remaining health. The companion `map.svg` shows all 500 placements, including the inactive traps and banners. For a manual raid, run `python3 -m competition.raidbench play --family central_cc_longshot --seed 0`.

## What the coordinates mean

The [fixture](data/central_cc_longshot.json) preserves the published list of objects in source order, including all 350 individual walls, modes, facings, and the Clan Castle garrison string. The site also encodes the layout as a 44×44 wall bitmask and grouped lists of objects. The [extractor](extract_goofygoblins.py) checks the two encodings before writing the fixture. These are two representations of one publisher’s data. We did not independently visit the base in the game.

The editor uses the low-x, low-y tile as each object's anchor. The map displays x increasing right and y increasing down. A building of size 3 at (18, 21) occupies x = 18–20 and y = 21–23. The source coordinates undergo no translation, rotation or rescaling. The [published editor catalog](https://goofygoblins.gg/_nuxt/ahRnpdv6.js) gives the sizes for all 52 placed object types. Together their footprints cover 1,274 distinct tiles with no overlaps or out-of-bounds placements. The [editor mode definitions](https://goofygoblins.gg/_nuxt/C4VJePMX.js) identify the Longshot variant.

| Landmark | Source anchor | Footprint | Simulator target |
|---|---|---|---|
| Town Hall | (3, 20) | 4×4 | (4, 21) |
| Clan Castle | (18, 21) | 3×3 | (19, 22) |
| Longshot shrine | (21, 21) | 3×3 | (22, 22) |

The placement SHA-256 is `678e56748f97bdaee240386973b6ea23f26d152801f2064a66cd54df83276ddb`. To check a fresh copy of the same public page, run the following. A changed placement digest denotes a different snapshot.

```bash
curl --fail --location 'https://goofygoblins.gg/base/KCbDwM5Yc8' -o /tmp/central-detail.html
python3 -m competition.raidbench.extract_goofygoblins /tmp/central-detail.html \
  --slug KCbDwM5Yc8 --title 'Central CC & Longshot' --output /tmp/central-layout.json
```

## What a raid measures

The simulator counts 97 structures toward destruction. The 350 walls can be breached. The 49 traps and four hero banners remain available in the source and blueprint and do not activate or earn destruction credit. The Clan Castle can be destroyed but its troops do not emerge. Longshot fires from its shrine in this simulator. Its 11-tile range comes from the editor. Its patrol, trigger and special behavior are omitted.

Building levels are absent from the publication. The [adapter](goofy_layout.py) assumes TH19-max editor stats where available, divides HP and DPS by 10 to match the troop scale, and applies the existing benchmark defense multiplier of 1.7 through the layout loader. The Cake-A-Pult uses fallback HP and the Revenge Tower uses fallback DPS. Wall health, damage mechanics and troop abilities are simplified. The engine checks the full building footprint for legal deployment and uses a single interior tile for pathing and attack distance. Buildings do not block troop movement. Five distinct free entry cells per side are sampled on the board perimeter. This restricts access on the west side, where the source places walls directly along the edge.

## First three runs

All three runs used seed 0 and 352 housing. Each replay was re-simulated and checked at every recorded frame. These are scripted diagnostic runs on one published base. They do not evaluate Inkling or predict live scores. The `published` split is excluded from training and generated-map test scores.

| Policy and army | Deployment | Stars | Buildings destroyed | Destruction | Simulated seconds |
|---|---|---:|---:|---:|---:|
| Fixed west, default mixed army | W2 (0, 8) | 0 | 12 / 97 | 12.371% | 42 |
| Opening search, same mixed army | S0 (1, 43) | 0 | 11 / 97 | 11.340% | 54 |
| Fixed west, 17 dragons and 6 minions | W2 (0, 8) | 0 | 9 / 97 | 9.278% | 37 |

The search policy compares 20 openings on a separate planning seed. Its chosen entry scored below fixed west on the evaluation seed. The air army was a separate attempt aimed at the west-side Town Hall. All three left it standing. See the [recorded runs](measurements/central-cc-longshot.json) for armies, entry slots and frame counts. Reproduce the air run by adding `--army competition/raidbench/data/armies/dragon_minion_352.json` to the fixed-west demo command.

This private research fixture credits the community builder. No game or publisher artwork is included. Retain attribution and check redistribution rights before a public release.

## Base Inkling raid

The [OpenRouter diagnostic](measurements/inkling-central-cc/README.md) records Inkling’s free draft, the two deployment decisions, both failed draft conditions, and the scripted comparisons.
