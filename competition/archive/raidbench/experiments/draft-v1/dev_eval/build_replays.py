"""Build verified replays from 12 development layouts and real model outputs.

Set RAIDBENCH_REPO, RAIDBENCH_DATASET_DIR and RAIDBENCH_EVAL_DIR to use another
checkout, training-data export and evaluation output directory. The evaluation
directory must contain drafts.json for a full build. With --fixed-only the draft
file is unused. All browser assets come from the specified checkout.
"""
import argparse
import csv
import hashlib
import json
import os
import re
import sys
import zipfile
from concurrent.futures import ProcessPoolExecutor
from html import escape as esc
from pathlib import Path
from statistics import mean
from urllib.parse import urlencode

WORKSPACE = Path(__file__).resolve().parents[3]
REPO = Path(os.environ.get("RAIDBENCH_REPO",Path(__file__).resolve().parents[5])).expanduser().resolve()
sys.path.insert(0, str(REPO))
from competition.raidbench.draft_contract import parse_draft
from competition.raidbench.draft_dataset import geometry
from competition.raidbench.draft_evaluate import MANIFEST, stable_hash, summarize
from competition.raidbench.strategy_curriculum import CurriculumController, _episode
from competition.raidbench.strategy_maps import strategy_map
from competition.raidbench.strategy_runner import run_strategy, verify_strategy
from competition.raidbench.viewer import render_html

DATA = Path(os.environ.get("RAIDBENCH_DATASET_DIR",WORKSPACE / "outputs/inkling-draft-modal")).expanduser().resolve()
OUT = Path(os.environ.get("RAIDBENCH_EVAL_DIR",WORKSPACE / "outputs/inkling-draft-dev-eval")).expanduser().resolve()
BOARDS = tuple(range(900000,900012))
SEEDS = (17,29,53)
LABEL = {"base":"Base Inkling","tuned":"Tuned Inkling","fixed_air":"Scripted air"}
NOTE = "Both models drafted an army for each of three decoding seeds. One shared controller deployed every legal army. An invalid draft scores zero stars and 0% destruction. Identical armies on the same base share a replay."
def read(p): return json.loads(p.read_text())
def dump(p, item):
    p.parent.mkdir(parents=True,exist_ok=True)
    t=p.with_suffix(p.suffix+".tmp")
    t.write_text(json.dumps(item,indent=2,sort_keys=True,allow_nan=False)+"\n")
    t.replace(p)
def dev_rows(p):
    return {r['seed']:r for l in p.open() if (r:=json.loads(l))['split']=='dev'}
def source():
    dev,origins=dev_rows(DATA/'scores.jsonl'),dev_rows(DATA/'origins.jsonl')
    assert set(dev)==set(origins)==set(BOARDS)
    manifest = read(MANIFEST)
    assert tuple(manifest['sampling']['seeds'])==SEEDS
    draft=parse_draft(manifest["fixed_air_loadout"])
    for k,r in dev.items():
        assert r['family']==origins[k]['family']=='split_keep'
        assert r['geometry_sha256']==origins[k]['geometry_sha256']
        f=next(c for c in r['candidates'] if c['id']=='fixed_air')
        assert parse_draft(f['draft'])==draft
    return dev,draft

