const assert=require("node:assert/strict");
global.window={};
require("../dist/artwork.js");
require("../dist/data/scouts.js");
const {walls}=window.Artwork;
assert.deepEqual(walls([[0,0],[1,1]]).links,[]);
assert.deepEqual(walls([[43,0],[0,1]]).links,[]);
assert.deepEqual(walls([[1,0],[2,0,0],[3,0]]).links,[]);
assert.equal(walls([[0,1],[1,1],[2,1],[1,0],[1,2]]).links.length,4);
assert.equal(walls([[1,1],[2,1],[3,1]]).posts.length,2);
function check(tiles){
  const {links}=walls(tiles);
  const expected=[];
  for(const [x,y] of tiles)for(const [u,v] of tiles)
    if((x===u&&y+1===v)||(y===v&&x+1===u))expected.push([x,y,u,v].join());
  assert.deepEqual(links.map(edge=>edge.join()).sort(),expected.sort());
}
for(const c of window.ClashBenchScouts.cases)check(c.scout.walls);
window.raidData={};
for(const seed of [900001,900002]){
  require('../dist/data/replays/'+seed+'.js');
  const map=window.raidData[seed];
  for(const side of ['S','E']){
    const states=new Set(map[side].frames.map(f=>JSON.stringify(f[5])));
    for(const removed of states)check(map.layout.walls.filter((_,i)=>!JSON.parse(removed).includes(i)));
  }
}
console.log('Verified all 12 maps, replay breaches, corners, gaps and grid boundaries');
