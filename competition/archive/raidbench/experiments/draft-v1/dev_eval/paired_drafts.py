"""Batched, resumable front end for the canonical RaidBench drafting contract.

Each board's original run_draft is replayed with its recorded model answers. At the
first uncached turn a suspension yields its exact next request to the GPU batch.
No decoding error or infrastructure failure is converted into a simulated loss.
"""
import hashlib
import json
import os
import sys
from pathlib import Path

SEEDS = (17,29,53)
BOARDS = tuple(range(900000,900012))
ARMS = ('base','tuned')
def bytes_hash(raw): return hashlib.sha256(raw).hexdigest()
def obj_hash(obj): return bytes_hash(json.dumps(obj,sort_keys=True,separators=(',',':')).encode())
def atomic(file, obj):
    tmp=file.with_name('.'+file.name+'.tmp')
    tmp.write_text(json.dumps(obj,separators=(',',':'),allow_nan=False)+'\n')
    os.replace(tmp,file)

class NeedCompletion(Exception):
    def __init__(self,chat): self.chat=chat

def run(bundledir, savedir, generate_batch, *, after_save=None):
    """Returns {'rows':[...]} and atomically writes drafts.json. Backend accepts (arm, seed, chats)."""
    root=Path(bundledir); savedir=Path(savedir); savedir.mkdir(parents=True,exist_ok=True)
    sys.path.insert(0,str(root.resolve()))
    from competition.raidbench import draft_contract as contract
    meta_bytes=(root/'bundle.json').read_bytes()
    meta=json.loads(meta_bytes)
    if meta['split']!='dev' or meta['contract']!=contract.VERSION or tuple(meta['sampling']['seeds'])!=SEEDS:
        raise ValueError('development bundle contract or sampling mismatch')
    for rel,want in meta['files'].items():
        if bytes_hash((root/rel).read_bytes()) != want: raise ValueError('bundle file changed: '+rel)
    boards=json.loads((root/'dev.json').read_text())
    if tuple(b['map_seed'] for b in boards)!=BOARDS or any(b['battle_seed']!=b['map_seed'] or b['family']!='split_keep' for b in boards):
        raise ValueError('wrong development assignments')
    for b in boards:
        if obj_hash(contract.draft_messages(b['observation']))!=b['public_prompt_sha256']:
            raise ValueError('development prompt differs from its original dataset prefix')
    settings=meta['sampling']
    statefile=savedir/'turns.json'
    bundle_id=bytes_hash(meta_bytes)
    state={'bundle_sha256':bundle_id,'turns':{}}
    if statefile.exists():
        state=json.loads(statefile.read_text())
        if state['bundle_sha256']!=bundle_id: raise ValueError('incompatible resume bundle')
    def checkpoint():
        atomic(statefile,state)
        if after_save: after_save()
    rows=[]
    for arm in ARMS:
        for seed in SEEDS:
            while True:
                pending=[]; group=[]
                for b in boards:
                    key=f'{arm}/{seed}/{b["map_seed"]}'
                    history=state['turns'].get(key,[])
                    n=0; trace=[]
                    def send(chat):
                        nonlocal n
                        if n==len(history): raise NeedCompletion(chat)
                        old=history[n]; n+=1
                        if obj_hash(chat)!=old['request_sha256']: raise ValueError('saved request differs from active contract')
                        return old['content']
                    row={'arm':arm,'decoding_seed':seed,**{k:b[k] for k in ('map_seed','battle_seed','family','public_prompt_sha256')},'trace':trace}
                    try:
                        draft=contract.run_draft(b['observation'],send,trace=trace,max_corrections=settings['max_validation_corrections'],max_inspections=settings['max_inspections'])
                    except NeedCompletion as req:
                        pending.append((key,req.chat)); continue
                    except contract.InvalidReply as e:
                        row.update(valid=False,error=str(e))
                    else:
                        row.update(valid=True,draft=draft)
                    if n!=len(history): raise ValueError('unused saved model replies in completed draft')
                    group.append(row)
                if not pending:
                    rows.extend(group); break
                print(f'{arm}, decoding seed {seed}: requesting {len(pending)} continuations ({len(group)} boards finished in group)',flush=True)
                texts=generate_batch(arm,seed,[chat for _,chat in pending])
                if not isinstance(texts,(list,tuple)) or len(texts)!=len(pending) or any(not isinstance(s,str) for s in texts):
                    raise TypeError('inference batch must return one string for each input conversation')
                for (key,chat),s in zip(pending,texts,strict=True):
                    state['turns'].setdefault(key,[]).append(dict(request_sha256=obj_hash(chat),content=s))
                checkpoint()
            print(f'{arm}, decoding seed {seed}: {sum(r["valid"] for r in group)} / {len(group)} legal drafts',flush=True)
            atomic(savedir/'partial-drafts.json',{'rows':rows})
            if after_save: after_save()
    if len(rows)!=2*len(SEEDS)*len(BOARDS): raise AssertionError('incomplete model rollouts')
    out={'contract':contract.VERSION,'split':'dev','sampling':settings,'bundle_sha256':bundle_id,'rows':rows}
    atomic(savedir/'drafts.json',out)
    if after_save: after_save()
    return out
