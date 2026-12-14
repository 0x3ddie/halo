(()=>{
const {maps,models,menus,contrasts,fixed}=window.transfer;
const $=id=>document.getElementById(id);
const fmt=x=>Math.abs(x)<.005?"0.00":x.toFixed(2), sign=x=>(x>0?'+':'')+fmt(x);
const ci=([d,l,h])=>sign(d)+' stars (95% interval '+sign(l)+' to '+sign(h)+')';
const dirs=['North','East','South','West'],armies=['dragons','electro dragons','super dragons'];
const name=k=>({'base':'Base Inkling','sft':'SFT','ppo':'PPO','grpo':'GRPO','sft-grpo':'SFT + GRPO','sft-ppo':'SFT + PPO','anthropic/claude-sonnet-5.5':'Claude Sonnet 5.5','google/gemini-3.8-flash':'Gemini 3.8 Flash'}[k]||k);
function row(id,values){
 const tr=document.createElement('tr');
 values.forEach((v,i)=>{const cell=document.createElement(i?'td':'th');cell.textContent=v;tr.append(cell)});
 $(id).append(tr);
}
const score=([s,d])=>[fmt(s),d.toFixed(1)+'%'];
for(const [n,m] of Object.entries(models)){
 row('full',[n,...score(m.raid)]);row('swap',[n,fmt(m.plan[0]),fmt(m.shuffled[0]),sign(m.delta[0])]);
 $('model').add(new Option(n,n));
}
for(const [n,m] of Object.entries(menus)){
 row('menu',[name(n),...score(m.mean)]);
 if(n!=='Best in hindsight')row('match',[name(n),fmt(m.mean[0]),fmt(m.other_maps),sign(m.mean[0]-m.other_maps)]);
}
$('learning').textContent='Adding GRPO to supervised training changed the score by '+ci(window.transfer.strategy_contrasts['sft-grpo vs sft'])+'. PPO tied supervised training on stars. Neither beat the fixed strategy.';
$('headline').textContent='On 16 new player-built bases, Inkling went from '+fmt(models['Base Inkling'].raid[0])+' to '+fmt(models['SFT 142'].raid[0])+' stars per raid after supervised training on synthetic maps.';
$('scale').textContent=contrasts['SFT 80 vs SFT 20']?'With both models trained for 40 updates, increasing the number of layouts from 20 to 80 changed the score by '+ci(contrasts['SFT 80 vs SFT 20'])+'.':'Each score averages 48 raids.';
$('confidence').textContent='Correct-map advantage for SFT 142 was '+ci(models['SFT 142'].delta)+'. The swap moves the army and plan together.';
$('pick').textContent='The fixed strategy sends '+armies[Math.floor(fixed/4)]+' from the '+dirs[fixed%4].toLowerCase()+'. On the training set, electro dragons won on 76 of 80 bases.';
maps.forEach((m,i)=>$('map').add(new Option((i+1)+'. '+m.name+' by @'+m.author,i)));
$('model').value='SFT 142';
const replay=document.querySelector('canvas').getContext('2d'),preview=$('preview').getContext('2d');
replay.scale(2,2);preview.scale(2,2);
$('practice-map').innerHTML=$('map').innerHTML;
let map,film,timer;
const clock=t=>Math.floor(t/60)+':'+String(t%60).padStart(2,'0');
function bar(c,x,y,hp,w){
 if(hp>=1)return;
 c.fillStyle='#26242b';c.fillRect(x-w/2-1,y-1,w+2,4);
 c.fillStyle=hp<.3?'#ff7055':'#b3ff66';c.fillRect(x-w/2,y,w*hp,2);
}
function paint(){draw(replay,+$('seek').value)}
function draw(c,frame){
 if(!film)return;
 const [t,s,d,changes,units,breaches]=film.frames[frame];
 const hp=new Map(changes),holes=new Set(breaches.map(String));
 c.fillStyle='#87b850';c.fillRect(0,0,440,440);
 c.fillStyle='#8ebf58';for(let i=0;i<44;i++)for(let j=i%2;j<44;j+=2)c.fillRect(i*10,j*10,10,10);
 Artwork.paintWalls(c,map.walls.filter(w=>!holes.has(String(w))));
 map.buildings.forEach(([k,x,y,w,h],i)=>{
  let v=hp.get(i)??1,a=10*x+w*5,b=10*y+h*5;
  if(v<=0){c.fillStyle='#5d523d65';c.fillRect(a-5,b-4,10,8);return}
  if(!Artwork.paint(c,k,a,b-2,11*w,12*h)){c.fillStyle=k==='town_hall'?'#ffad39':'#495875';c.fillRect(a-w*4,b-h*4,w*8,h*8)}
  bar(c,a,b-h*5-3,v,20);
 });
 for(const [k,x,y,v] of units){
  const a=x*10+5,b=y*10+5;
  if(!Artwork.paint(c,k,a,b,21,21)){c.fillStyle='#274ed5';c.beginPath();c.arc(a,b,5,0,Math.PI*2);c.fill()}
  bar(c,a,b-12,v,14);
 }
 if(c===preview)return;
 $('clock').textContent=clock(t)+' / '+clock(film.frames.at(-1)[0]);
 $('live').textContent=s+' '+(s===1?'star':'stars')+' at '+d.toFixed(1)+'% destruction';
}
function pause(){clearInterval(timer);timer=null;$('play').textContent='Play'}
function resetChoices(){$('feedback').textContent='Choose a side to see the average of three simulations.';for(const b of $('choices').children)b.setAttribute('aria-pressed','false')}
function select(){
 pause();map=maps[+$('map').value];
 const wanted=$('model').value;
 $('model').replaceChildren(...Object.keys(map.films).map(n=>new Option(n,n)));
 $('model').value=map.films[wanted]?wanted:'SFT 142';
 film=map.films[$('model').value];
 $('seek').max=film.frames.length-1;$('seek').value=0;
 $('plan').textContent='Main entry from the '+dirs['NESW'.indexOf(film.side)].toLowerCase()+'.';
 Artwork.roster($('roster'),film.army);
 if(!$('roster').children.length)$('roster').textContent=Object.entries(film.army).map(([k,v])=>v+' '+k.replaceAll('_',' ')).join(', ');
 $('outcome').textContent='Finished with '+film.raid[0]+' / 3 stars and '+film.raid[1].toFixed(1)+'% destruction.';
 $('credit').textContent='Layout by @'+map.author+' on Goofy Goblins';$('credit').href=map.url;
 $('practice-map').value=$('map').value;
 $('challenge').textContent='Which side would you attack from? North is at the top.';
 resetChoices();paint();draw(preview,0);
}
dirs.forEach((side,i)=>{
 const b=document.createElement('button');b.textContent=side;b.onclick=()=>{
 resetChoices();b.setAttribute('aria-pressed','true');
 const start=+$('army').value*4,values=map.scores.slice(start,start+4);
 const best=values.reduce((a,v,j)=>v[0]>values[a][0]||(v[0]===values[a][0]&&v[1]>values[a][1])?j:a,0);
 $('feedback').textContent=side+' scored '+fmt(values[i][0])+' stars and '+values[i][1].toFixed(1)+'% destruction. '+dirs[best]+' ranked highest with '+fmt(values[best][0])+' stars and '+values[best][1].toFixed(1)+'% destruction.';
 };$('choices').append(b);
});
[...$('army').options].forEach((o,i)=>o.value=i);$('army').onchange=resetChoices;
$('practice-map').onchange=()=>{$('map').value=$('practice-map').value;select()};
$('map').onchange=$('model').onchange=select;$('seek').oninput=()=>{pause();paint()};
$('play').onclick=()=>{
 if(timer)return pause();
 const seek=$('seek');if(+seek.value===+seek.max)seek.value=0;
 $('play').textContent='Pause';timer=setInterval(()=>{seek.value=+seek.value+1;paint();if(+seek.value>=+seek.max)pause()},125);
};
$('triple').onclick=()=>{
 const i=maps.findIndex(m=>Object.values(m.films).some(f=>f.raid[0]===3));
 if(i<0)return;
 $('map').value=i;select();
 $('model').value=Object.keys(map.films).find(n=>map.films[n].raid[0]===3);
 select();replay.canvas.scrollIntoView({block:'center'});$('play').click();
};
window.addEventListener('artready',()=>{paint();draw(preview,0)});select();
})();

if(new URLSearchParams(location.search).get('triple')==='1')document.getElementById('triple').click();
