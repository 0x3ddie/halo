"""Every wall join follows cardinal, currently surviving tiles on arbitrary maps."""

import json
import shutil
import subprocess
import unittest
from pathlib import Path
from xml.etree import ElementTree

from .blueprint import render_blueprint
from .layouts import get_layout
from .terminal_board import format_board
from .wall_topology import DIRECTIONS, wall_masks


def fixtures():
    cases = [[[2, 2]] + [[2 + dx, 2 + dy] for bit, dx, dy in DIRECTIONS if mask & bit] for mask in range(16)]
    # Diagonal-only neighbors, a duplicate, and a breached center.
    cases.extend(
        [
            [[1, 1], [2, 2], [3, 3], [1, 1]],
            [[1, 1, 200], [2, 1, 0], [3, 1, 20], [1, 2, 40]],
            [],
        ]
    )
    cases.extend(get_layout(name, 0)["walls"] for name in ("central_cc_longshot", "reference"))
    return cases


class WallTopologyTests(unittest.TestCase):
    def test_masks_and_removed_segments(self):
        cases = fixtures()
        for mask in range(16):
            self.assertEqual(wall_masks(cases[mask])[2, 2], mask)
        self.assertEqual(set(wall_masks(cases[16]).values()), {0})
        self.assertEqual(wall_masks(cases[17]), {(1, 1): 4, (3, 1): 0, (1, 2): 1})
        self.assertEqual(wall_masks([]), {})

    def test_blueprint_and_terminal_joins(self):
        native = get_layout("central_cc_longshot", 0)
        masks = wall_masks(native["walls"])
        svg = ElementTree.fromstring(render_blueprint(native))
        links = [el for el in svg.iter() if el.get("data-wall-mask") is not None]
        self.assertEqual(len(links), len(masks))
        for el in links:
            p = native["placements"][int(el.get("data-source-index"))]
            mask = masks[tuple(p["footprint"][:2])]
            self.assertEqual(el.get("data-wall-mask"), str(mask))
            paths = [child for child in el if child.tag.endswith("}path")]
            self.assertEqual(len(paths), bin(mask).count("1"))
        o = {"width": 5, "height": 5, "walls": fixtures()[15]}
        text = format_board(o, color=True)
        self.assertIn("┼", text)
        dead = {**o, "wall_health": [[x, y, 0 if [x, y] == [2, 2] else 5] for x, y in o["walls"]]}
        self.assertNotIn("┼", format_board(dead).splitlines()[4])
        self.assertEqual(format_board(dead).splitlines()[4], ".#.#.")

    @unittest.skipUnless(shutil.which("node"), "uses Node to test the embedded player")
    def test_canvas_topology_and_strokes_agree_with_maps(self):
        js = (Path(__file__).with_name("replay_ui") / "field.js").read_text()
        js += """
const assert = require('node:assert/strict'), cases = JSON.parse(require('fs').readFileSync(0,'utf8'));
const canvas = {width:100,height:100}, wikiImages = new Map(), fitWiki = ()=>false;
for (const [rows,expected] of cases){
  const got = wallTiles(rows);
  assert.deepEqual(Object.fromEntries(got.map(([x,y,m])=>[x+','+y,m])),expected);
  let strokes=[], batch=[];
  const ctx={save(){},restore(){},beginPath(){batch=[]},moveTo(x,y){batch.push([x,y])},
    lineTo(x,y){batch.at(-1).push(x,y)},stroke(){strokes.push(batch)},fillRect(){}};
  const g={ctx,canvas,sx:20,sy:20,cell:20,x:v=>v*20,y:v=>v*20};
  drawWalls({wall_health:rows, walls:[[99,99],[100,99]]},g);
  for (const layer of strokes) {
    const deltaY=layer[0] ? layer[0][1] % 20 : 0, e=[];
    for (const [x1,y1,x2,y2] of layer) {
      const a=(x1-10)/20, b=Math.round((y1-deltaY)/20), c=(x2-10)/20, d=Math.round((y2-deltaY)/20);
      assert.equal(Math.abs(a-c)+Math.abs(b-d),1);
      assert.ok(a+','+b in expected && c+','+d in expected);
      e.push(a+','+b+'/'+c+','+d);
    }
    const expectedEdgeCount=Object.values(expected).reduce((n,m)=>n + !!(m&2) + !!(m&4),0);
    assert.equal(new Set(e).size,expectedEdgeCount);
  }
}
"""
        data = [(rows, {f"{x},{y}": m for (x, y), m in wall_masks(rows).items()}) for rows in fixtures()]
        subprocess.run([shutil.which("node"), "-e", js], input=json.dumps(data), text=True, check=True)
