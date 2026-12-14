# Archive

## RaidBench

[raidbench](raidbench) is Vishruth Bharath's work (vishruthb), built from December 6 to 10. It holds:

- a Python battle simulator for Clash of Clans raids, with a TH19 roster, spells, traps, walls and defenses, and seeded replays that can be checked frame by frame
- army-draft SFT data and a development evaluation for Inkling ([experiments/draft-v1](raidbench/experiments/draft-v1), [ARMY_SFT.md](raidbench/ARMY_SFT.md))
- CPU expert iteration, where a search teacher plans raids on CPUs and its decisions become training labels ([EXPERT.md](raidbench/EXPERT.md), [ROBUST.md](raidbench/ROBUST.md))
- the experiments and measurements those runs produced ([experiments](raidbench/experiments), [measurements](raidbench/measurements))
- tooling to test whether plans transfer to new maps, by replaying them there in the simulator ([TRANSFER.md](raidbench/TRANSFER.md), [transfer](raidbench/transfer))
- TH19 calibration against published replays and friendly challenges ([CALIBRATION.md](raidbench/CALIBRATION.md), [FIDELITY.md](raidbench/FIDELITY.md), [FRIENDLY.md](raidbench/FRIENDLY.md))

Its own [README](raidbench/README.md) and the other Markdown files in that folder describe each part in Vishruth's words. Every file kept its path relative to `competition/raidbench`.

### Why it is archived

Vishruth said its numbers were not accurate. The team moved to ClashSim (`competition/cocsim`), which is built from the client's data tables; their export is included at `competition/cocsim/data/coc-18.600.7-th18.json`. RaidBench is kept for reference and is not maintained. Its modules still import `competition.raidbench`, so nothing in it runs from here, and pytest skips the whole `competition/archive` folder.

### What stays live

Vishruth's ClashBench site (`competition/raidbench/site`) and replay viewer (`competition/raidbench/replay_ui`) were not moved. The viewer renders through four modules and one data file that also stay in `competition/raidbench`: `viewer.py`, `roster.py`, `spell_combat.py`, `wiki_art.py` and `data/spell_combat.json`. Their tests (`test_viewer.py`, `test_wiki_art.py`, `test_spell_combat.py` and others) moved to the archive with the rest.

The served site in `site/dist` needs none of the archived code, and that includes its evaluator download, `dist/downloads/clashbench-agent.zip`. These still need the folder restored first (see below):

- the Agent lab's live practice, `python3 -m competition.raidbench.unified_web`, and the `unified_run` and `pack_suite.py` steps in `site/README.md`; without the server the Agent lab shows its recorded mode
- the site scripts that import the simulator (`unified`, `unified_run`, `paired_bases`, `published_meta` and the `strategy_*` modules), and the scripts built on them
- the `python -m competition.raidbench` command line (`play`, `demo`, `render` and the others), since `__main__.py` imports the simulator; `from competition.raidbench.viewer import render_html` still works
- the reproduce commands in `competition/SUBMISSION.md` and the RaidBench paths in `competition/submission.yaml`

### Getting it back

Move the files back with `git mv`, keeping each relative path. From the repository root:

```sh
git ls-files competition/archive/raidbench | while read -r f; do
  dest="competition/raidbench/${f#competition/archive/raidbench/}"
  mkdir -p "$(dirname "$dest")" && git mv "$f" "$dest"
done
```

Vishruth's last version is also on the branch `origin/vish/th19-calibration`. To restore the folder from that branch instead, run `git checkout origin/vish/th19-calibration -- competition/raidbench`.
