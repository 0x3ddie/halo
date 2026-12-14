(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const query = new URLSearchParams(location.search);
  const primary = query.get('side') === 'S' ? 'S' : 'E';
  const names = {E:'East', S:'South'};
  const pretty = kind => kind === 'builder_s_hut' ? 'Builder’s hut' : kind.replaceAll('_',' ').replace(/^./, c => c.toUpperCase());
  const pct = n => Number(n).toFixed(2) + '%';
  const clock = t => Math.floor(t / 60) + ':' + String(t % 60).padStart(2,'0');
  let game, base, tick = 0, timer = null, speed = 2;
  const panels = {};
  const icon = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 1.8 15.1 8.3 22.3 9.2 17 14.2 18.4 21.5 12 18 5.6 21.5 7 14.2 1.7 9.2 8.9 8.3Z"/></svg>';
  const W=460;
  const defense = /tower|tesla|monolith|bow|cannon|mortar|firespitter|guardian/;
  function paint(c, map, raid, state, selected) {
    c.setTransform(c.canvas.width/W,0,0,c.canvas.height/W,0,0);
    function fill(color,x,y,w,h,r=0){
      c.fillStyle=color;
      if(!r){c.fillRect(x,y,w,h);return;}
      c.beginPath();c.roundRect(x,y,w,h,r);c.fill();
    }
    function circle(color,x,y,r){c.beginPath();c.arc(x,y,r,0,2*Math.PI);c.fillStyle=color;c.fill()}
    function line(color,width,x1,y1,x2,y2) {c.beginPath();c.strokeStyle=color;c.lineWidth=width;c.lineCap='round';c.moveTo(x1,y1);c.lineTo(x2,y2);c.stroke()}
    function poly(color,pts){c.fillStyle=color;c.beginPath();pts.forEach(([x,y],i)=>i?c.lineTo(x,y):c.moveTo(x,y));c.closePath();c.fill()}
    function hp(x,y,w,n){fill('#203021',x-w/2-1.5,y-1.5,w+3,5.5,2);fill(n>.5?'#89f34a':n>.2?'#ffd14a':'#fb6644',x-w/2,y,Math.max(.5,w*n),2.5,1)}
    const [, , ,health,units,removed,spells] = state;
    fill('#86ba52',0,0,W,W);
    for(let x=0;x<23;x++) for(let y=0;y<23;y++)if((x+y)%2) fill('#81b54d',x*20,y*20,20,20);
    c.save();c.translate(10,10);
    const walls=map.walls.filter((p,i)=>!removed.includes(i));
    Artwork.paintWalls(c,walls);
    map.buildings.forEach(([kind,left,top,w,h,max],i)=>{
      const x=(left+w/2)*10,y=(top+h/2)*10,r=Math.min(w,h)*4.2,amount=health[i];
      if(!amount){
        fill('#75a449',x-r,y-r,r*2,r*2,4);
        fill('#a1ad79',x-r*.65,y-r*.45,r*.9,r*.7,1);
        fill('#938a63',x+r*.05,y-r*.11,r*.78,r*.6,1);
        fill('#aeac86',x-r*.48,y+r*.39,r*.68,r*.45,1);
        return;
      }
      if(Artwork.paint(c,kind,x,y-1,w*10+2,h*10+2)){/* local illustration */}else if(kind==='town_hall'){
        fill('#683615',x-r,y-r+3,r*2,r*2,4);
        fill('#ffae46',x-r+1,y-r+1,r*2-2,r*2,3);
        fill('#ba6128',x-r*.88,y-r*.85,r*1.76,r*1.45,2);
        poly('#ffe17a',[[x-r*.96,y],[x,y-r],[x+r*.96,y],[x,y+r*.56]]);
        poly('#e67829',[[x,y-r],[x+r*.96,y],[x,y+r*.56]]);
        fill('#61371a',x-4,y+r*.43,8,r*.64,2);
        fill('#fff2a8',x-3,y-4,6,6,1);
      }else if(/air_defense|sweeper/.test(kind)){
        fill('#4f315d',x-r,y-r+2,2*r,2*r,4);
        fill('#9565b2',x-r+1,y-r,2*r-2,2*r-1,4);
        for(const dx of [-.46,0,.46]){
          const yy=y-(dx===0?.25:0)*r;
          line('#4b2859',r*.38,x+dx*r,yy+r*.45,x+dx*r,yy-r*.29);
          poly('#f8d5fb',[[x+dx*r-r*.22,yy-r*.28],[x+dx*r,yy-r*.7],[x+dx*r+r*.22,yy-r*.28]]);
        }
      }else if(/elixir|gold/.test(kind)){
        const gold=kind.includes('gold'),isDark=kind.includes('dark');
        circle(gold?'#88642b':'#673451',x,y+1,r);
        circle(gold?'#ffcd44':isDark?'#5a4484':'#d75ba5',x,y-1,r*.84);
        if(/storage/.test(kind))circle(gold?'#ffe89f':isDark?'#967eb0':'#fd9cd6',x-r*.22,y-r*.28,r*.36);
        else line(gold?'#ffeda2':'#ffc9e5',r*.28,x-r*.42,y-r*.25,x+r*.37,y-r*.25);
      }else if(defense.test(kind)){
        fill('#344054',x-r,y-r+1.8,r*2,r*2,4);
        fill('#667186',x-r+1,y-r,r*2-2,r*2-2,4);
        circle('#353d50',x,y-1,r*.72);
        if(/inferno|fire|wizard|spiky/.test(kind)){
          poly('#f5a94d',[[x,y-r*.83],[x+r*.58,y+r*.36],[x,y+r*.62],[x-r*.58,y+r*.36]]);
          circle('#fff0ae',x,y,.23*r);
        }else{
          line('#b4c2d4',r*.39,x,y-1,x+r*.6,y-r*.62);
          circle('#8998b1',x,y-1,r*.4);
        }
      }else{
        fill('#634634',x-r,y-r+3,r*2,r*2-1,3);
        fill('#f6e6bc',x-r+1,y-r+2,r*2-2,r*2-2,3);
        poly('#396481',[[x-r,y+r*.12],[x-r*.78,y-r*.8],[x+r*.78,y-r*.8],[x+r,y+r*.12]]);
        fill('#709bc1',x-r*.79,y-r*.73,r*1.58,r*.34,1);
        fill('#715132',x-r*.22,y+r*.4,r*.44,r*.66,1);
      }
      if(amount<max)hp(x,y-r-4,r*1.8,amount/max);
    });
    for(const [s,tx,ty] of spells){
      const x=10*tx+5,y=10*ty+5;
      circle(s==='freeze'?'#91efff66':'#ef9aff44',x,y,27);
      c.strokeStyle=s==='freeze'?'#bff7ff':'#eaa1f9';c.lineWidth=2;c.stroke();
    }
    const groups = new Map();
    for(const [key,tx,ty,life] of units){
      const [kind,foe]=raid.units[key],m=tx+':'+ty+':'+foe;
      if(!groups.has(m))groups.set(m,{x:tx*10+5,y:ty*10+5,life:0,n:0,foe,kind});
      let g=groups.get(m);g.n++;g.life+=life;
    }
    for(const {x,y,foe,kind,n,life} of groups.values()){
      const color=foe?'#b13535':'#3365da';
      if(Artwork.paint(c,kind,x,y-1,23,23)){
        circle('#fff',x+7,y+7,6.1);circle(color,x+7,y+7,5.3);
        c.textAlign='center';c.textBaseline='middle';c.font='700 8px system-ui';c.fillStyle='#fff';c.fillText(n,x+7,y+7);
        if(life/n<100)hp(x,y-14,17,life/n/100);
        continue;
      }
      circle('#fff',x,y,8);circle(color,x,y,6.8);
      if(n>1){
        c.textAlign='center';c.textBaseline='middle';c.font='700 10px system-ui';c.fillStyle='#fff';c.fillText(n,x,y+.3);
      } else if(kind.includes('dragon')){
        poly('#fff',[[x-5,y-3],[x,y-1],[x+5,y-3],[x+2,y+2],[x,y+4],[x-2,y+2]]);
      } else if(/king|queen|duke|champion/.test(kind)){
        poly('#ffe38c',[[x-5,y-2],[x-2,y],[x,y-4],[x+2,y],[x+5,y-2],[x+3,y+3],[x-3,y+3]]);
      } else {circle('#fff',x,y,2.4)}
      if(life/n<100)hp(x,y-11,15,life/n/100);
    }
    c.restore();
    if(raid.entry[0]===43){poly('#111',[[459,223],[459,247],[443,235]]);poly('#ffc83d',[[459,226],[459,244],[447,235]])}
    else {poly('#111',[[223,459],[247,459],[235,443]]);poly('#ffc83d',[[226,459],[244,459],[235,447]])}
    if(selected!==null){
      const [,l,t,w,h]=map.buildings[selected];
      c.strokeStyle='#111';c.lineWidth=3;c.strokeRect(l*10+9,t*10+9,w*10+2,h*10+2);
      c.strokeStyle='#fff';c.lineWidth=1.5;c.strokeRect(l*10+7,t*10+7,w*10+6,h*10+6);
    }
  }
  function eventText(raid,t){
    const frame=raid.frames[t],before=raid.frames[t-1];
    if(frame[7])return frame[7];
    const lost=frame[2]-before[2];
    if(frame[3][0]===0&&before[3][0]>0)return 'Town Hall destroyed';
    if(frame[1]>=50&&before[1]<50)return 'Half the base destroyed';
    if(!frame[4].some(p=>!raid.units[p[0]][1]))return 'No attackers remaining';
    if(lost)return lost===1?'One building destroyed':lost+' buildings destroyed';
    return frame[4].filter(p=>!raid.units[p[0]][1]).length+' attackers on the field';
  }
  let repaint=0;
  window.addEventListener('artready',()=>{if(!repaint)repaint=requestAnimationFrame(()=>{repaint=0;if(game)draw(tick)})});
  function draw(t){
    tick=Math.min(180,Math.max(0,t));
    $('rp-clock').textContent=clock(tick);
    $('rp-seek').value=tick;
    $('rp-seek').setAttribute('aria-valuetext',clock(tick)+' elapsed');
    $('rp-seek').style.setProperty('--rp-speed',tick/180*100+'%');
    for(const [side,p] of Object.entries(panels)){
      const raid=game[side],frame=raid.frames[tick];
      paint(p.context,game.layout,raid,frame,p.selected);
      p.score.textContent=pct(frame[1]);
      p.stars.setAttribute('aria-label',frame[0]+' of 3 stars');
      [...p.stars.children].forEach((s,i)=>s.classList.toggle('won',i<frame[0]));
      p.action.textContent=eventText(raid,tick);
      if(p.selected===null){p.detail.textContent=frame[2]+' of 91 buildings destroyed';}
      else{
        const [kind,,,,,max]=game.layout.buildings[p.selected];
        p.detail.textContent=pretty(kind)+'  '+frame[3][p.selected].toLocaleString('en-US')+' / '+max.toLocaleString('en-US')+' HP';
      }
      p.canvas.setAttribute('aria-label',names[side]+' entry at '+clock(tick)+', '+frame[0]+' stars, '+pct(frame[1])+' destruction');
    }
    if(tick===180)pause();
  }
  function pause(){
    clearInterval(timer);timer=null;
    $('rp-play').classList.remove('is-playing');
    $('rp-play').querySelector('b').textContent=tick===180?'Replay':'Play';
    $('rp-play').setAttribute('aria-label',tick===180?'Replay both raids':'Play both replays');
  }
  function play(){
    if(tick>=180)draw(0);
    $('rp-play').querySelector('b').textContent='Pause';
    $('rp-play').setAttribute('aria-label','Pause both replays');
    $('rp-play').classList.add('is-playing');
    clearInterval(timer);timer=setInterval(()=>draw(tick+1),1000/speed);
  }
  function seek(t){pause();draw(t);pause()}
  function load(num,start){
    pause();base=num;game=window.raidData[base];
    document.querySelectorAll('[data-base]').forEach(b=>b.setAttribute('aria-pressed',Number(b.dataset.base)===base));
    $('rp-compare').replaceChildren();
    for(const side of [primary,primary==='E'?'S':'E']){
      const raid=game[side],article=document.createElement('article');
      const hall=raid.frames.findIndex(f=>f[3][0]===0),half=raid.frames.findIndex(f=>f[1]>=50);
      article.className='rp-panel';article.dataset.side=side;
      article.innerHTML='<div class="rp-top"><h2>'+names[side]+' entry</h2><div class="rp-stats"><span class="rp-stars" role="img">'+icon.repeat(3)+'</span><span class="rp-percent"></span></div></div><canvas width="1080" height="1080" class="rp-board" role="img"></canvas><p class="rp-action"></p><p class="rp-detail"></p><div class="rp-jump"></div>';
      $('rp-compare').append(article);
      const find=s=>article.querySelector('.rp-'+s);
      const panel=panels[side]={canvas:find('board'),context:find('board').getContext('2d'),action:find('action'),detail:find('detail'),stars:find('stars'),score:find('percent'),selected:null};
      for(const [label,t] of [['Town Hall',hall],['50% clear',half]].sort((a,b)=>a[1]-b[1])){
        if(t<0)continue;
        const jump=document.createElement('button');
        jump.className='rp-minor';jump.type='button';
        jump.textContent=label+' '+clock(t);
        jump.setAttribute('aria-label','Jump to '+names[side].toLowerCase()+' entry, '+label+' at '+clock(t));
        jump.addEventListener('click',()=>seek(t));find('jump').append(jump);
      }
      panel.canvas.addEventListener('click',e=>{
        const rect=panel.canvas.getBoundingClientRect(),x=((e.clientX-rect.left)/rect.width*W-10)/10,y=((e.clientY-rect.top)/rect.height*W-10)/10;
        const hit=game.layout.buildings.findIndex(([,a,b,w,h])=>x>=a&&x<a+w&&y>=b&&y<b+h);
        panel.selected=hit===-1||panel.selected===hit?null:hit;draw(tick);
      });
    }
    const east=game.E.frames.at(-1),south=game.S.frames.at(-1);
    const result=east[1]>south[1]?'East':'South';
    $('rp-summary').textContent='Both entries earned two stars. '+result+' cleared '+Math.abs(east[2]-south[2])+' more buildings. East finished at '+pct(east[1])+' and south at '+pct(south[1])+'.';
    $('rp-scout').href='scout.html?base='+base;
    seek(start);
  }
  document.querySelectorAll('[data-base]').forEach(b=>b.addEventListener('click',()=>{
    if(base===+b.dataset.base)return;
    load(+b.dataset.base,0);
    const url=new URL(location.href);
    url.searchParams.set('base',base);url.searchParams.delete('t');history.replaceState(null,'',url);
  }));
  $('rp-play').addEventListener('click',()=>timer?pause():play());
  $('rp-end').addEventListener('click',()=>seek(180));
  $('rp-speed').addEventListener('click',()=>{
    speed=speed===8?1:speed*2;
    $('rp-speed').textContent=speed+'×';$('rp-speed').setAttribute('aria-label','Playback speed, '+speed+' times');
    if(timer)play();
  });
  $('rp-seek').addEventListener('input',e=>seek(+e.target.value));
  document.addEventListener('visibilitychange',()=>{if(document.hidden)pause()});
  load(query.get('base')==='900002'?900002:900001,/^\d{1,3}$/.test(query.get('t'))?+query.get('t'):0);
})();
