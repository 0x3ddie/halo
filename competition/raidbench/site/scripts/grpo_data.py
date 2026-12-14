"""Train-only symmetry augmentation, with fresh simulation after every transform."""
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
from pathlib import Path
import json,sys
from competition.raidbench.unified import FIXED, SIDES, analysis
from competition.raidbench.strategy_engine import StrategicRaid
from competition.raidbench.paired_bases import score, strategy_map
from suite_policy import prompt
from competition.raidbench.unified import POINTS

def transform(layout, n):
    def xy(x,y,w,h):
        if n>=4:
            x=44-x-w
        for _ in range(n%4):
            x,y,w,h=44-y-h,x,h,w
        return [x,y,w,h]
    for b in layout["buildings"]+layout["placements"]:
        if "footprint" in b:
            x,y,w,h=b["footprint"]=xy(*b["footprint"])
            if "kind" in b:
                b.update(x=x+(w-1)//2,y=y+(h-1)//2)
    layout["walls"]=sorted(xy(x,y,1,1)[:2] for x,y in layout["walls"])

def pair(i):
    assert 0<=i<48
    seed=3100000+i
    family=("paired_rooms","central_keep","broken_lanes")[i%3]
    a=strategy_map(family,seed)
    transform(a,i%8)
    b=deepcopy(a)
    hall=next(x for x in b["buildings"] if x["kind"]=="town_hall")
    camp=max((x for x in b["buildings"] if x["kind"]=="army_camp"),key=lambda x:sum((x[k]-hall[k])**2 for k in ("x","y")))
    for key in ("x","y","footprint"):
        hall[key],camp[key]=camp[key],hall[key]
    rows=[]
    for layout in (a,b):
        obs=StrategicRaid(layout,deepcopy(FIXED),seed).observe()
        msg=prompt(dict(state=obs,phase="scout",probes=POINTS),paired=True)
        runs=[[score(layout,d,s) for d in SIDES] for s in (501,502,503)]
        reward=[sum(star+p/1000 for star,p in col)/3 for col in zip(*runs)]
        rows.append(dict(seed=seed,family=family,transform=i%8,messages=msg,runs=runs,reward=reward))
    return rows

if __name__=="__main__":
    with ProcessPoolExecutor(7) as pool,Path(sys.argv[1]).open("w") as f:
        for rows in pool.map(pair,range(48)):
            print(json.dumps(rows),file=f,flush=True)