def play(task):
    repo_sha,seed,geo,draft = task
    assert seed in BOARDS
    normalized=parse_draft(draft)
    layout=strategy_map('split_keep',seed)
    assert geometry(layout)==geo
    dh=stable_hash(normalized)
    stem=f"dev-{seed}-{dh[:18]}"
    rel='replays/'+stem+'.html'; target=OUT/rel
    cached=OUT/'replay-records'/(stem+'.json')
    if cached.is_file() and target.is_file():
        meta=read(cached)
        if (meta.get('implementation_sha256')==repo_sha and meta['geometry_sha256']==geo and
            meta['draft_sha256']==dh and hashlib.sha256(target.read_bytes()).hexdigest()==meta['replay_sha256']):
            return meta
    c=CurriculumController()
    frames=run_strategy('split_keep',seed,loadout=normalized,model=c,frames=True)
    frames.update(model="Curriculum controller", policy="curriculum_controller",
                  geometry_sha256=geo, draft_sha256=dh)
    verified=verify_strategy(frames)
    canonical=_episode(layout,seed,normalized)
    assert verified==canonical['result']==frames['result']
    assert frames['frames'][-1]['observation']['done']
    assert len(frames['frames'])==verified['ticks']+1
    obs=frames['frames'][-1]['observation']
    assert obs['stars']==verified['stars']
    assert frames['frames'][0]['observation']['ticks']==0
    check="".join('' if v else 'X' for v in (verified['done'],0<=verified['stars']<=3,
                0<=verified['destruction_pct']<=100,verified['destroyed']<=verified['total_buildings']))
    assert not check
    page=render_html(frames)
    # Remove wrapper-dependent attribution. The controller is shared, even when the same
    # trace is linked from multiple model samples or from the deterministic comparator.
    page=page.replace('<h1 id="raidTitle">','<p><a href="../index.html">All development replays</a></p><h1 id="raidTitle">')
    page=page.replace('txt("raidTitle", titleName);', '''const query = new URLSearchParams(location.search);
const armNames = {base:"Base Inkling",tuned:"Tuned Inkling",fixed_air:"Scripted air"};
const sample = query.get("sample");
if (Object.hasOwn(armNames,query.get("arm"))) {
  append(el("meta"),"span",null,armNames[query.get("arm")]);
  if (["17","29","53"].includes(sample)) append(el("meta"),"span",null,"Draft seed " + sample);
}
txt("raidTitle", titleName);''')
    # Faithfully deserialize the exact page data; detect serialization/token omissions before publication.
    raw=page.split('<script id="replay" type="application/json">',1)[1].split('</script>',1)[0]
    snapshot=json.loads(raw)
    assert snapshot['result']==verified and len(snapshot['frames'])==verified['ticks']+1
    assert all(a['action']==b for a,b in zip(snapshot['frames'][1:],frames['actions'],strict=True))
    assert 'data:image/webp;base64,' in page and 'id="bars"' in page and 'id="progress"' in page
    target.parent.mkdir(parents=True,exist_ok=True)
    data=page.encode()
    t=target.with_suffix('.html.tmp'); t.write_bytes(data); t.replace(target)
    meta=dict(implementation_sha256=repo_sha,family='split_keep',map_seed=seed,battle_seed=seed,
              controller='CurriculumController',geometry_sha256=geo,draft_sha256=dh,draft=normalized,
              result=verified,cast=canonical['cast'],unspent=canonical['unspent'],frames=len(snapshot['frames']),
              replay=rel,replay_sha256=hashlib.sha256(data).hexdigest(),
              checks=['All recorded observations replayed exactly','Score matched independent evaluator episode',
                      'Embedded score, actions and frame count matched verified simulation'])
    dump(cached,meta)
    print(f"{seed} {dh[:8]} {verified['stars']} stars {verified['destruction_pct']}%",flush=True)
    return meta

def code_hash():
    paths=list((REPO/'competition/raidbench').glob('*.py'))+list((REPO/'competition/raidbench/replay_ui').glob('*.js'))+list((REPO/'competition/raidbench/replay_ui').glob('*.html'))+[Path(__file__)]
    return stable_hash({p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in paths})
def link(r):
    if not r['valid']: return None
    query={'arm':r['arm']}
    if r['arm']!='fixed_air':query['sample']=r['decoding_seed']
    return r['replay']+'?'+urlencode(query)

