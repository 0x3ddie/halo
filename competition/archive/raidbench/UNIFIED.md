# ClashBench agent interface

Run from the project root with Python 3.11 or later. This simulator uses the standard library. One run covers all five tasks on the same 12 synthetic development villages. Only integer board numbers 1 through 12 are accepted. No network service or game account is required.

## Run an agent

Use a fresh output directory for each command. The first command runs the scripted baseline and independently replays every action. The second runs the example through the external agent protocol.

```sh
python3 -m competition.raidbench.unified_run --out my-reference
python3 -m competition.raidbench.unified_run --out my-agent --agent python3 -m competition.raidbench.example_agent
```

Replace the example command with your own executable. Each episode gets a fresh process. Read one observation per line on stdin and flush one JSON answer per line on stdout. Keep diagnostics on stderr. An agent process can call a model or run a local policy. Run trusted code only. The process is not sandboxed. An agent that exits without responding stops evaluation. The runner records valid decisions, rejected submissions, scores and executed actions in summary.json, scores.csv and episodes.jsonl. Invalid submissions score zero. No model calls are made by the scripted baseline.

For an interactive session, run `python3 -m competition.raidbench.unified`. Send a start message such as `{"task":"full","board":2}`, then wrap each response in `{"answer": ...}`. The external agent instead returns the raw answer. A Python agent can use `Episode(task, board).observe()` and `episode.step(answer)`, or call `evaluate(agent, task, board)` for the result, submitted decisions and executed actions.

Every observation contains the task, phase, instructions and public state. Read capacities and roster summaries in the army rulebook. Up to six stat lookups per episode are available with `{"type":"inspect","group":"troops","id":"dragon"}`. They cost no simulated time. The game ends at 180 seconds or earlier under the simulator's terminal conditions. A legal reply cannot contain extra fields. Only the action executed at a tick is checked against available reserves. Unexecuted schedule entries do not contribute to scores.

## The five tasks

| Task | Agent decision | Measurement |
|---|---|---|
| army | Supply all seven loadout fields, including unused reserves. A shared controller deploys the army. | Legality, housing used, stars and destruction |
| scout | Return the Town Hall center, four air coverage counts and a center entry side. Probes are eight tiles inward from each central edge slot. Count each live air or dual-target building with positive DPS within its stated radius, using center distance. | Exact hall and coverage answers separately from raid score |
| plan | Submit one actions array with a fixed dragon army. Index zero is the first second. Use explicit waits for gaps. The simulator waits after the last order. | Open-loop execution, schedule length and raid score |
| adapt | Observe the fixed east opening after seven seconds. Submit integer x and y for the next home Freeze. The original rules resume from the new state. | Raid score after a single intervention |
| full | Submit a loadout and schedule, then observe current units, defenses, reserves and the next scheduled order. Replace that order with any legal primitive action, follow a number of seconds, or finish the schedule. | Raid score and number of live overrides |

For example, submit this loadout in the army phase.

```json
{"army":{"dragon":17,"minion":6},"squads":{},"heroes":{},"cc_troops":{},"siege":null,"spells":{},"cc_spells":{}}
```

A short plan could be `{"actions":[{"type":"deploy","unit":"dragon","count":17,"side":"E","slot":2},{"type":"deploy","unit":"minion","count":6,"side":"S","slot":2}]}`. In full execution, `{"type":"follow","seconds":2}` advances the schedule and returns the resulting state. An override consumes the current second. Use `{"type":"finish"}` to run the remaining schedule to completion.

Score each task separately. Mean stars lead and mean destruction breaks ties. A star is awarded for the Town Hall, another at 50% destruction and the last at 100%. Report invalid rate alongside scores. The reference policy uses a fixed dragon draft, counts visible defenses, chooses the least-covered probe, plans spells on the Town Hall, and retargets spells during full execution. The isolated adaptation policy freezes the nearest surviving air-capable defense to a friendly unit. These references exercise different decisions. They are not five competing models. Simulator outcomes cannot establish live-game performance.
