"""Export original RaidBench frame coordinates, without the source viewer, sprites or private metadata.
Run from the Site root with python3 scripts/replay_data.py /path/to/entry-probe.
"""
from pathlib import Path
import csv
import json
import sys


def convert(path, board, side, expected):
    source = path / f'dev-{board}-{side.lower()}.html'
    raw = source.read_text().split('<script id="replay" type="application/json">', 1)[1].split('</script>', 1)[0]
    r = json.loads(raw)
    assert r['entry_side'] == side and r['entry_slot'] == 2 and r['seed'] == board
    assert r['family']=='split_keep' and r['loadout']['army']=={'dragon':17,'minion':6}
    ff = r['frames']
    first = ff[0]['observation']
    assert first['width'] == first['height'] == 44
    buildings = [[b['kind'],*b['footprint'],b['max_hp']] for b in first['buildings']]
    walls = [tuple(a) for a in first['walls']]
    frames = []
    members = {}
    for tick, frame in enumerate(ff):
        obs = frame['observation']
        assert obs['ticks']==tick and len(obs['buildings'])==len(buildings)
        assert [b['id'] for b in obs['buildings']]==[b['id'] for b in first['buildings']]
        assert sum(b['hp']<=0 for b in obs['buildings'])==obs['destroyed']
        troops=[]
        for is_defender, group in enumerate((obs['units'],obs['defenders'])):
            for u in group:
                kind=u['unit']
                key=f"{is_defender}-{u['id']}"
                if key not in members:members[key]=[kind,is_defender]
                if members[key]!=[kind,is_defender]: raise ValueError((key,kind))
                troops.append([key,u['x'],u['y'],round(max(0,u['hp'])/u['max_hp']*100)])
        action=frame['action'] or {}
        message={'deploy':'','deploy_siege':'Stone Slammer deployed','deploy_hero':action.get('hero','').replace('_',' ').title()+' deployed','cast':action.get('spell','').title()+' cast'}.get(action.get('type'),'')
        if action.get('type')=='deploy':
            message=f"{action['count']} {action['unit'].replace('_',' ')}{'s' if action['count']!=1 else ''} deployed"
        if action.get('type')=='cast':
            message+=f" at ({action['x']}, {action['y']})"
        if tick==0:message='Waiting for deployment'
        if tick==len(ff)-1:message='Raid complete'
        health=[round(max(0,b['hp'])) for b in obs['buildings']]
        for i,b in enumerate(obs['buildings']):
            if b['hp']>0 and health[i]==0: health[i]=1
        living=set(map(tuple,obs['walls']))
        removed=[i for i,k in enumerate(walls) if k not in living]
        # Keep exactly the displayed tick's public positions and spell centers.
        spells=[[s['spell'],s['x'],s['y']] for s in obs['spell_state']['active']]
        frames.append([obs['stars'],obs['destruction_pct'],obs['destroyed'],health,troops,removed,spells,message])
    last=frames[-1]
    assert (last[0],last[1])==expected and len(ff)==r['result']['ticks']+1==181
    assert last[2]==r['result']['destroyed'] and len(buildings)==r['result']['total_buildings']==91
    return {'buildings':buildings,'walls':walls}, {'frames':frames,'units':members, 'entry':first['zones'][side][2]}


def main(path):
    out=Path(__file__).resolve().parents[1]/'dist/data/replays'
    out.mkdir(parents=True,exist_ok=True)
    scores={(int(row['map_seed']),row['side']):(int(row['stars']),float(row['destruction_pct'])) for row in csv.DictReader((path/'results.csv').open())}
    for board in [900001,900002]:
        result={}
        for side in ['E','S']:
            regular, dynamic=convert(path,board,side,scores[board,side])
            if result:assert result['layout']==regular
            result.update(layout=regular)
            result[side]=dynamic
        body=json.dumps(result,separators=(',',':'),ensure_ascii=True,allow_nan=False)
        # Plain data scripts also work when opening a local static export over file://.
        (out/f'{board}.js').write_text(f'window.raidData[{board}]={body};\n')
        print(board, len(body),'bytes', {k:result[k]['frames'][-1][:3] for k in ['E','S']})


if __name__=='__main__':main(Path(sys.argv[1]))
