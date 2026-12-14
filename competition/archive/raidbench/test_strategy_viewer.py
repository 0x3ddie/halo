"""Check the same v2 JS embedded in the offline player; v1 is covered in test_viewer."""

import json
import shutil
import subprocess
import unittest
from copy import deepcopy

from .test_viewer import Page, sample
from .viewer import render_html
from .wiki_art import replay_kinds


class StrategicViewerTest(unittest.TestCase):
    def setUp(self):
        self.replay = sample()
        for frame in self.replay["frames"]:
            o = frame["observation"]
            o.update(
                loadout={
                    "army": {"archer": 1},
                    "siege": "wall_wrecker",
                    "cc_troops": {"dragon": 1},
                    "heroes": {"archer_queen": "unicorn"},
                    "spells": {},
                    "cc_spells": {"freeze": 1},
                },
                strategic_reserves={
                    "heroes": {"archer_queen": "unicorn"},
                    "spells": {},
                    "cc_spells": {"freeze": 0},
                    "cc_troops": {},
                },
                defenders=[{"unit": "ice_hound", "id": 21, "hp": 400, "max_hp": 500, "x": 1, "y": 1}],
                spell_state={"active": [{"spell": "freeze", "x": 0, "y": 1, "ends_at_s": 7}], "recalled": []},
            )
        self.replay["frames"][1]["action"] = {"type": "cast", "spell": "freeze", "x": 0, "y": 1, "source": "cc_spells"}

    def test_sources_remain_offline_and_enemy_images_selected(self):
        self.assertIn("ice_hound", replay_kinds(self.replay))
        page = Page(render_html(self.replay))
        self.assertEqual(json.loads(page.scripts["replay"]), self.replay)
        self.assertNotIn("__SPELL_RADII__", page.scripts["player"])
        self.assertNotIn("fetch(", page.scripts["player"])

    @unittest.skipUnless(shutil.which("node"), "requires Node")
    def test_spells_reserves_defenders_and_actions(self):
        replay = deepcopy(self.replay)
        replay["frames"][2]["observation"]["defenders"] = []
        page = Page(render_html(replay))
        boot = """
const assert=require('node:assert/strict'),nodes=new Map(),calls=[];
class E {
 constructor(){this.textContent='';this.style={};this.childNodes=[];this.width=this.height=500;this.value=1;this.events={}}
 setAttribute(){} appendChild(n){this.childNodes.push(n)} replaceChildren(){this.childNodes=[]}
 addEventListener(k,f){this.events[k]=f} getContext(){return new Proxy({},{get:(o,k)=>k in o?o[k]:(...a)=>calls.push([k,...a])})}
}
const document={getElementById(k){if(!nodes.has(k))nodes.set(k,new E());return nodes.get(k)},
 createElement:()=>new E(),createTextNode:s=>({textContent:s})};
const texts=n=>[n.textContent,...(n.childNodes||[]).flatMap(texts)].join(' ');
"""
        checks = r"""
render(1);
const o=frames[1].observation;
assert.equal(el('strategyDecision').textContent,'Cast donated Freeze at (0, 1)');
assert.equal(el('armyHint').textContent,'In reserve / drafted');
assert.match(texts(el('army')),/Donated spells.*Freeze.*0 \/ 1/);
assert.match(texts(el('army')),/Archer Queen with Unicorn.*In reserve/);
assert.equal(el('strategyLegend').hidden,false);
assert.match(texts(el('strategyEffects')),/Freeze.*3.5 tile radius.*6s left/);
assert.equal(spellAreas(o,{type:'cast',spell:'lightning',x:1,y:2})[1].instant,true);
const r=3.5*(500-2*pad)/o.width;
assert.ok(calls.some(([k,x,y,rx])=>k==='ellipse'&&Math.abs(rx-r)<0.00001));
assert.match(texts(el('cellInfo')),/Defending Ice Hound #21/);
assert.ok(sortedChanges(o,frames[2].observation).some(c=>c.kind==='defender'&&c.after===0));
assert.match(strategyAction({type:'deploy_siege',side:'N',slot:1},o),/Wall Wrecker from N, slot 1/);
assert.match(strategyAction({type:'open_siege'},o),/release reinforcements/);
assert.match(strategyAction({type:'deploy_cc',side:'W',slot:4},o),/Clan Castle reinforcements from W/);
assert.match(strategyAction({type:'deploy_hero',hero:'archer_queen',side:'E',slot:0},o),/Archer Queen with Unicorn/);
assert.match(strategyAction({type:'deploy_recalled',side:'S',slot:2},o,{spell_state:{recalled:[{id:4}]}}),/1 recalled unit from S/);
const back=JSON.parse(JSON.stringify(o)); back.units=[];back.spell_state.recalled=[{...o.units[0]}];
assert.ok(!strategyChanges(o,back).some(c=>c.change==='defeated'&&c.kind==='troop'));
"""
        subprocess.run(
            [shutil.which("node"), "-"],
            input=boot
            + "document.getElementById('replay').textContent="
            + json.dumps(page.scripts["replay"])
            + ";"
            + page.scripts["player"]
            + checks,
            text=True,
            capture_output=False,
            timeout=15,
            check=True,
        )
