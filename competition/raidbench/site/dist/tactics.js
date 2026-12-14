(() => {
  'use strict';
  const $=id=>document.getElementById(id);
  const full=name=>name==='builder_s_hut'?'Builder’s hut':name.replaceAll('_',' ').replace(/^\w/,l=>l.toUpperCase());
  const names={E:'East',S:'South'};
  const pct=n=>Number(n).toFixed(2)+'%';
  const stars=n=>n+' '+(n===1?'star':'stars');
  const hp=n=>Math.round(n).toLocaleString('en-US');
  const scenarios=window.ClashBenchTactics.cases;
  const refs=window.ClashBenchScouts.cases;
  const urlSeed=()=>new URLSearchParams(location.search).get('base')==='900002'?900002:900001;
  let seed=urlSeed(), side=null, pick=null, result=null;
  const scenario=()=>scenarios.find(r=>r.seed===seed&&r.side===side);
  const village=()=>scenario()?.scout||refs.find(c=>c.seed===seed).scout;
  const baseName=()=>seed===900001?'Base 02':'Base 03';
  const percent=(x,y)=>Math.max(0,Math.min(1,x/y));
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
  function health(x,y,w,life){
    return '<rect x="'+x+'" y="'+y+'" width="'+w+'" height="5" rx="2" fill="#203021"/><rect x="'+(x+1)+'" y="'+(y+1)+'" width="'+(Math.max(.5,(w-2)*life))+'" height="3" rx="1.5" fill="'+(life>.5?'#92f05c':life>.2?'#ffcd48':'#eb5b4d')+'"/>';
  }
  function draw(){
    const s=village(), raid=scenario();
    const parts=Object.entries(art).map(([id,body])=>'<symbol id="tile-'+id+'" viewBox="0 0 30 30">'+body+'</symbol>').join('');
    let m='<defs><pattern id="grass" patternUnits="userSpaceOnUse" width="40" height="40"><rect width="40" height="40" fill="#86ba52"/><path fill="#81b54d" d="M0 0H20V20H0ZM20 20H40V40H20Z"/></pattern>'+parts+'</defs><rect width="440" height="440" fill="url(#grass)"/>';
    m+=Artwork.wallLayer(s.walls);
    const labels=[];
    s.buildings.forEach((b,i)=>{
      const [l,t,w,h]=b.footprint,name=full(b.kind)+' ('+b.x+', '+b.y+')';
      labels.push({name,i});
      m+='<g data-building="'+i+'"><title>'+name+'</title><rect x="'+(l*10+1)+'" y="'+(t*10+1)+'" width="'+(w*10-2)+'" height="'+(h*10-2)+'" rx="5" fill="#609143"/>';
      if(b.hp>0){
        m+=''+(Artwork.svg(b.kind,l*10-1,t*10-2,w*10+2,h*10+2)||'<use x="'+(l*10-1)+'" y="'+(t*10-1)+'" width="'+(w*10+2)+'" height="'+(h*10+2)+'" color="'+rgb(b.kind)+'" href="#tile-'+glyph(b)+'" pointer-events="none"/>')+'';
        if(b.hp<b.max_hp)m+=health(l*10,t*10-3,w*10,percent(b.hp,b.max_hp));
      }else{
        m+='<path d="M'+(10*l+4)+' '+(10*t+4)+'l'+(10*w-8)+' '+(10*h-8)+'m0 -'+(10*h-8)+'l-'+(10*w-8)+' '+(10*h-8)+'" stroke="#aec687" stroke-width="4"/>';
      }
      m+='</g>';
    });
    for(const tr of s.visible_traps||[])m+='<use href="#tile-trap" x="'+(tr.x*10-8)+'" y="'+(tr.y*10-8)+'" width="19" height="19"><title>'+full(tr.kind)+'</title></use>';
    if(raid){
      for(const spell of raid.active){
        const col=spell.spell==='freeze'?'#bceeff':'#ff99e1';
        m+='<circle cx="'+(spell.x*10+5)+'" cy="'+(spell.y*10+5)+'" r="22" fill="'+col+'" fill-opacity=".42" stroke="'+col+'" stroke-width="2"><title>'+full(spell.spell)+' active</title></circle>';
      }
      const groups=new Map();
      for(const [units,foe] of [[raid.units,false],[raid.defenders,true]])for(const u of units){
        const k=[u.x,u.y,foe].join(',');
        if(!groups.has(k))groups.set(k,{x:u.x*10+5,y:u.y*10+5,foe,units:[]});
        groups.get(k).units.push(u);
      }
      for(const {x,y,foe,units} of groups.values()){
        const life=units.reduce((v,u)=>v+u.hp/u.max_hp,0)/units.length;
        m+=Artwork.unit(units[0].unit,x,y,units.length,foe,life);
      }
      m+='<g id="highlight" pointer-events="none"></g>';
      for(const opt of raid.options){
        const x=opt.x*10+5,y=opt.y*10+5,on=(result||pick)===opt.id;
        m+='<g class="tk-mark" data-opt="'+opt.id+'"><title>'+opt.id+'. '+full(opt.kind)+' at '+opt.x+', '+opt.y+'</title><circle class="tk-ring" cx="'+x+'" cy="'+y+'" r="13.5" stroke="'+(on?'#111':'white')+'" stroke-width="2" fill="'+(on?'#ffc83d':'#111')+'"/><text x="'+x+'" y="'+(y+5)+'" fill="'+(on?'#111':'white')+'" text-anchor="middle" font-size="15" font-weight="700">'+opt.id+'</text></g>';
      }
    } else m+='<g id="highlight" pointer-events="none"></g>';
    $('village').innerHTML=m;
    $('village').setAttribute('aria-label',baseName()+(raid?', '+names[side]+' entry after '+raid.tick+' seconds. Choose A, B or C below.':'. Choose the east or south entry.'));
    $('building').innerHTML='<option value="">Inspect a building</option>'+labels.sort((a,b)=>a.name.localeCompare(b.name)).map(q=>'<option value="'+q.i+'">'+q.name+'</option>').join('');
    $('stats').textContent='Select a building on the map to see its stats.';
    $('legend').innerHTML=raid?'<span><i class="tk-blue"></i>Attackers</span>'+(raid.defenders.length?'<span><i class="tk-red"></i>Defenders</span>':'')+'<span><i class="tk-hp"></i>Health</span>':'<span><i class="hall-key"></i>Town Hall</span><span><i class="air-key"></i>Air defense</span><span><i class="wall-key"></i>Walls</span>';
    for(const k of ['E','S']){
      const marker=$('map-'+k);marker.disabled=!!side;marker.hidden=!!side&&k!==side;marker.setAttribute('aria-pressed',String((side||pick)===k));
    }
    if(raid&&(result||pick)){
      const opt=raid.options.find(o=>o.id===(result||pick));
      const b=s.buildings.findIndex(b=>b.kind===opt.kind&&b.x===opt.x&&b.y===opt.y);
      if(b!==-1)inspect(String(b));
    }
  }
  function inspect(v){
    $('building').value=v;
    if(v===''){ $('highlight').innerHTML='';$('stats').textContent='Select a building on the map to see its stats.';return;}
    const b=village().buildings[Number(v)];
    const [x,y,w,h]=b.footprint;
    $('highlight').innerHTML='<rect x="'+(x*10)+'" y="'+(y*10)+'" width="'+(w*10)+'" height="'+(h*10)+'" rx="6" stroke="#fff" stroke-width="2.5" fill="none"/>'+(b.hp>0&&b.range?'<circle cx="'+(b.x*10+5)+'" cy="'+(b.y*10+5)+'" r="'+(b.range*10)+'" stroke="#fff" stroke-width="1.5" stroke-dasharray="5 3" fill="#ffffff" fill-opacity=".09"/>':'');
    $('stats').textContent=b.hp>0?hp(b.hp)+' / '+hp(b.max_hp)+' HP'+(b.range?', range '+b.range+' tiles':'')+(b.dps?', '+b.dps+' DPS':'')+(b.targets!=='none'?' against '+(b.targets==='both'?'air and ground':b.targets):'')+'.':'Destroyed.';
  }
  $('building').onchange=e=>inspect(e.target.value);
  function setPick(id){
    if(result)return;
    pick=id;
    for(const btn of document.querySelectorAll('.tk-option'))btn.setAttribute('aria-pressed',String(id===btn.dataset.value));
    $('tk-commit').disabled=false;
    $('tk-commit').textContent=side?'Cast Freeze on '+pick:'Enter from the '+names[pick].toLowerCase();
    draw();
  }
  $('village').onclick=e=>{
    const opt=e.target.closest('[data-opt]');
    if(opt&&!result){setPick(opt.dataset.opt);return;}
    const b=e.target.closest('[data-building]');inspect(b?b.dataset.building:'');
  };
  for(const k of ['E','S'])$('map-'+k).onclick=()=>setPick(k);
  function option(id,label,detail=''){
    return '<button class="tk-option" type="button" data-value="'+id+'" aria-pressed="false"><span>'+id+'</span><span>'+label+(detail?'<small>'+detail+'</small>':'')+'</span></button>';
  }
  function render(){
    const r=scenario(), box=$('tk-decision');
    for(const el of document.querySelectorAll('[data-seed]'))el.setAttribute('aria-pressed',String(+el.dataset.seed===seed));
    const intro='<h2 class="cb-h3" tabindex="-1">';
    const go='<button type="button" class="cb-btn" id="tk-commit" disabled>';
    if(!r){
      box.innerHTML=intro+'Pick your entry side</h2><p>Send 17 dragons and 6 minions into '+baseName()+'. After the opening, you’ll choose which defense to freeze.</p><div class="tk-options tk-directions">'+option('E','East')+option('S','South')+'</div>'+go+'Choose an entry</button>';
      $('tk-note').textContent='Two development bases, two decisions. Both routes use the same army. The simulator handles deployment and all other spells.';
    }else if(!result){
      const list=r.options.map(o=>option(o.id,full(o.kind)+' ('+o.x+', '+o.y+')',hp(o.hp)+' HP, '+o.dps+' DPS, range '+o.range+' tiles')).join('');
      box.innerHTML=intro+'Where will you cast Freeze?</h2><div class="tk-icons"><span><b>0:'+String(r.tick).padStart(2,'0')+'</b> elapsed</span><span><b>'+r.units.length+'</b> attackers</span><span><b>'+r.freeze+'</b> Freeze left</span></div><p>Your army entered from the '+names[side].toLowerCase()+' and destroyed '+pct(r.destruction_pct)+' of the base. Choose one of the three marked defenses.</p><div class="tk-options">'+list+'</div>'+go+'Choose a target</button><button type="button" class="tk-continue" id="tk-return">Change entry</button>';
      $('tk-note').textContent='Select a target to see its range. The numbers on blue markers count attackers sharing a tile. The controller resumes after this cast.';
      $('tk-return').onclick=()=>reset(seed);
    }else{
      const selected=r.options.find(o=>o.id===result);
      const sorted=r.options.slice().sort((a,b)=>b.stars-a.stars||b.destruction_pct-a.destruction_pct);
      const rows=sorted.map(o=>'<tr class="'+(result===o.id?'my-row':'')+'"><th scope="row">'+o.id+'. '+full(o.kind)+(o.default?'<span class="mine">Controller pick</span>':'')+'</th><td>'+o.stars+'/3</td><td>'+pct(o.destruction_pct)+'</td></tr>').join('');
      box.innerHTML=intro+names[side]+' entry, target '+result+'</h2><div class="raid-summary"><strong>'+stars(selected.stars)+'</strong><span>'+pct(selected.destruction_pct)+' destruction</span></div><p>You froze the '+full(selected.kind).toLowerCase()+'. The army cleared '+selected.destroyed+' of '+selected.total_buildings+' buildings.</p><table class="scout-table tk-result-table"><thead><tr><th>Freeze target</th><th>Stars</th><th>Destruction</th></tr></thead><tbody>'+rows+'</tbody></table><button type="button" class="cb-btn" id="advance">Try the other base</button><div class="tk-extra"><button type="button" id="tk-restart">Restart this base</button><a href="replay.html?base='+seed+'&amp;side='+side+'">Watch controller replay</a></div>';
      $('tk-note').textContent='The map shows the moment of your decision. The replay follows the controller’s original spell choice.';
      $('advance').onclick=()=>reset(seed===900001?900002:900001);
      $('tk-restart').onclick=()=>reset(seed);
    }
    if(!result){
      box.querySelectorAll('button[data-value]').forEach(btn=>btn.onclick=()=>setPick(btn.dataset.value));
      $('tk-commit').onclick=()=>{
        if(!pick)return;
        if(!side)side=pick;else result=pick;
        pick=null;render();
        box.querySelector('h2').focus({preventScroll:true});
        if(matchMedia('(max-width:830px)').matches)(result?box:$('village')).scrollIntoView({block:result?'nearest':'start'});
      };
    }
    draw();
  }
  function reset(s){
    seed=s;side=null;pick=null;result=null;
    const url=new URL(location.href);url.searchParams.set('base',s);
    try{history.replaceState(null,'',url);}catch{}
    render();
    if(matchMedia('(max-width:830px)').matches)document.querySelector('.tk-bases').scrollIntoView({block:'start'});
  }
  document.querySelectorAll('[data-seed]').forEach(el=>el.onclick=()=>reset(+el.dataset.seed));
  render();
})();
