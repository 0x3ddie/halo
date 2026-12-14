"""Cross-check final public scores and the private development replay package."""
import csv
import hashlib
import json
import sys
import zipfile
from collections import Counter
from pathlib import Path
from statistics import mean
from urllib.parse import urlsplit

def audit(directory):
    p=Path(directory)
    rows=json.loads((p/'scored-raids.json').read_text())['rows']
    summary=json.loads((p/'summary.json').read_text())
    with (p/'results.csv').open() as f: csvrows=list(csv.DictReader(f))
    def key(r):
        return (r['arm'],int(r['map_seed']),int(r['decoding_seed']) if r['decoding_seed'] else 0)
    table={key(r):r for r in csvrows}
    official=json.loads((p/'drafts.json').read_text())['rows']
    drafts={key(r):r for r in official}
    manifest={(a,m,s) for a in ('base','tuned','fixed_air') for m in range(900000,900012) for s in ((0,) if a=='fixed_air' else (17,29,53))}
    assert manifest==set(table)=={key(r) for r in rows} and len(rows)==len(csvrows)==84 and len(drafts)==len(official)==72
    def file_sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
    hashes={}
    fixed={r['map_seed']:r for r in rows if r['arm']=='fixed_air'}
    for r in rows:
        arm,m,s=key(r);c=table[arm,m,s]
        assert r['map_seed']==r['battle_seed'] and r['family']=='split_keep'
        assert int(c['stars'])==r['result']['stars'] and float(c['destruction_pct'])==r['result']['destruction_pct']
        if arm!='fixed_air':
            d=drafts[arm,m,s];assert d['valid']==r['valid'] and d.get('draft')==r.get('draft')
        if r['valid']:
            path=urlsplit(r['watch']).path
            assert not Path(path).is_absolute() and '..' not in Path(path).parts and path==r['replay']
            if path not in hashes:hashes[path]=file_sha(p/path)
            assert hashes[path]==r['replay_sha256'] and r['geometry_sha256']==fixed[m]['geometry_sha256']
        else:assert r['result']=={'stars':0,'destruction_pct':0.0} and not r['watch'] and r['error']
    with zipfile.ZipFile(p/'dev-raid-replays.zip') as z:
        assert set(hashes)<=set(z.namelist())
        for f,digest in hashes.items():assert hashlib.sha256(z.read(f)).hexdigest()==digest
    details={}
    for arm in ('base','tuned','fixed_air'):
        rr=[r for r in rows if r['arm']==arm]
        stats=summary['metrics'][arm]
        assert all(abs(mean(r['result'][k] for r in rr)-stats[k])<1e-10 for k in ('stars','destruction_pct'))
        details[arm]={'stars':stats['stars'],'destruction_pct':stats['destruction_pct'],'valid':sum(r['valid'] for r in rr), 'total':len(rr),'star_counts':dict(sorted(Counter(r['result']['stars'] for r in rr).items())),'unique_armies':len({r['draft_sha256'] for r in rr if r['valid']}),'same_army_as_script':sum(r['valid'] and r['draft_sha256']==fixed[r['map_seed']]['draft_sha256'] for r in rr),'valid_only_means':{k:mean(r['result'][k] for r in rr if r['valid']) if any(r['valid'] for r in rr) else None for k in ('stars','destruction_pct')}}
    return {'verified':True,'board_count':len(fixed),'scored_rows':len(rows),'unique_verified_replays':len(hashes),'arms':details,'package_bytes':(p/'dev-raid-replays.zip').stat().st_size,'package_sha256':file_sha(p/'dev-raid-replays.zip')}
if __name__=='__main__':
    print(json.dumps(audit(sys.argv[1]),indent=2))
