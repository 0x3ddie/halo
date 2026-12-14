"""Assemble the local evaluator and scripted traces from an explicit file allowlist."""

import json
import sys
from pathlib import Path
from shutil import copyfile
from zipfile import ZipFile, ZIP_DEFLATED

dist = Path(__file__).resolve().parents[1] / "dist"
source = Path(sys.argv[1]) / "competition/raidbench"
out = Path(sys.argv[2])
files = "__init__ unified unified_run example_agent roster model combat_catalog spell_combat squad_combat strategy_abilities strategy_companions strategy_rules strategy_defenses strategy_siege goofy_layout strategy_traps strategy_policy draft_contract layouts engine strategy_engine strategy_maps strategy_runner strategy_curriculum".split()
data = "ability_sources.json building_combat.json cc_troop_ids.json combat_levels.json.gz spell_combat.json squad_combat.json trap_combat.json troop_combat.json".split()
with ZipFile(dist / "downloads/clashbench-agent.zip", "w", ZIP_DEFLATED) as z:
    z.write(source / "UNIFIED.md", "README.md")
    for f in [n + ".py" for n in files] + ["data/" + n for n in data]:
        z.write(source / f, "competition/raidbench/" + f)
rows = [json.loads(x) for x in (out / "episodes.jsonl").read_text().splitlines()]
assert len(rows) == 60 and {(r["task"], r["board"]) for r in rows} == {
    (t, b) for t in ("army", "scout", "plan", "adapt", "full") for b in range(1, 13)
}
assert all(
    r["result"]["valid"] and r["result"]["ticks"] == len(r["actions"]) for r in rows
)
for name in ("scores.csv", "episodes.jsonl"):
    copyfile(out / name, dist / "downloads" / ("suite-" + name))
(dist / "data/suite.js").write_text(
    "window.suite="
    + json.dumps(
        dict(rows=rows, means=json.loads((out / "summary.json").read_text())),
        separators=(",", ":"),
    )
    + ";\n"
)
