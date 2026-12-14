(()=>{
'use strict';
const $=id=>document.getElementById(id), full=n=>n.replaceAll('_',' ').replace(/^\w/,c=>c.toUpperCase());
const text=(id,value)=>$(id).textContent=value;
const names={army:'Army composition',scout:'Base analysis',plan:'Strategy planning',adapt:'Adaptation',full:'Full raid'};
const short={army:'Army',scout:'Scout',plan:'Plan',adapt:'Adapt',full:'Full raid'};
const intro={army:'Edit the example army. Camp troops and squads share 352 spaces. You have 60 donated troop spaces, 11 home spell spaces and 4 donated spell spaces. The controller deploys your draft.',scout:'Mark the Town Hall, count air-capable defenses covering each probe, then select an entry side. Tap buildings to inspect their range. Coverage uses distance between centers.',plan:'Edit the deployment order and spell timing. Each line advances one second. Use a wait to leave a gap. Once submitted, this plan runs without intervention.',adapt:'The east attack has reached second seven. Tap a tile to place the next Freeze. The same controller will finish the raid.',act:'Follow the schedule or replace the next order. Each replacement advances the clock by one second. Finish plan runs the remaining orders.'};
const query=new URLSearchParams(location.search);
let task=Object.hasOwn(names,query.get('task'))?query.get('task'):'army',board=Number(query.get('board'))||1;
if(!Number.isInteger(board)||board<1||board>12)board=1;
let answers=[],current,state,request=0;
const stringify=v=>JSON.stringify(v,null,2), fmt=n=>Number(n).toFixed(2)+'%';
const ref=()=>suite.rows.find(x=>x.task===task&&x.board===board);
const label=n=>'Base '+String(n).padStart(2,'0');
for(let b=1;b<=12;b++)$('board').add(new Option(label(b),String(b)));
$('board').value=String(board);
$('board').onchange=()=>{board=+$('board').value;reset()};
for(const [key,name] of Object.entries(names)){
 const button=document.createElement('button');button.textContent=short[key];button.dataset.task=key;button.onclick=()=>{task=key;reset()};$('tasks').append(button);
 const a=suite.means[key];
 $('rows').insertAdjacentHTML('beforeend','<tr><th scope="row"><a href="?task='+key+'">'+name+'</a></th><td>'+a.valid+'/12</td><td>'+a.stars.toFixed(2)+'</td><td>'+fmt(a.destruction_pct)+'</td></tr>');
}
  const art = {
    hall:'<rect x="1" y="1" width="28" height="28" rx="5" fill="#874719"/><rect x="4" y="8" width="22" height="18" fill="#ffcc68"/><path d="M2 13 15 2 28 13 V17 H2Z" fill="#ee8328" stroke="#913e0c" stroke-width="1.6" stroke-linejoin="round"/><path d="M9 12 15 6 21 12Z" fill="#ffe692"/><path d="M12 26v-5a3 3 0 1 1 6 0v5" fill="#6f310e"/>',
    air:'<rect x="2" y="2" width="26" height="26" rx="7" fill="#46255b"/><path d="M15 3 27 15 15 27 3 15Z" fill="#8654b6"/><path d="M15 5 22 21 15 17 8 21Z" fill="#fbefc2" stroke="#45265e" stroke-width="1.2"/>',
    fort:'<path d="M3 4H9V9H13V4H17V9H21V4H27V27H3Z" fill="#d6dfe2" stroke="#3f4a53" stroke-width="2"/><path d="M6 14H24V25H6Z" fill="#6f7b87"/><path d="M12 26V20a3 3 0 0 1 6 0V26Z" fill="#2f3946"/>',
    tower:'<rect x="2" y="2" width="26" height="26" rx="5" fill="#384253"/><path d="M9 5H21L26 11V20L21 25H9L4 20V11Z" fill="#7d899f"/><circle cx="15" cy="15" r="7.5" fill="#454a5f"/><circle cx="15" cy="15" r="3.5" fill="#ffd285"/>',
    magic:'<rect x="2" y="2" width="26" height="26" rx="6" fill="#353147"/><path d="M15 3 25 14 15 26 5 14Z" fill="#625675"/><path d="M16 5 9 16H14L13 24 21 12H16Z" fill="#f6b7df"/>',
    house:'<rect x="2" y="3" width="26" height="25" rx="5" fill="#77654b"/><rect x="4" y="6" width="22" height="19" rx="3" fill="#fbe5b2"/><path d="M4 14 15 4 26 14V17H4Z" fill="#9b6753"/><path d="M12 25v-6h6v6" fill="#925b45"/>',
    resource:'<circle cx="15" cy="15" r="13" fill="#705228"/><circle cx="15" cy="15" r="11" fill="currentColor"/><path d="M8 11A8 8 0 0 1 17 7" fill="none" stroke="#fff" opacity=".75" stroke-linecap="round" stroke-width="3"/><path d="M7 19a10 9 0 0 0 16 0" fill="none" stroke="#704533" opacity=".35" stroke-width="2"/>',
    camp:'<rect x="2" y="2" width="26" height="26" rx="6" fill="#6a5a40"/><path d="M4 23 15 5 26 23Z" fill="#e3cc90"/><path d="M11 23 15 15 19 23" fill="#66533d"/><path d="M15 5V1H24L21 4 24 7H15" fill="#d36e44"/>',
    trap:'<circle cx="14" cy="17" r="10" fill="#363237" stroke="#f7e6a7" stroke-width="2"/><path d="M18 11Q17 3 24 5" fill="none" stroke="#38333a" stroke-width="3"/><circle cx="24" cy="5" r="3.4" fill="#f5a22b"/>'
  };
  function glyph(b) {
    if(b.kind==='town_hall')return 'hall';
    if(b.kind==='clan_castle')return 'fort';
    if(['air_defense','air_sweeper'].includes(b.kind))return 'air';
    if(/wizard|monolith|inferno|tesla/.test(b.kind))return 'magic';
    if(b.targets!=='none')return 'tower';
    if(/gold|elixir/.test(b.kind))return 'resource';
    return b.kind==='army_camp'?'camp':'house';
  }
  const rgb = k => k.includes('gold')?'#ffc83d':k.includes('dark')?'#6a5194':'#ec96d7';
  function draw() {
    const s=state;
    const parts=Object.entries(art).map(([id,body])=>'<symbol id="tile-'+id+'" viewBox="0 0 30 30">'+body+'</symbol>').join('');
    let m='<defs><pattern id="grass" patternUnits="userSpaceOnUse" width="40" height="40"><rect width="40" height="40" fill="#86ba52"/><path fill="#81b54d" d="M0 0H20V20H0ZM20 20H40V40H20Z"/></pattern>'+parts+'</defs><rect width="440" height="440" fill="url(#grass)"/>';
    m+=Artwork.wallLayer(s.wall_health??s.walls);

    s.buildings.forEach((b,i)=>{
      const [l,t,w,h]=b.footprint, name=full(b.kind)+' ('+b.x+', '+b.y+')';
      if(b.hp<=0)return;
      m+='<g data-building="'+i+'"><title>'+name+'</title><rect x="'+(l*10+1)+'" y="'+(t*10+1)+'" width="'+(w*10-2)+'" height="'+(h*10-2)+'" rx="5" fill="#609143"/>'+(Artwork.svg(b.kind,l*10-1,t*10-2,w*10+2,h*10+2)||'<use x="'+(l*10-1)+'" y="'+(t*10-1)+'" width="'+(w*10+2)+'" height="'+(h*10+2)+'" color="'+rgb(b.kind)+'" href="#tile-'+glyph(b)+'" pointer-events="none"/>')+'</g>';
    });
    (s.visible_traps||s.revealed_traps||[]).forEach((t,i)=>{
      m+='<g data-building="'+(i+s.buildings.length)+'"><title>'+full(t.kind)+'</title><use href="#tile-trap" x="'+(t.x*10-8)+'" y="'+(t.y*10-8)+'" width="19" height="19"/></g>';

    });
    for(const b of s.buildings){
      if(b.hp>0&&b.hp<b.max_hp)m+='<rect x="'+b.footprint[0]*10+'" y="'+(b.footprint[1]*10-3)+'" width="28" height="4" fill="#35392e"/><rect x="'+b.footprint[0]*10+'" y="'+(b.footprint[1]*10-3)+'" width="'+(28*b.hp/b.max_hp)+'" height="4" fill="#85f981"/>';
    }
    const stacks=new Map();
    for(const [team,enemy] of [[s.units||[],false],[s.defenders||[],true]])for(const u of team){
      if(u.hp<=0)continue;
      const id=[u.x,u.y,enemy].join();
      if(!stacks.has(id))stacks.set(id,{u,enemy,n:0,hp:0,max:0});
      const g=stacks.get(id);g.n++;g.hp+=u.hp;g.max+=u.max_hp;
    }
    for(const {u,enemy,n,hp,max} of stacks.values())m+=Artwork.unit(u.unit,u.x*10+5,u.y*10+5,n,enemy,hp/max);
    for(const [key,[x,y]] of Object.entries(current?.view.probes||{}))m+='<circle cx="'+(10*x+5)+'" cy="'+(10*y+5)+'" r="10" fill="black"/><text x="'+(10*x+5)+'" y="'+(10*y+9)+'" fill="white" text-anchor="middle" font-size="12">'+key+'</text>';
    $('village').innerHTML=m+'<g id="cursor" pointer-events="none"></g>';
    $('readout').innerHTML='<strong>'+label(board)+'</strong><span>'+(s.ticks||0)+' s</span><span>'+(s.stars||0)+' ★</span><span>'+fmt(s.destruction_pct||0)+'</span>';
    text('inspect','Select a building to see its location, health and range.');
}
function pin(x,y,r=0){
 $('cursor').innerHTML='<circle cx="'+(10*x+5)+'" cy="'+(10*y+5)+'" r="'+(r*10||13)+'" stroke="#fff" stroke-width="2" fill="#fff" fill-opacity=".2"/>';
}
$('village').onclick=e=>{
 const box=$('village').getBoundingClientRect(),i=e.target.closest('[data-building]')?.dataset.building,b=state.buildings[i];
 let x=Math.floor(44*(e.clientX-box.left)/box.width),y=Math.floor(44*(e.clientY-box.top)/box.height);
 if(b){x=b.x;y=b.y}
 pin(x,y,current?.view.phase==='scout'?b?.range:0);
 text('inspect',b?full(b.kind)+' at ('+x+', '+y+'). '+Math.round(b.hp)+' HP. Range '+b.range+'. Targets '+b.targets+'. '+b.dps+' DPS.':'Tile ('+x+', '+y+').');
 if(current?.view.phase==='adapt')$('reply').value=stringify({x,y});
 if(current?.view.phase==='scout'&&b?.kind==='town_hall')edit(a=>a.hall=[x,y]);
};
function edit(fn){try{let a=JSON.parse($('reply').value);fn(a);write(a)}catch{text('notice','Correct the JSON before using the shortcuts.')}}
function preview(){
  let army=state?.loadout?.army;
  if(current?.view.phase==='army'){try{army=JSON.parse($('reply').value).army}catch{army=null}}
  Artwork.roster($('army-preview'),army);
}
$('reply').addEventListener('input',preview);
function write(a){$('reply').value=a.actions?'{"actions":[\n'+a.actions.map(x=>'  '+JSON.stringify(x)).join(',\n')+'\n]}':stringify(a);preview()}
function quick(label,fn){const b=document.createElement('button');b.textContent=label;b.onclick=fn;$('quick').append(b)}
function show(data){
 current=data;const v=data.view;state=v.state||data.state;draw();
 $('live').hidden=v.done;$('completed').hidden=!v.done;text('notice','');
 text('observation',stringify(v));text('title',v.done?names[task]:task==='full'?({army:'Draft your army',plan:'Plan your opening',act:'Control the raid'}[v.phase]):names[task]);
 if(v.done){
   text('intro',v.valid?'Simulation complete in '+v.ticks+' seconds.':'The simulator rejected this submission.');
   text('outcome',v.valid?v.stars+' / 3 stars, '+fmt(v.destruction_pct):'Invalid response');
   let detail=v.error||'';
   if(v.valid&&v.camp_used!==undefined)detail+='Camp '+v.camp_used+'/352, donated troops '+v.cc_used+'/60, spells '+v.spell_used+'/11, donated spells '+v.cc_spell_used+'/4. ';
   if(v.valid&&v.overrides!==undefined)detail+=v.overrides+' live overrides.';
   if(v.valid&&task==='scout')detail+='Town Hall '+(v.hall_correct?'correct':'incorrect')+'. '+v.coverage_correct+'/4 coverage counts correct. Actual counts '+JSON.stringify(v.answer.coverage)+'.';
   if(v.valid&&task==='plan')detail+=v.plan_length+' scheduled seconds.';
   text('detail',detail);text('back',v.valid?'Try again':'Edit response');return;
 }
 text('intro',intro[v.phase]);$('quick').replaceChildren();write(data.example);
 text('label',v.phase==='act'?'Next action or follow command':'Agent response');
 text('submit',({army:task==='full'?'Use this army':'Run this army',plan:task==='full'?'Start raid':'Run plan',scout:'Score scout',adapt:'Cast Freeze',act:'Apply action'})[v.phase]);
 $('finish').hidden=v.phase!=='act';
 if(['scout','plan'].includes(v.phase))for(const s of 'NESW')quick(s,()=>edit(a=>{if(a.actions){for(const x of a.actions)if(x.side)x.side=s}else a.side=s}));
 if(v.phase==='act'){
  quick('Follow 5 seconds',()=>send({type:'follow',seconds:5}));
  quick('Use scheduled order',()=>write(v.scheduled));
  quick('Wait',()=>write({type:'wait'}));
  text('intro',intro.act+' Next order is '+full(v.scheduled.type)+'.');
 }
 if(v.phase==='army'){
  const trained=()=>write({...data.example,army:{electro_dragon:11,minion:11},cc_troops:{electro_dragon:2}});
  quick('SFT army',trained);
  if(query.get('draft')==='142')trained();
  quick('Dragon army',()=>write(data.example));
  quick('Ground army',()=>write({...data.example,army:{super_witch:5,electro_titan:3,healer:4},siege:'wall_wrecker'}));
  quick('Roster and stats',()=>{$('protocol').open=true;text('observation',stringify(v.rulebook));$('protocol').scrollIntoView({block:'nearest'})});
 }
 if(v.phase==='adapt')pin(data.example.x,data.example.y);
}
async function load(){
 const id=++request;
 $('submit').disabled=true;$('finish').disabled=true;$('quick').replaceChildren();text('notice','Simulating…');
 try{
  if(location.protocol==='file:'||location.port!=='8894')throw Error('offline');
  const res=await fetch('/api/episode',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({task,board,answers})});
  const data=await res.json();if(id!==request)return;
  if(!res.ok)throw Error(data.error||'Simulation failed');
  show(data);
 }catch(err){
  if(id!==request)return;
  current=null;state=ClashBenchScouts.cases[board-1].scout;draw();$('live').hidden=true;$('completed').hidden=true;
  text('title',names[task]);text('intro',({army:'Inspect a submitted army and its housing limits.',scout:'Read the village and inspect the scripted entry choice.',plan:'Inspect the orders committed before deployment.',adapt:'Review a Freeze decision made seven seconds into the raid.',full:'Review a full raid from drafting to the last live order.'})[task]);
  text('observation',stringify(state));
  text('notice',err.message==='offline'?'Recorded mode. Explore the scripted run below or use the Python kit to score your own agent.':err.message);
  if(location.port==='8893')$('notice').insertAdjacentHTML('beforeend',' <a href="http://127.0.0.1:8894/agents.html?task='+task+'&board='+board+'">Open live simulator</a>');
 }finally{if(id===request){$('submit').disabled=false;$('finish').disabled=false}}
}
function reset(){
 answers=[];current=null;
 if(location.protocol!=='file:')history.replaceState(null,'','?task='+task+'&board='+board+location.hash);
 for(let b of $('tasks').children)b.setAttribute('aria-pressed',String(b.dataset.task===task));
 const r=ref();text('reference',r.result.stars+' stars, '+fmt(r.result.destruction_pct)+'. '+r.result.ticks+' seconds.');
 text('trace',stringify({decisions:r.inputs,executed:r.actions.filter(a=>a.type!=='wait')}));
 $('protocol').open=false;load()
}
function send(a){if(!$('submit').disabled){answers.push(a);load()}}
$('submit').onclick=()=>{try{send(JSON.parse($('reply').value))}catch{text('notice','Check the JSON syntax and submit again.')}};
$('finish').onclick=()=>send({type:'finish'});
$('reset').onclick=reset;
$('back').onclick=async()=>{if(current.view.valid)return reset();const bad=answers.pop();await load();if(bad&&typeof bad==='object')$('reply').value=stringify(bad)};
$('export').onclick=()=>{const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([stringify({task,board,answers,result:current.view,actions:current.actions})],{type:'application/json'}));a.download='clashbench-'+task+'-'+board+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)};
reset()
})();
