import json
import shutil
import subprocess
import unittest
from copy import deepcopy
from html.parser import HTMLParser

from .viewer import render_html


class Page(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.tags, self.scripts, self.script = [], {}, None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))
        if tag == "script":
            self.script = dict(attrs)["id"]
            self.scripts[self.script] = ""

    def handle_data(self, data):
        if self.script:
            self.scripts[self.script] += data

    def handle_endtag(self, tag):
        if tag == "script":
            self.script = None


def sample():
    hall = {
        "kind": "town_hall",
        "x": 1,
        "y": 1,
        "hp": 100,
        "max_hp": 100,
        "targets": "none",
    }
    base = {
        "width": 3,
        "height": 3,
        "ticks": 0,
        "buildings": [hall],
        "walls": [[1, 0]],
        "wall_health": [[1, 0, 90]],
        "units": [],
        "remaining": {"archer": 1},
        "zones": {"W": [[0, 1]]},
        "stars": 0,
        "destroyed": 0,
        "total_buildings": 1,
        "destruction_pct": 0,
    }
    deployed = deepcopy(base)
    deployed.update(
        ticks=1,
        units=[{"id": 1, "unit": "archer", "x": 1, "y": 1, "hp": 20}],
        remaining={"archer": 0},
    )
    deployed["buildings"][0]["hp"] = 70
    final = deepcopy(deployed)
    final.update(ticks=2, stars=3, destroyed=1, destruction_pct=100)
    final["buildings"][0]["hp"] = 0
    return {
        "version": "0.1.0",
        "family": "reference",
        "seed": 0,
        "policy": "west",
        "army": {"archer": 1},
        "result": {},
        "frames": [
            {"observation": base, "action": None},
            {
                "observation": deployed,
                "action": {
                    "type": "deploy",
                    "unit": "archer",
                    "count": 1,
                    "side": "W",
                    "slot": 0,
                },
            },
            {"observation": final, "action": {"type": "wait"}},
        ],
    }


