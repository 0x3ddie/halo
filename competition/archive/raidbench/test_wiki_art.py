import gzip
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from .roster import ROSTER
from .test_viewer import Page, sample
from .viewer import render_html
from .wiki_art import embedded_art, read_catalog, replay_kinds

UI = Path(__file__).with_name("replay_ui")


class WikiArtTests(unittest.TestCase):
    def test_manifest_covers_central_cc_and_the_draft_roster(self):
        with gzip.open(UI.parent / "measurements/inkling-central-cc/replay.json.gz", "rt") as f:
            replay = json.load(f)
        catalog = read_catalog()
        self.assertLessEqual(set(ROSTER) | replay_kinds(replay), set(catalog))
        for entry in catalog.values():
            for source in [entry, *entry.get("additional_sources", [])]:
                self.assertTrue(source["image"].startswith("https://static.wikia.nocookie.net/clashofclans/images/"))
                self.assertTrue(source["page"].startswith("https://clashofclans.fandom.com/wiki/"))
                self.assertTrue(source["variant"])
        shrine = catalog["guardian_shrine_longshot"]
        self.assertIn("composition", shrine)
        self.assertIn("Longshot", shrine["additional_sources"][0]["variant"])

    def test_scope_and_missing_cache(self):
        replay = sample()
        self.assertEqual(replay_kinds(replay), {"town_hall", "archer", "wall"})
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with (root / "town_hall.webp").open("wb") as f:
                # RIFF/WEBP header only: this test checks selection, not decoding.
                f.write(b"RIFF\x08\x00\x00\x00WEBPabcd")
            (root / "wall.webp").write_bytes(b"error response")
            entry = {"variant": "Level 1", "page": "https://example.org/one"}
            catalog = dict.fromkeys(["town_hall", "wall", "archer", "dragon"], entry)
            images = embedded_art(replay, root, catalog)
            self.assertEqual(set(images), {"town_hall"})
            self.assertTrue(images["town_hall"]["data"].startswith("data:image/webp;base64,"))
            self.assertEqual(images["town_hall"]["page"], entry["page"])

    def test_metadata_cannot_end_player_script(self):
        with patch(
            f"{render_html.__module__}.embedded_art",
            return_value={"wall": {"variant": "</script><img>", "page": "p", "data": "x"}},
        ):
            page = Page(render_html(sample()))
            self.assertFalse(any(tag == "img" for tag, _ in page.tags))
            self.assertEqual(json.loads(page.scripts["replay"]), sample())
            self.assertIn(r"\u003c/script\u003e", page.scripts["player"])

    @unittest.skipUnless(shutil.which("node"), "requires Node")
    def test_tiles_wall_and_mixed_troops(self):
        js = (UI / "wiki.js").read_text().replace("__WIKI_ART__", "{}")
        js += (UI / "field.js").read_text()
        js += """
const assert = require("node:assert/strict"), calls = [];
const ctx = new Proxy({}, {get:(o,k)=>k in o ? o[k] : (...args)=>calls.push([k,...args])});
const g = {ctx, canvas:{width:400,height:400}, sx:20, sy:20, cell:20, x:v=>20*v, y:v=>20*v};
const box=b=>b.footprint, clamp=(v,l,h)=>Math.max(l,Math.min(v,h));
for (const id of ['wall','town_hall','super_witch','super_yeti'])
  wikiImages.set(id,{id,naturalWidth:80,naturalHeight:100});
const draws=()=>calls.filter(a=>a[0]==='drawImage');
drawField({width:6,height:6,wall_health:[[1,2,10],[1,3,5]]},g);
assert.deepEqual(draws().map(a=>a[1].id),['wall','wall']);
assert.ok(Math.abs(draws()[1][3]-draws()[0][3]-20)<1e-9);
calls.length=0;
const b={kind:'town_hall',footprint:[2,1,3,4], hp:10};
drawStructure(b,g);
const [[_,im,x,y,w,h]]=draws();
assert.equal(im.id,'town_hall'); assert.equal(x+w/2,70);
assert.ok(y+h<=100 && y+h>98 && w<=60 && h<=84);
calls.length=0;
drawStructure({...b,hp:0},g);assert.equal(draws().length,0);
drawTroopPack([{unit:'super_witch',x:3,y:1},{unit:'super_yeti',x:3,y:1}],g);
assert.deepEqual(draws().map(a=>a[1].id),['super_witch','super_yeti']);
assert.ok(calls.some(([k,v])=>k==='fillText'&&v==='2'));
"""
        subprocess.run([shutil.which("node"), "-"], input=js, text=True, check=True)
