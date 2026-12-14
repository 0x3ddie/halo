# Layout provenance and held-out families

## Reference

`get_layout("reference", 0)` loads the geometry in `data/base_th19.json`. This is a simplified, manually transcribed fixture for **COCWarBase's TH19 War Base 5**, attributed to AB Ankit in the [layout index](https://th19bases.com/th19-base-layouts/upper-hall-war). The [publisher's original base page](https://cocwarbase.com/coc-base/th19-war-base-5-upper-town-hall-and-staggered-inner-compartments/) gives the dated description, screenshot and share link. The [in-game layout](https://link.clashofclans.com/en/?action=OpenLayout&id=TH19%3AWB%3AAAAADAAAAALh53mBR-Y5rnRxAHJHP7i4) has identifier `TH19:WB:AAAADAAAAALh53mBR-Y5rnRxAHJHP7i4`.

I inspected the [1280 × 720 reference image](https://img.th19bases.com/s_4q4k6h1y5b716g/th19-upper-hall-war.a4c94de7ee.webp) and compared the landmark identities with the publisher's notes. The fixture records 33 selected building centers and 146 wall cells on a 25 × 25 square grid. Coordinate (0, 0) is the upper vertex of the isometric view. Increasing x moves down-right in that view and increasing y moves down-left. The simulator's north and west deployment edges therefore meet near the picture's top point.

| Landmark visible in the source | Approximate simulator cells (x, y) |
|---|---|
| Upper Town Hall and central Clan Castle | (6, 6) and (12, 14) |
| Upper-left and lower-right Firecracker Towers | (5, 14) and (16, 13) |
| Upper, left-inner and lower Inferno Towers | (3, 3), (6, 12), (17, 17) |
| Elixir storages, two near the bottom point | (4, 12), (17, 3), (19, 20), (20, 19) |
| Upper Hall enclosure and staggered lower rooms | See wall cells in the fixture, including the large mid-right opening |

The geometry was drawn by reversing the isometric view, snapping building centers and major wall runs to coarse grid cells, and straightening the edges of rooms. Three wall cells that coincided with building centers after snapping were removed. Additional defensive and resource buildings use broad simulator categories from their appearance. Some original structures are omitted. Hit points, range, targeting, damage rates, building footprint, trap behavior and the lack of a Castle garrison are simulator decisions. No client or private game data was decoded. This fixture has no validated correspondence to real game scores. The exact spatial coordinates cannot be recovered from the share URL alone.

No screenshots, game artwork, or source-site text are bundled. Links identify the source for inspection. No license to redistribute its art or other publisher assets is claimed. This project is unofficial and has no endorsement from Supercell or the base creator.

## Difficulty calibration

`get_layout()` multiplies defensive damage per second by 1.7 for every layout, including the reference. The reference JSON and the unscaled profile table retain their original values. The observation reports the scaled value that the simulator uses. Troop stats, defense HP and range are unchanged. This multiplier sets the difficulty of the benchmark and has no intended interpretation as an official TH19 stat.

Before adding Firecracker splash, an initial check on five training/development layouts found that a fixed west-edge deployment three-starred all five with the original damage. With the multiplier it averaged 1.8 stars on those same layouts. The test split was excluded when selecting the multiplier.

The official [TH19 release notes](https://supercell.com/en/games/clashofclans/blog/release-notes/the-clash-of-titans-update-is-rolling-out/) describe impact splash plus a spark spray for Firecracker Towers. The simulator represents impact splash only. A Firecracker Tower deals its full single-target damage and half of that damage to every other eligible unit within 1.5 cells of the impact, including units that share the same cell. The radius and fraction are simulator choices. Other defenses damage one target each. Units on the same cell can overlap.

For a separate development diagnostic using the final splash rules, six `split_keep` layout seeds (0–5) paired two policies on identical armies and evaluation tie-break seeds (1000–1005). Both deployed all troops of one type every second, in the insertion order of `DEFAULT_ARMY`. The fixed policy used west slot 2 for every group. The search policy simulated that same sequence at each of the twenty edge slots with a fixed planning tie-break seed (0), then selected the slot with the highest stars, destruction, and fewest ticks, in that order. Ties use N/E/S/W order and ascending slot. The fixed policy averaged 2.00 stars and 83.89% destruction. Search averaged 2.00 and 86.11%. Search received twenty planning rollouts. The six cases do not establish which policy is stronger in general.

Free army selection can change the difficulty substantially. On development seeds 0 and 1 with the same west-slot-2 deployment, 352 archers earned zero stars on both (33.33% and 20.00% destruction). A 352-barbarian army and a 352-goblin army also earned zero stars on both. Seventeen dragons earned one and two stars. The default mixed army earned two stars on both. Report the army used, compare tactics on equal armies, and do not interpret these two checks as validation of open-draft difficulty.

## Split policy

| Split | Family IDs | Strategic variation |
|---|---|---|
| Reference diagnostic | `reference` | Seed 0 is the fixed source-based fixture. Other seeds rotate/reflect it and move one outer storage and one tower at most one cell per axis. |
| Train | `paired_rooms`, `central_keep`, `broken_lanes` | Two facing compartments, nested walls, or staggered barriers with open ends |
| Development | `split_keep` | Opposite Hall and Castle compartments connected by an L-shaped barrier |
| Test | `staggered_courts`, `crossroads` | Four offset courtyards or four square corner rooms with a central lane |

Original synthetic maps use independent wall designs. Seeds select a rotation/reflection, positions within sectors, and defensive assignments from a common roster. A seed is mapped with SHA-256 and a local PRNG. Each call returns fresh data. The reference and all its reorientations belong only to the diagnostic family. Never use it to produce training demonstrations or claim generalization. The test checks original family wall shapes under all eight square symmetries and limits their overlap with the reference to wall-cell Jaccard similarity below 0.25.

For a meaningful comparison, freeze model checkpoints and settings before running test families. Public fixtures cannot prevent someone from explicitly memorizing them. Evaluate paired agents on the same layout seeds, army, and rollout budget. A generalization claim should use new family-held-out maps and report the public reference separately. Both the small map suite and the simplified battle rules limit conclusions about the live game.

Run the layout checks with `python3 -m unittest raidbench.test_layouts` from the directory containing the package.
