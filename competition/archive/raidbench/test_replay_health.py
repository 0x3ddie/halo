"""Real recording checks for the replay overlays. Run offline with Node."""

import gzip
import json
import shutil
import subprocess
import unittest
from pathlib import Path

from .roster import ROSTER

ROOT = Path(__file__).parent


@unittest.skipUnless(shutil.which("node"), "requires Node for the embedded player")
class ReplayHealthTests(unittest.TestCase):
    def test_entries_hit_bars_and_seeking(self):
        frames = json.loads(
            gzip.decompress(
                (ROOT / "measurements/inkling-central-cc/replay.json.gz").read_bytes()
            )
        )["frames"]
        js = """
const assert=require('node:assert/strict'), {frames,troopMaxHp}=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
const obs=i=>frames[i].observation, clamp=(v,l,h)=>Math.max(l,Math.min(h,v));
const box=b=>b.footprint||[b.x,b.y,1,1], wallMax=new Map(obs(0).wall_health.map(([x,y,hp])=>[x+','+y,hp]));
"""
        for name in ("health.js", "field.js"):
            js += (ROOT / "replay_ui" / name).read_text()
        js += """
const findLoss=(i,name)=>changesBetween(obs(i-1),obs(i)).find(v=>v.kind==='building'&&v.label===name);
const gold=[27,28,29].map(i=>findLoss(i,'Gold storage'));
assert.deepEqual(gold.map(c=>[c.before,c.after]),[[440,236],[236,83],[83,0]]);
const wound=changesBetween(obs(0),obs(1)).find(x=>x.kind==='troop'&&x.id===1);
assert.equal(wound.before,445);assert.equal(wound.max_hp,445);assert.ok(wound.after<445);
assert.equal(troopCapacity({unit:'unknown'}),null);
assert.equal(packHealth([{id:1,unit:'super_witch',hp:400},{id:2,unit:'super_yeti',hp:700}],null).max_hp,1205);
assert.equal(healthColor(0.2),hpTheme.critical);assert.deepEqual(changesBetween(null,obs(0)),[]);
assert.deepEqual(findLoss(27,'Gold storage'),gold[0]); // Seek back after frame 29.
const fills=[],ctx=new Proxy({}, {get:(o,k)=>k in o?o[k]:(...args)=>{if(k==='fillRect')fills.push([o.fillStyle,...args])}});
drawHpGauge(ctx,50,10,102,7,25,100,90,1);
assert.deepEqual(fills.slice(-2).map(c=>[c[0],c[3]]),[[hpTheme.loss,90],[hpTheme.critical,25]]);
fills.length=0; const g={ctx,x:v=>v*20,y:v=>v*20,sx:20,sy:20,cell:20};
drawEntries(obs(0),g,null);
assert.deepEqual(fills.filter(c=>c[0]===fieldPalette.entry).map(c=>[Math.floor(c[1]/20),Math.floor(c[2]/20)]),
                 Object.values(obs(0).zones).flat());
"""
        subprocess.run(
            [shutil.which("node"), "-e", js],
            input=json.dumps(
                {
                    "frames": frames,
                    "troopMaxHp": {k: v["hp"] for k, v in ROSTER.items()},
                }
            ),
            text=True,
            check=True,
            timeout=15,
        )
