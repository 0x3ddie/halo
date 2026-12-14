"""Stage the 12 recorded development observations, rule tables and shared response validator."""
import hashlib
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SEEDS = tuple(range(900000, 900012))
MODULES = ("__init__", "draft_contract", "model", "strategy_policy", "strategy_rules", "strategy_abilities", "strategy_companions", "strategy_defenses", "strategy_siege", "strategy_traps", "combat_catalog", "goofy_layout", "roster", "spell_combat", "squad_combat")
TABLES = ("ability_sources.json","building_combat.json","cc_troop_ids.json","combat_levels.json.gz","spell_combat.json","squad_combat.json","trap_combat.json","troop_combat.json")
SETTINGS = {"seeds":[17,29,53],"temperature":0.2,"top_p":1.0,"max_completion_tokens":4096,"max_inspections":6,"max_validation_corrections":2}
def filehash(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def main(repo, data_dir, out):
    sys.path.insert(0,str(repo.resolve()))
    from competition.raidbench.draft_dataset import geometry
    from competition.raidbench.draft_contract import VERSION, draft_messages
    from competition.raidbench.draft_evaluate import stable_hash
    from competition.raidbench.strategy_maps import strategy_map
    from competition.raidbench.strategy_runner import scouting
    rd=repo/'competition/raidbench'
    original=rd/'experiments/draft-v1/manifest.json'
    assert filehash(original)=='488060a8e499cddc192c51d065d8c9dd38a0c88113dd51bebfdc48dd08028a7a'
    assert json.loads(original.read_text())['sampling']==SETTINGS
    origins=[r for l in (data_dir/'origins.jsonl').read_text().splitlines() if (r:=json.loads(l))['split']=='dev']
    scores=[r for l in (data_dir/'scores.jsonl').read_text().splitlines() if (r:=json.loads(l))['split']=='dev']
    prefixes=[json.loads(l)['messages'][:2] for l in (data_dir/'dev-sft.jsonl').read_text().splitlines()]
    assert tuple(r['seed'] for r in origins)==tuple(r['seed'] for r in scores)==SEEDS
    assert len(prefixes)==len(SEEDS)
    source={}
    for n in MODULES: source['competition/raidbench/'+n+'.py']=rd/(n+'.py')
    for n in TABLES: source['competition/raidbench/data/'+n]=rd/'data'/n
    source['paired_drafts.py']=ROOT/'paired_drafts.py'
    allowed=set(source)|{'dev.json','bundle.json'}
    out.mkdir(parents=True,exist_ok=True)
    unexpected=[str(p.relative_to(out)) for p in out.rglob('*') if p.is_file() and str(p.relative_to(out)) not in allowed]
    if unexpected: raise ValueError(f'Unexpected files in bundle: {unexpected}')
    for rel,p in source.items():
        dest=out/rel;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,dest)
    boards=[]
    for ix,(r,score,prefix) in enumerate(zip(origins,scores,prefixes,strict=True)):
        seed=SEEDS[ix]; assert r['family']==score['family']=='split_keep' and r['line']==ix+1
        layout=strategy_map('split_keep',seed)
        assert geometry(layout)==r['geometry_sha256']==score['geometry_sha256']
        obs=scouting(layout,seed)
        minimal={k:obs[k] for k in ('width','height','buildings','walls','zones','wall_max_hp','revealed_traps')}
        minimal['defense_state']={'facings':obs['defense_state']['facings']}
        assert draft_messages(minimal)==draft_messages(obs)==prefix
        boards.append({'map_seed':seed,'battle_seed':seed,'family':'split_keep','geometry_sha256':geometry(layout),'public_prompt_sha256':stable_hash(prefix),'observation':minimal})
    (out/'dev.json').write_text(json.dumps(boards,separators=(',',':'),allow_nan=False)+'\n')
    meta=dict(contract=VERSION,split='dev',sampling=SETTINGS,files={rel:filehash(out/rel) for rel in sorted(allowed-{'bundle.json'})})
    (out/'bundle.json').write_text(json.dumps(meta,indent=2)+'\n')
    print(f'Verified {len(boards)} exact development geometries and byte-identical prompts; staged {len(allowed)} allowlisted files.')
if __name__=='__main__':
    main(*(Path(p) for p in sys.argv[1:]))
