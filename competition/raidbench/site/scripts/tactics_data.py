"""Re-run the dev-only second Freeze with three targets. No API calls.

Usage: python3 scripts/tactics_data.py /path/to/halo-private /path/to/raidbench-calibration-v1
"""
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from math import dist
import csv
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ((900001, 'E'), (900001, 'S'), (900002, 'E'), (900002, 'S'))
TICK = 7


def fields(d, keys):
    return {k: d[k] for k in keys.split()}


def score(job):
    repo, seed, side, army, baseline = job
    assert (seed, side) in EXAMPLES
    sys.path.insert(0, repo)
    from competition.raidbench.strategy_curriculum import CurriculumController
    from competition.raidbench.strategy_runner import run_strategy, verify_strategy

    def play(target=None):
        controller = CurriculumController()
        controller.entry = {'side':side, 'slot':2}
        def policy(obs):
            # Always let the same controller update its bookkeeping. Replace only
            # the target of its scheduled second home Freeze at observed tick 7.
            a = controller(obs)
            if obs['ticks']==TICK:
                assert (a['type'], a['spell'], a['source'])==('cast','freeze','spells')
                if target is not None:
                    a = {**a, 'x':target['x'], 'y':target['y']}
            return a
        replay = run_strategy('split_keep',seed,loadout=army,model=policy,frames=True)
        assert verify_strategy(replay)==replay['result']
        assert replay['decisions']==replay['result']['ticks'] and replay['invalid_responses']==0
        return replay

    default=play()
    assert (default['result']['stars'],default['result']['destruction_pct'])==baseline
    ref=default['actions'][TICK]
    pre=default['frames'][TICK]['observation']
    stock=pre['strategic_reserves']['spells']['freeze']
    assert pre['ticks']==TICK and stock==2
    live=[b for b in pre['buildings'] if b['hp']>0 and b['dps']>0 and b['kind']!='hidden_tesla']
    chosen=next(b for b in live if (b['x'],b['y'])==(ref['x'],ref['y']))
    def proximity(b):
        exposure=sum(dist((b['x'],b['y']),(u['x'],u['y']))<=b['range'] for u in pre['units'])
        return (-exposure,-b['dps'],b['x'],b['y'])
    # Deliberately selected from the visible state alone, before observing outcomes.
    others=[b for b in live if b is not chosen and b['targets'] in ('air','both')]
    targets=sorted([chosen,*sorted(others,key=proximity)[:2]],key=lambda b:(b['x'],b['y']))
    assert len({(b['x'],b['y']) for b in targets})==3
    options=[]
    for letter,b in zip('ABC',targets,strict=True):
        r=play(b)
        assert r['frames'][:TICK+1]==default['frames'][:TICK+1]
        a=r['actions'][TICK]
        assert a=={**ref,'x':b['x'],'y':b['y']}
        post=r['frames'][TICK+1]['observation']
        assert post['strategic_reserves']['spells']['freeze']==stock-1
        assert any(s['spell']=='freeze' and (s['x'],s['y'])==(a['x'],a['y']) and s['ends_at_s']>9 for s in post['spell_state']['active'])
        if b is chosen:assert r['frames']==default['frames']
        opt={'id':letter,**fields(b,'kind x y hp max_hp dps range targets'),'default':b is chosen,**fields(r['result'],'stars destruction_pct destroyed total_buildings ticks')}
        options.append(opt)
    scout=fields(pre,'width height walls wall_max_hp')
    scout['buildings']=[fields(b,'kind x y hp max_hp dps range targets footprint') for b in pre['buildings']]
    scout['deployment_zones']=pre['zones']
    scout['visible_traps']=[fields(t,'kind x y status') for t in pre['revealed_traps']]
    case={'id':f'b{seed-899999:02d}-{side}', 'seed':seed,'side':side,'tick':TICK,'freeze':stock, **fields(pre,'stars destruction_pct'),'scout':scout,'options':options,'active':pre['spell_state']['active']}
    for team in ('units','defenders'):
        case[team]=[fields(u,'id unit x y hp max_hp') for u in pre[team] if u['hp']>0]
    return case


def main(repo,data):
    army=json.loads((data/'loadouts.json').read_text())['fixed_air']
    with (data/'entry-probe/results.csv').open() as file:
        expected={(int(r['map_seed']),r['side']):(int(r['stars']),float(r['destruction_pct'])) for r in csv.DictReader(file)}
    jobs=[(str(repo.resolve()),seed,side,army,expected[seed,side]) for seed,side in EXAMPLES]
    with ProcessPoolExecutor(4) as pool:cases=list(pool.map(score,jobs))
    text='window.ClashBenchTactics='+json.dumps({'cases':cases},separators=(',',':'),allow_nan=False)+';\n'
    out=ROOT/'dist/data/tactics.js'
    out.write_text(text)
    for c in cases:print(c['id'],[(o['id'],o['kind'],o['x'],o['y'],o['default'],o['stars'],o['destruction_pct']) for o in c['options']])
    print(len(text),'bytes',out.name)


if __name__=='__main__':main(Path(sys.argv[1]),Path(sys.argv[2]))