STYLE="""*{box-sizing:border-box}html{color-scheme:light dark;font:16px/1.5 system-ui,sans-serif}body{max-width:74rem;margin:auto;padding:clamp(1rem,4vw,3rem);background:#fbfaf5;color:#1e2f22}h1{font-size:clamp(2rem,4.5vw,3rem);margin:0}h2{margin:2rem 0 .5rem;font-size:1.35rem}p{max-width:75ch;margin:.5rem 0 .9rem}table{width:100%;border-collapse:collapse;text-align:left;font-variant-numeric:tabular-nums}table td,table th{border-bottom:1px solid #c8d0c5;padding:.68rem .55rem;vertical-align:top}thead th{border-block:1.5px solid #9baa9a;text-align:left}caption{text-align:left;font-weight:600;padding:0 0 .5rem}summary{cursor:pointer;font-weight:600;padding:.75rem 0}.note{font-size:.92rem;color:#4e5d52}.result{color:#4e5d52;white-space:nowrap}.sample{display:block;margin-block:.32rem}.sample a{font-weight:550}a{color:#165b3c;text-underline-offset:.15em}a:focus-visible,summary:focus-visible{outline:2px solid currentColor;outline-offset:3px}.replays .base{width:14%}.replays td{width:28%}nav{display:flex;gap:1rem;flex-wrap:wrap} .sroll{overflow-x:auto}@media(max-width:48rem){.replays,.replays tbody{display:block}.replays thead{position:absolute;clip-path:inset(50%);width:1px;height:1px;overflow:hidden}.replays tr{display:block;padding:.9rem 0;border-bottom:1px solid #bcc9be}.replays tbody th,.replays tbody td{display:block;width:auto;border:0;padding:.18rem 0}.replays td:before{content:attr(data-label);font-weight:600}.sample{display:inline-block;margin-right:1rem}}@media(prefers-color-scheme:dark){body{color:#e5eee5;background:#172019}.note,.result{color:#c1cfc3}a{color:#9ed9ae}}"""
def gallery(all_rows,report,partial):
    result=report['metrics']
    rank=sorted(result.keys() & set(LABEL),key=lambda a:(-result[a]['stars'],-result[a]['destruction_pct']))
    metrics=''.join('<tr><th scope="row">'+LABEL[a]+f'</th><td>{result[a]["stars"]:.2f}</td><td>{result[a]["destruction_pct"]:.2f}%</td><td>{sum(x["valid"] for x in all_rows if x["arm"]==a)}/{sum(x["arm"]==a for x in all_rows)}</td></tr>' for a in rank)
    listing=''
    arms=['fixed_air'] if partial else ['base','tuned','fixed_air']
    for board in BOARDS:
        listing+=f'<tr><th scope="row" class="base">Dev {board-899999:02d}<br><small>{board}</small></th>'
        for arm in arms:
            listing+=f'<td data-label="{LABEL[arm]}">'
            for r in [r for r in all_rows if r['arm']==arm and r['map_seed']==board]:
                s=r['decoding_seed']; score=r['result']; name=f'Seed {s}' if s is not None else 'Watch'
                if not r['valid']:
                    listing+=f'<span class="sample"><details><summary>{name} — no raid</summary><span>{esc(str(r["error"]))}. Scored 0 stars and 0%.</span></details></span>'
                else:
                    href=esc(link(r),quote=True);st=score['stars']
                    listing+=f'<span class="sample"><a href="{href}">{name}</a> <span class="result">{st} {"star" if st==1 else "stars"}, {score["destruction_pct"]:.1f}%</span></span>'
            listing+='</td>'
        listing+='</tr>'
    navbar='' if partial else '<nav><a href="results.csv">Download scores</a><a href="summary.json">Results and paired intervals</a></nav>'
    title='Scripted air replays' if partial else 'Inkling development raids'
    desc='Twelve scripted raids on the Split Keep development bases.' if partial else 'Army selection on 12 Split Keep development bases. Scores are means per base.'
    datasetnote='' if partial else f'<p class="note">{NOTE}</p>'
    return f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{title}</title><style>{STYLE}</style></head><body><main><h1>{title}</h1><p>{desc}</p>{navbar}<h2>Scores</h2><div class="sroll"><table><thead><tr><th scope="col">Army draft</th><th scope="col">Mean stars</th><th scope="col">Mean destruction</th><th scope="col">Legal drafts</th></tr></thead><tbody>{metrics}</tbody></table></div>{datasetnote}<h2>Watch a raid</h2><table class="replays"><thead><tr><th scope="col">Base</th>{''.join(f'<th scope="col">{LABEL[a]}</th>' for a in arms)}</tr></thead><tbody>{listing}</tbody></table><p class="note">These are simulated raids with one decision per second. No frozen test base was generated or scored.</p></main></body></html>'''
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--fixed-only',action='store_true')
    ap.add_argument('--workers',type=int,default=5)
    args=ap.parse_args()
    inputs,base=source()
    rows=[dict(map_seed=s,battle_seed=s,arm='fixed_air',decoding_seed=None,valid=True,draft=base,
               family='split_keep') for s in BOARDS]
    if not args.fixed_only:
        entries=read(OUT/'drafts.json')
        entries=entries if isinstance(entries,list) else entries['rows']
        assert len(entries)==72 and {(r['arm'],r['map_seed'],r['decoding_seed']) for r in entries}=={(a,s,d) for a in ('base','tuned') for s in BOARDS for d in SEEDS}
        for r in sorted(entries,key=lambda r:(r['map_seed'],r['arm'],r['decoding_seed'])):
            assert type(r['valid']) is bool and r.get('family','split_keep')=='split_keep' and r.get('battle_seed',r['map_seed'])==r['map_seed']
            if r['valid']: r['draft']=parse_draft(r['draft'])
            elif not r.get('error') or r.get('draft') is not None: raise ValueError('illegal draft missing actual failure reason')
            r['battle_seed']=r['map_seed'];r['family']='split_keep'
            if 'trace' in r:r['trace_summary']=[{k:v for k,v in e.items() if k in ('event','group','id','error')} for e in r['trace']]
            rows.append({k:r[k] for k in ('arm','map_seed','battle_seed','family','decoding_seed','valid','draft','error','trace_summary') if k in r})
    unique={}
    sha=code_hash()
    for r in rows:
        if r['valid']: unique[r['map_seed'],stable_hash(r['draft'])]=(sha,r['map_seed'],inputs[r['map_seed']]['geometry_sha256'],r['draft'])
    with ProcessPoolExecutor(max_workers=args.workers) as pool: recs=list(pool.map(play,unique.values()))
    idx={(m['map_seed'],m['draft_sha256']):m for m in recs}
    assert len({m['replay'] for m in recs})==len(recs)
    for r in rows:
        if r['valid']:
            m=idx[r['map_seed'],stable_hash(r['draft'])]
            for k in ('draft_sha256','geometry_sha256','result','cast','unspent','replay','frames','replay_sha256'):r[k]=m[k]
            r['watch']=link(r)
            if r['arm']=='fixed_air':assert r['result']==next(c['result'] for c in inputs[r['map_seed']]['candidates'] if c['id']=='fixed_air')
        else:r.update(result={'stars':0,'destruction_pct':0.0},replay=None,watch=None)
    by_arm={a:[r['result'] for r in rows if r['arm']==a] for a in LABEL}
    fixed_report={'metrics':{'fixed_air':{k:mean(r[k] for r in by_arm['fixed_air']) for k in ('stars','destruction_pct')}}}
    if args.fixed_only:
        dump(OUT/'scripted-scores.json',rows)
        (OUT/'scripted.html').write_text(gallery(rows,fixed_report,True).replace('All development replays','All scripted replays'))
        print(json.dumps(fixed_report),flush=True);return
    board_results=[]
    for s in BOARDS:
        arm_rows={a:[r for r in rows if r['map_seed']==s and r['arm']==a] for a in LABEL}
        b={'family':'split_keep','map_seed':s,'battle_seed':s,'results':{**arm_rows,'fixed_air':arm_rows['fixed_air'][0]['result']}}
        board_results.append(b)
    metrics=summarize(board_results)
    for arm in LABEL:
        for key in ('stars','destruction_pct'):assert abs(metrics[arm][key]-mean(r[key] for r in by_arm[arm]))<1e-10
    comparisons={}
    for other in ('base','fixed_air'):
        counts={'wins':0,'ties':0,'losses':0,'star_wins':0,'star_ties':0,'star_losses':0}
        for b in board_results:
            def pair(a):
                rs=[b['results'][a]] if a=='fixed_air' else [r['result'] for r in b['results'][a]]
                return tuple(mean(r[k] for r in rs) for k in ('stars','destruction_pct'))
            a,d=pair('tuned'),pair(other);w='wins' if a>d else 'ties' if a==d else 'losses'
            counts[w]+=1;counts['star_'+('wins' if a[0]>d[0] else 'ties' if a[0]==d[0] else 'losses')]+=1
        comparisons['tuned_vs_'+other]=counts
    report=dict(split='dev',family='split_keep',n_boards=len(BOARDS),metrics=metrics,
                model_draft_seeds=list(SEEDS),simulated_or_equivalent=sum(r['valid'] for r in rows),
                unique_verified_replays=len(recs),invalid_drafts=sum(not r['valid'] for r in rows),
                fixed_air_cross_checked_boards=12,paired_boards=comparisons)
    dump(OUT/'summary.json',report);dump(OUT/'scored-raids.json',dict(rows=rows))
    fields=['map_seed','battle_seed','arm','decoding_seed','valid','stars','destruction_pct','destroyed','total_buildings','ticks','watch','error']
    with (OUT/'results.csv').open('w',newline='') as f:
        csvw=csv.DictWriter(f,fieldnames=fields);csvw.writeheader()
        for r in sorted(rows,key=lambda r:(r['map_seed'],r['arm'],r['decoding_seed'] or 0)):
            record=r|r['result'];csvw.writerow({k:record.get(k) for k in fields})
    html=gallery(rows,report,False);(OUT/'index.html').write_text(html)
    pages={p for p in re.findall('href="([^"#?]+)',html) if not p.startswith('http')}
    assert {m['replay'] for m in recs}<=pages
    assert all((OUT/p).is_file() for p in pages)
    bundle=OUT/'dev-raid-replays.zip'
    include=sorted(pages|{'index.html','scored-raids.json'})
    tmp=bundle.with_suffix('.tmp')
    with zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED,compresslevel=5) as z:
        for p in include:z.write(OUT/p,arcname=p)
    with zipfile.ZipFile(tmp) as z:
        assert len(z.namelist())==len(include) and z.testzip() is None
    tmp.replace(bundle)
    print(json.dumps(report),flush=True)

if __name__=='__main__':main()
