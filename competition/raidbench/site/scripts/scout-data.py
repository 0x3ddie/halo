"""Export the published scout projection and 48 measured entry selections."""
import csv
import json
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
ref = Path(sys.argv[1]) if len(sys.argv) > 1 else root.parents[1] / 'outputs/raidbench-calibration-v1'
public = (ref / 'model-kit/entry/prompts.jsonl').read_text().splitlines()
cases = []
army = None
for i, raw in enumerate(public):
    item = json.loads(raw)
    assert item['case_id'] == f'b{i+1:02d}'
    prompt = json.loads(item['messages'][1]['content'])
    if army is None:
        army = prompt['army']
    assert army == prompt['army']
    s = prompt['scout']
    assert (s['width'], s['height']) == (44,44)
    assert len(s['buildings']) == 91
    assert all(s['deployment_zones'][k][2]==v for k, v in prompt['entry_tiles'].items())
    cases.append(dict(id=item['case_id'], seed=900000+i, scout=s, entries=prompt['entry_tiles'], results={}))
assert len(cases)==12
with (ref/'entry-probe/results.csv').open() as f:
    for r in csv.DictReader(f):
        seed = int(r['map_seed'])
        assert seed == int(r['battle_seed']) and 900000 <= seed <= 900011
        c, k = cases[seed - 900000], r['side']
        assert k in ('N','E','S','W') and k not in c['results'] and int(r['slot']) == 2
        assert c['entries'][k] == [int(r['entry_x']),int(r['entry_y'])]
        c['results'][k] = [int(r['stars']),float(r['destruction_pct'])]
assert all(set(c['results'])==set('NESW') for c in cases)
data = json.dumps(dict(cases=cases, army=army), separators=(',',':'), allow_nan=False)
dest=root/'dist/data/scouts.js'
dest.parent.mkdir(exist_ok=True, parents=True)
dest.write_text('window.ClashBenchScouts='+data+';\n')
print(f'{len(cases)} development cases, 48 verified choices in {dest.name}')
