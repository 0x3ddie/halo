# Base Inkling on Central CC & Longshot

The untuned OpenRouter model `thinkingmachines/inkling-2-mini` scouted the same seed-0 base as the [scripted runs](../central-cc-longshot.json). It chose 6 Super Witches and 3 Super Yetis, using 345 of 352 housing. At the opening it sent all six witches to west slot 2, tile (0, 8). One second later it sent all three yetis from the same tile. With no remaining troops to deploy, the simulator resolved the remaining combat.

The army destroyed 8 of 97 buildings in 34 simulated seconds for 8.247% destruction and zero stars. The Town Hall survived. The original fixed-west mixed army destroyed 12, the search mixed army destroyed 11, and the west air army destroyed 9. With Inkling’s own army, fixed west matched its result exactly, and opening search destroyed 9 after evaluating 20 candidate entries.

## How the run was made

The original free-text scout received the layout, the full camp catalog and the rules. It exhausted 8,192 output tokens without returning an army. A separate run allowing one correction also failed to draft. Both runs had zero combat ticks.

The playable run used the same model, map, roster, scoring and action choices. We requested minimal reasoning and a JSON schema for the draft and each deployment. No one picked or edited its troops. The model returned a legal army on the first call and two valid deployments. No correction or planning rollout was used. OpenRouter reported $0.001413065 for those three calls and $0.00578227 across all six calls. This is a single-base diagnostic. The simulator simplifies troop abilities and does not model live Clash combat.

## Watch the recording offline

From the repo root, run the following to verify all 35 recorded states and render the replay. This takes a few seconds and makes no model requests.

```bash
python3 - <<'PY'
import gzip, json
from pathlib import Path
from competition.raidbench.runner import verify_replay
from competition.raidbench.viewer import render_html

path = Path('competition/raidbench/measurements/inkling-central-cc/replay.json.gz')
episode = json.loads(gzip.decompress(path.read_bytes()))
print(verify_replay(episode))
Path('/tmp/inkling-central-cc.html').write_text(render_html(episode), encoding='utf-8')
PY
open /tmp/inkling-central-cc.html
```

In the replay, click **Show a hit** to see the X-Bow take damage at 16 seconds. At 27–29 seconds, Gold Storage drops from 440 HP to 236, then 83, then zero. The artwork uses a Clash-inspired palette, including the [dark metallic Town Hall 19](https://supercell.com/en/games/clashofclans/blog/release-notes/the-clash-of-titans-update-is-rolling-out/).

The [diagnostic record](diagnostic.json) contains the replay hash, both same-army controls, the original baselines, and the hosted providers’ reported token usage and charges. Live API generations can vary even with the same seed.

To run a fresh hosted trial with the same structured interface, configure `OPENROUTER_API_KEY` and run `python3 -m competition.raidbench.openrouter_raid --out /tmp/inkling-new-run`. The destination must be new. The command spends API credits and does not use a local GPU.