class ViewerTest(unittest.TestCase):
    def test_embedded_json_escapes_script_end_and_round_trips(self):
        replay = sample()
        replay["policy"] = (
            "</script><script>alert(1)</script><img src=x onerror=alert(2)>&\u2028"
        )
        page = Page(render_html(replay))
        self.assertEqual(set(page.scripts), {"replay", "player"})
        self.assertEqual(sum(tag == "script" for tag, _ in page.tags), 2)
        self.assertFalse(any(tag == "img" for tag, _ in page.tags))
        self.assertEqual(json.loads(page.scripts["replay"]), replay)
        self.assertNotIn("<", page.scripts["replay"])
        self.assertNotIn("innerHTML", page.scripts["player"])

    def test_standalone(self):
        page = Page(render_html(sample()))
        self.assertTrue(
            any(tag == "canvas" and a.get("id") == "board" for tag, a in page.tags)
        )
        self.assertFalse(
            any(key in a for tag, a in page.tags for key in ("src", "href"))
        )
        self.assertNotIn("fetch(", page.scripts["player"])
        slider = next(a for tag, a in page.tags if a.get("id") == "progress")
        self.assertEqual(slider["min"], "0")
        self.assertEqual(slider["step"], "1")

    def test_malformed_replay(self):
        for replay in [None, {}, {"frames": []}, {"frames": [{"observation": None}]}]:
            with self.assertRaises(ValueError):
                render_html(replay)

    @unittest.skipUnless(
        shutil.which("node"), "Node is needed to exercise canvas and controls"
    )
    def test_player_runtime(self):
        page = Page(render_html(sample()))
        # Exercise the exact embedded JavaScript with only the DOM primitives it uses.
        boot = r"""
const assert=require('node:assert/strict'), nodes=new Map(), calls=[], alarms=new Map();
class Node {
 constructor(id){this.textContent='';this.value=id==='speed'?'1':'';this.width=650;this.height=650;
 this.style={};this.events={};this.childNodes=[];this.attrs={}}
 addEventListener(k,f){this.events[k]=f} appendChild(n){this.childNodes.push(n)}
 replaceChildren(){this.childNodes=[]} setAttribute(k,v){this.attrs[k]=v}
 getContext(){return new Proxy({},{get:(o,k)=>k in o?o[k]:(...args)=>calls.push([k,...args]),
 set:(o,k,v)=>(o[k]=v,true)})}
 getBoundingClientRect(){return {left:0,top:0,width:650,height:650}}
}
const document={getElementById(id){if(!nodes.has(id))nodes.set(id,new Node(id));return nodes.get(id)},
 createElement:()=>new Node(),createTextNode:t=>({textContent:t})};
global.setInterval=(f,ms)=>{alarms.set(3,{f,ms});return 3};global.clearInterval=id=>alarms.delete(id);
"""
        checks = r"""
const E=id=>nodes.get(id), click=id=>E(id).events.click(), val=id=>E(id).textContent;
const input=v=>E('progress').events.input({target:{value:v}});
assert.equal(E('progress').max,2);assert.equal(E('progress').value,0);
assert.equal(E('prev').disabled,true);assert.equal(val('stars'),'☆☆☆');assert.equal(val('percent'),'0.0%');
assert.equal(E('cellInfo').childNodes[0].textContent,'Town Hall');
assert.match(E('cellInfo').childNodes[1].textContent,/100 \/ 100 HP/);
assert.ok(calls.some(([k,v])=>k==='fillText'&&v==='H'));assert.ok(!calls.some(([k])=>k==='drawImage'));
calls.length=0;click('next');assert.equal(E('progress').value,1);
assert.match(val('action'),/1 × archer from W, slot 0/);assert.match(val('active'),/1 active/);
assert.equal(E('army').childNodes[0].childNodes[1].textContent,'1 / 0');
assert.match(E('cellInfo').childNodes[1].textContent,/70 \/ 100 HP/);
assert.ok(E('cellInfo').childNodes.some(n=>n.textContent.includes('archer #1')));
assert.ok(calls.some(([k])=>k==='arc'));
assert.equal(E('nextStar').disabled,false);click('nextStar');
assert.equal(E('progress').value,2);assert.equal(E('nextStar').disabled,true);
input(999);assert.equal(E('progress').value,2);assert.equal(E('next').disabled,true);
assert.equal(val('stars'),'★★★');assert.equal(val('percent'),'100.0%');assert.equal(val('action'),'Wait');
assert.match(val('active'),/Last deployed/);assert.equal(val('clock'),'2 / 2 s');
assert.ok(calls.some(([k,v])=>k==='fillText'&&v==='×'));
input(-4);assert.equal(E('progress').value,0);click('prev');assert.equal(E('progress').value,0);
click('play');assert.equal(val('play'),'Pause');assert.equal(alarms.get(3).ms,1000);
alarms.get(3).f();assert.equal(E('progress').value,1);
E('speed').value='4';E('speed').events.change();assert.equal(alarms.get(3).ms,250);
alarms.get(3).f();assert.equal(alarms.size,0);assert.equal(val('play'),'Play');
click('play');assert.equal(E('progress').value,0);click('play');assert.equal(alarms.size,0);
E('board').events.keydown({key:'ArrowUp',preventDefault(){}});
assert.equal(val('cellTitle'),'Cell (1, 0)');assert.equal(E('cellInfo').childNodes[0].textContent,'Wall with 90 HP');
E('board').events.click({clientX:40,clientY:40});assert.equal(val('cellTitle'),'Cell (0, 0)');
"""
        setup = (
            "document.getElementById('replay').textContent="
            + json.dumps(page.scripts["replay"])
            + ";"
        )
        run = subprocess.run(
            [shutil.which("node"), "-"],
            input=boot + setup + page.scripts["player"] + checks,
            text=True,
            capture_output=True,
            timeout=10,
        )
        self.assertEqual(run.returncode, 0, run.stderr)
