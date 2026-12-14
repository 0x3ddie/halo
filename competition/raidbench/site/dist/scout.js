(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const {cases, army} = window.ClashBenchScouts;
  Artwork.roster($('army-preview'),army.army);
  const directions = {N:'North',E:'East',S:'South',W:'West'};
  const sides = Object.keys(directions);
  const storeKey = 'clashbench.entry.dev.v1';
  const pad = n => String(n).padStart(2,'0');
  const full = name => name === 'builder_s_hut' ? 'Builder’s hut' : name.replaceAll('_',' ').replace(/^\w/,l=>l.toUpperCase());
  const decimal = n => n.toFixed(2);
  const pct = n => decimal(n)+'%';
  const stars = n => n+' '+(n===1?'star':'stars');
  const scores = () => cases.flatMap(c=>answers[c.id] ? [c.results[answers[c.id]]] : []);
  const mean = (rows, col) => rows.reduce((n,row)=>n+row[col],0)/rows.length;
  const title = i => 'Base '+pad(i+1);
  const memory = () => {
    try {
      const raw=JSON.parse(localStorage.getItem(storeKey)||'{}');
      return Object.fromEntries(cases.filter(c=>sides.includes(raw[c.id])).map(c=>[c.id,raw[c.id]]));
    } catch { return {}; }
  };
  let saved = true, answers = memory(), index = 1, choice = null;
  const save = () => {
    try {localStorage.setItem(storeKey,JSON.stringify(answers));}
    catch {saved=false;}
  };
  const armyList = counts => Object.entries(counts).map(([k,n])=>n+' × '+full(k)).join(', ');
  $('army-detail').innerHTML = [
    ['Troops', armyList(army.army)],['Spells',armyList(army.spells)],
    ['Clan Castle',armyList(army.cc_troops)+', '+armyList(army.cc_spells)],
    ['Siege',full(army.siege)],['Heroes and pets',Object.entries(army.heroes).map(([hero,pet])=>full(hero)+' with '+full(pet)).join('<br>')]
  ].map(([term,val])=>'<dt>'+term+'</dt><dd>'+val+'</dd>').join('');

  // Coordinates are in the simulator's 44×44 tile space. Each building uses its true footprint.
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
    const c=cases[index], s=c.scout;
    const parts=Object.entries(art).map(([id,body])=>'<symbol id="tile-'+id+'" viewBox="0 0 30 30">'+body+'</symbol>').join('');
    let m='<defs><pattern id="grass" patternUnits="userSpaceOnUse" width="40" height="40"><rect width="40" height="40" fill="#86ba52"/><path fill="#81b54d" d="M0 0H20V20H0ZM20 20H40V40H20Z"/></pattern>'+parts+'</defs><rect width="440" height="440" fill="url(#grass)"/>';
    m+=Artwork.wallLayer(s.walls);
    const labels=[];
    s.buildings.forEach((b,i)=>{
      const [l,t,w,h]=b.footprint, name=full(b.kind)+' ('+b.x+', '+b.y+')';
      labels.push({name,i});
      m+='<g data-building="'+i+'"><title>'+name+'</title><rect x="'+(l*10+1)+'" y="'+(t*10+1)+'" width="'+(w*10-2)+'" height="'+(h*10-2)+'" rx="5" fill="#609143"/>'+(Artwork.svg(b.kind,l*10-1,t*10-2,w*10+2,h*10+2)||'<use x="'+(l*10-1)+'" y="'+(t*10-1)+'" width="'+(w*10+2)+'" height="'+(h*10+2)+'" color="'+rgb(b.kind)+'" href="#tile-'+glyph(b)+'" pointer-events="none"/>')+'</g>';
    });
    s.visible_traps.forEach((t,i)=>{
      m+='<g data-building="'+(i+s.buildings.length)+'"><title>'+full(t.kind)+'</title><use href="#tile-trap" x="'+(t.x*10-8)+'" y="'+(t.y*10-8)+'" width="19" height="19"/></g>';
      labels.push({name:full(t.kind)+' ('+t.x+', '+t.y+')',i:i+s.buildings.length});
    });
    $('village').setAttribute('aria-label',title(index)+'. The Town Hall is at '+s.buildings[0].x+', '+s.buildings[0].y+'. Use the building list below to inspect the village.');
    $('village').innerHTML=m+'<g id="highlight" pointer-events="none"></g>';
    $('building').innerHTML='<option value="">Inspect a building</option>'+labels.sort((a,b)=>a.name.localeCompare(b.name)).map(b=>'<option value="'+b.i+'">'+b.name+'</option>').join('');
    $('stats').textContent='Select a building on the map to see its stats.';
  }
  function inspect(v) {
    const s=cases[index].scout;
    $('building').value=v;
    if(v==='') {
      $('highlight').innerHTML='';
      $('stats').textContent='Select a building on the map to see its stats.';
      return;
    }
    const b=s.buildings[+v];
    if(!b) {
      const trap=s.visible_traps[+v-s.buildings.length];
      $('stats').textContent='Visible trap, '+trap.status+'.';
      $('highlight').innerHTML='<circle cx="'+(trap.x*10+3)+'" cy="'+(trap.y*10+3)+'" r="12" stroke="#fff" stroke-width="2" fill="none"/>';
      return;
    }
    const [x,y,w,h]=b.footprint;
    $('highlight').innerHTML='<rect x="'+(x*10)+'" y="'+(y*10)+'" width="'+(w*10)+'" height="'+(h*10)+'" rx="6" stroke="#fff" stroke-width="2.5" fill="none"/>'+(b.range?'<circle cx="'+(b.x*10+5)+'" cy="'+(b.y*10+5)+'" r="'+(b.range*10)+'" stroke="#fff" stroke-width="1.5" stroke-dasharray="5 3" fill="#ffffff" fill-opacity=".09"/>':'');
    $('stats').textContent=b.hp.toLocaleString('en-US')+' HP'+(b.range?', range '+b.range+' tiles':'')+(b.dps?', '+b.dps+' DPS':'')+(b.targets!=='none'?' against '+(b.targets==='both'?'air and ground':b.targets):'')+'.';
  }
  $('village').addEventListener('click',e=>{
    const el=e.target.closest('[data-building]');
    inspect(el?el.dataset.building:'');
  });
  $('building').onchange=e=>inspect(e.target.value);
  $('base').innerHTML=cases.map((c,i)=>'<option value="'+i+'">'+title(i)+' of 12</option>').join('');
  const mapButtons={},radios={};
  for(const side of sides){
    const button=document.createElement('button');
    button.id='map-'+side;button.type='button';button.textContent=side;
    button.setAttribute('aria-label','Select '+directions[side].toLowerCase()+' on the map');
    button.onclick=()=>{pick(side); if(matchMedia('(max-width:830px)').matches) $('choose').scrollIntoView({block:'nearest'});};
    $('map-sides').append(button);
    mapButtons[side]=button;
    const label=document.createElement('label');
    label.innerHTML='<input type="radio" name="side" value="'+side+'">'+directions[side];
    $('sides').append(label);
    const input=label.querySelector('input'); input.onchange=()=>pick(side);radios[side]=input;
  }
  function pick(side) {
    if(answers[cases[index].id])return;
    choice=side;
    for(const k of sides) {
      mapButtons[k].setAttribute('aria-pressed',String(side===k));
      radios[k].checked=k===side;
    }
    $('attack').disabled=!choice;
    $('attack').textContent=choice?'Attack from the '+directions[side].toLowerCase():'Choose a side';
  }
  function showOutcome(c,side) {
    const r=c.results[side], order=sides.slice().sort((a,b)=>c.results[b][0]-c.results[a][0]||c.results[b][1]-c.results[a][1]);
    const win=order[0];
    const desc=win===side?'You chose the best entry on this base.':directions[win]+' scored highest with '+stars(c.results[win][0])+' and '+pct(c.results[win][1])+' destruction.';
    const hasReplay=c.seed===900001||c.seed===900002;
    const row=k=>{
      const [n,d]=c.results[k], link=hasReplay&&['E','S'].includes(k);
      const replay=link?'<a href="replay.html?base='+c.seed+'&amp;side='+k+'" aria-label="Watch the '+directions[k].toLowerCase()+' entry replay">Watch</a>':'';
      return '<tr'+(k===side?' class="my-row"':'')+'><th scope="row">'+directions[k]+(k===side?'<span class="mine">You</span>':'')+'</th><td>'+n+'/3</td><td>'+pct(d)+'</td>'+(hasReplay?'<td>'+replay+'</td>':'')+'</tr>';
    };
    $('outcome').innerHTML='<h2 tabindex="-1">'+directions[side]+' entry</h2><div class="raid-summary"><strong>'+stars(r[0])+'</strong><span>'+pct(r[1])+' destruction</span></div><p>'+desc+'</p><table class="scout-table"><thead><tr><th>Entry</th><th>Stars</th><th>Destruction</th>'+(hasReplay?'<th>Replay</th>':'')+'</tr></thead><tbody>'+order.map(row).join('')+'</tbody></table><button id="advance" class="cb-btn" type="button">'+(scores().length===12?'See my results':'Next unplayed base')+'</button>';
    $('advance').onclick=()=>{
      for(let j=1;j<=cases.length;j++){
        const i=(index+j)%cases.length;
        if(!answers[cases[i].id]){navigate(i);return;}
      }
      openScores();
    };
  }
  function show() {
    const c=cases[index], side=answers[c.id];
    $('base').value=String(index); $('played').textContent=scores().length+'/12';
    $('choose').hidden=!!side; $('outcome').hidden=!side;
    $('outcome').innerHTML=''; $('army-detail').parentElement.open=false;
    draw();
    for(const k of sides) {
      mapButtons[k].disabled=!!side;
      mapButtons[k].setAttribute('aria-pressed',String(k===side));
    }
    if(side)showOutcome(c,side); else pick(null);
  }
  function fromURL(){
    const seed=Number(new URLSearchParams(location.search).get('base'));
    const i=cases.findIndex(c=>c.seed===seed);
    index=i<0?1:i;
    show();
  }
  function navigate(i){
    index=(i+cases.length)%cases.length;
    const url=new URL(location.href);
    url.searchParams.set('base',cases[index].seed);
    try{history.replaceState(null,'',url);} catch {}
    show();
    if(matchMedia('(max-width:830px)').matches)$('base').scrollIntoView({block:'start'});
  }
  $('base').onchange=e=>navigate(Number(e.target.value));
  document.querySelector('.base-back').onclick=()=>navigate(index-1);
  document.querySelector('.base-fwd').onclick=()=>navigate(index+1);
  $('attack').onclick=()=>{
    if(!choice||answers[cases[index].id])return;
    answers[cases[index].id]=choice; save();show();
    $('outcome').querySelector('h2').focus({preventScroll:true});
    if(matchMedia('(max-width:830px)').matches)$('outcome').scrollIntoView({block:'nearest'});
  };
  function openScores(){
    const rows=scores();
    let content=rows.length?'<p>Across '+rows.length+' of 12 bases, you averaged <strong>'+decimal(mean(rows,0))+' stars</strong> and <strong>'+pct(mean(rows,1))+' destruction</strong>.</p>':'<p>Choose an entry and run your first raid to see your results here.</p>';
    if(rows.length)content+='<table class="scout-table"><thead><tr><th>Base</th><th>Entry</th><th>Stars</th><th>Destruction</th></tr></thead><tbody>'+cases.flatMap((c,i)=>{
      const k=answers[c.id];
      if(!k)return [];
      const [n,d]=c.results[k];
      return ['<tr><th scope="row"><a href="scout.html?base='+c.seed+'">'+title(i)+'</a></th><td>'+directions[k]+'</td><td>'+n+'/3</td><td>'+pct(d)+'</td></tr>'];
    }).join('')+'</tbody></table>';
    content+='<p class="rules">'+(saved?'Your choices are saved in this browser.':'Browser storage is unavailable. Choices last until you leave this page.')+(rows.length&&rows.length<12?' The downloaded file includes unanswered bases. The model scorer counts those as zero.':'')+'</p>';
    $('scorebody').innerHTML=content;
    $('scorebody').querySelectorAll('a').forEach(link=>link.onclick=e=>{
      if(e.ctrlKey||e.metaKey||e.shiftKey||e.altKey)return;
      e.preventDefault();$('scorebox').close();navigate(Number(new URL(link.href).searchParams.get('base'))-900000);
    });
    $('raid-tools').hidden=!rows.length;
    $('reset-confirm').hidden=true;
    $('scorebox').showModal();
  }
  $('my-raids').onclick=openScores;
  $('reset').onclick=()=>{$('raid-tools').hidden=true;$('reset-confirm').hidden=false;$('keep').focus();};
  $('keep').onclick=()=>{$('raid-tools').hidden=false;$('reset-confirm').hidden=true;$('reset').focus();};
  $('clear').onclick=()=>{
    answers={};save();$('scorebox').close();show();
  };
  $('download-answers').onclick=()=>{
    const data=cases.map(c=>JSON.stringify({case_id:c.id,response:answers[c.id]||null})).join('\n')+'\n';
    const url=URL.createObjectURL(new Blob([data],{type:'application/x-ndjson'}));
    const a=document.createElement('a');a.href=url; a.download='clashbench-entries.jsonl';a.click();
    setTimeout(()=>URL.revokeObjectURL(url),1000);
  };
  window.addEventListener('popstate',fromURL);
  window.addEventListener('pageshow',e=>{if(e.persisted&&saved){answers=memory();fromURL();}});
  window.addEventListener('storage',e=>{if(e.key===storeKey){answers=memory();show();}});
  fromURL();
})();
