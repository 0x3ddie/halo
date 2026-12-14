# Raid planning environment

**TH19 update, December 10.** See the [v3 fidelity audit](FIDELITY.md) for current combat rules and replay results. Earlier scores and training labels use the previous simulator at commit `9aea64f1`.

Run the [five-task agent benchmark](UNIFIED.md) or start the interactive website from the checkout root with `python3 -m competition.raidbench.unified_web` and open [the agent workspace](http://127.0.0.1:8894/agents.html).

To play through the benchmark in a browser, open the [ClashBench website guide](site/README.md). It includes 12 development bases, four synchronized raid recordings, a mid-raid Freeze exercise and a downloadable model evaluator.

For a new army-composition experiment, run the [strategic TH19 benchmark](STRATEGY.md) from the repo root. It uses Python 3.10+ and frozen Fandom combat profiles.

```bash
python3 -m competition.raidbench strategy --out /tmp/raidbench-strategy
```

Open `/tmp/raidbench-strategy/replay.html` to inspect the battle. The separate legacy simulator (Python 3.9+) below reproduces the original Inkling recording. Its scaled statistics and reduced action space do not apply to the strategic benchmark. The model endpoint is optional. No game account, network access or GPU is needed for scripted raids.

```bash
python3 -m competition.raidbench demo
```

Open `/tmp/raidbench-demo/replay.html` to play or scrub the raid. Bright green arrow tiles mark the legal troop entries. Gold, elixir, defenses and troops have distinct colors and silhouettes. **Show a hit** zooms to a building as it takes damage. Click **Play** to watch its bar shrink, or click any tile to inspect its HP. The length and color of the bar show remaining health, and the pale amber section shows HP lost that second. Troops sharing a tile show their combined health. **Full map** restores the complete village. The accompanying `replay.json` contains every public state and executed action. Reproduce every frame with `python3 -m competition.raidbench verify /tmp/raidbench-demo/replay.json`.

To reopen a recorded scoring moment, use **Next star** in the replay. For a multi-raid output directory that contains `comparison.json`, regenerate the offline results page with `python3 -m competition.raidbench.run_dashboard /path/to/run`. This reads the saved results and leaves the scores unchanged.

For Inkling post-training, use the [generated draft dataset and reproducibility guide](experiments/draft-v1/TRAINING.md).

### Replay artwork

The private replay viewer can draw game artwork on the recorded building footprints, wall tiles and troop positions. It embeds only the images needed for that recording, so the exported HTML works offline. Open **Artwork sources** below the field for the depicted variants and their source pages. The layout supplies positions and modes, but does not specify every building level. Damaged buildings keep their art until their recorded HP reaches zero, when rubble replaces them. Uncached entities retain the built-in illustrations.

To populate a fresh checkout, install Pillow in your Python environment and run the first command below. The second command refreshes an existing replay without calling a model or changing the recording.

```bash
python3 -m competition.raidbench.wiki_art
python3 -m competition.raidbench render competition/raidbench/measurements/inkling-central-cc/replay.json.gz --out /tmp/inkling-replay.html
```

Original game images belong to Supercell. The source catalog is versioned. Downloaded images stay in the ignored `replay_ui/wiki-cache/` directory. Generated HTML with images includes that artwork. Keep such exports private pending a rights review for publication. The simulator, model observations and scoring do not use the images.

## Play and inspect

```bash
python3 -m competition.raidbench play
python3 -m competition.raidbench roster
python3 -m competition.raidbench.probe
```

In manual terminal play, green slot numbers correspond to the printed deployment coordinates. HP changes appear after each combat tick. Set `NO_COLOR=1` for plain text.

For a real 44×44 base with all 350 wall tiles, use [Central CC & Longshot](CENTRAL_CC.md). Run it with `python3 -m competition.raidbench demo --family central_cc_longshot --out /tmp/central-cc`.

The playable [TH19 reference](BASE.md) is a manually transcribed subset of a published war base, on a 25-by-25 grid. [The roster](ROSTER.md) has all permanent individual camp troops unlocked. To field a custom army, save a JSON object such as `{"dragon":8,"balloon":24,"healer":4,"wizard":4}` (352 spaces) and pass `--army path/to/army.json` to play, demo, or eval. Up to two Super Troop types are allowed. Heroes, spells, siege machines, event troops, garrisons and squad deployment are outside this version. No single simulated troop has a claim to full in-game ability parity.

The [opening probe](PROBE.md) compares four raids with the same army and seed. Moving one defense is enough to reverse which entry side earns more stars. The probe is an authored development example and is never training data.

## Python interface

```python
from competition.raidbench.engine import RaidEnv
from competition.raidbench.layouts import get_layout
from competition.raidbench.roster import ROSTER

env = RaidEnv(get_layout("reference", 0), ROSTER, {"dragon": 8, "balloon": 24}, seed=0)
scout = env.observe()
obs = env.step({"type":"deploy", "unit":"dragon", "count":4, "side":"W", "slot":2})
obs = env.step({"type":"wait"})
print(env.result())
```

One valid action advances one simulated second. Each of the four edges has five slots, with their coordinates in `obs["zones"]`. Deployed troops move and fight automatically. Additional waves can be committed while combat is running. The episode ends on total destruction, loss of all units and reserves, or tick 180. One star each is awarded for the Town Hall, at least half of the buildings, and all buildings. Destruction percentage counts buildings, not wall segments or cumulative hit-point damage.

`step` rejects illegal actions without mutating state. The evaluator turns an illegal model reply into a one-second wait and counts it. Invalid drafts score zero. Service failures abort evaluation. Once no reserves remain, the evaluator waits automatically and stops making model requests. The public API exposes the full grid. Model prompts encode wall runs and summarize deployed units by type and region to fit into context.

## Compare policies

```bash
python3 -m competition.raidbench eval --split dev --seeds 0,1,2 --policy west --out /tmp/raid-west.json
python3 -m competition.raidbench eval --split dev --seeds 0,1,2 --policy search --out /tmp/raid-search.json
```

`west` deploys one troop type per tick at the same west entrance. `search` uses the same army and wave order, with twenty simulated openings before it deploys. Its planning tie-break seed is fixed independently of the battle seed. Report its extra simulation budget. It is a comparison point and demonstration generator, with no guarantee it will win. Reports include individual outcomes, family means, star histograms, invalid replies and run settings.

On the three default development seeds, the [west policy](measurements/dev-west.json) and [opening search](measurements/dev-search.json) each averaged 1.67 stars. Their mean destruction was 76.67% and 80.00%, respectively. This small CPU check verifies the comparison pipeline. Neither policy used a language model.

To evaluate a **served** Inkling checkpoint, point the runner at a compatible chat-completions server. It does not provision a server or download weights.

```bash
python3 -m competition.raidbench eval --policy model --model thinkingmachines/Inkling-2-Mini \
  --endpoint http://127.0.0.1:8000/v1 --split dev --seeds 0,1,2 \
  --temperature 0.2 --sampling-seeds 11,22,33 --out /tmp/inkling-base.json
```

Use the same map seeds, sampling settings, model-visible information and army for the tuned model. Sampling seeds are passed to the server, whose implementation determines repeatability. Add `--draft` to give the model one scouting turn to select any legal army. Keep fixed-army and free-draft scores separate. For the draft condition, include strong single-type armies as controls. Two development maps cannot rule out a dominant troop composition.

`reference` and `published` are diagnostic splits. The published layout is identical across seeds. The three training families, one development family and two test families have distinct wall geometry. Fresh seeds within a family vary placement and orientation. Reserve the test split for frozen models. Record both average stars and destruction, compare outcomes on identical maps, and test general skills separately before claiming an Inkling improvement.

## Demonstrations and tests

```bash
python3 -m competition.raidbench examples --seeds 0,1 --out /tmp/raid-train.jsonl
python3 -m unittest discover -s competition/raidbench -t competition -p 'test_*.py'
```

The exporter writes chat-format examples with system, user and assistant messages using only the training families. It labels the scripted actions, excludes automatic waits and makes no claim that these are optimal moves. Run the base checkpoint before committing to a training run. The upstream Inkling training recipe is [here](../../examples/sft/inkling2/inkling2-mini-1gpu-lora.yaml).

## Scope of a public release

This is an unofficial, private research environment using its own renderer. No Supercell game binary or image is distributed in the repository. The optional local replay artwork is separate from the simulator. Its outcomes have not been validated on the live game. The source links and modifications are recorded in [layout provenance](BASE.md) and [troop attribution](ROSTER.md). The [Supercell fan content policy](https://supercell.com/en/fan-content-policy/) specifically limits games based on its assets. Before public competition release, review the rights to the named troops and reference fixture or replace them with original identities and a fully original public fixture.
