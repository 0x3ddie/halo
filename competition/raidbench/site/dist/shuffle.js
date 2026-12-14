(()=>{
 const $=id=>document.getElementById(id);
 const sides=['North','East','South','West'];
 const base=b=>'Base '+String(b).padStart(2,'0');
 const rows=window.shuffleTrials;
 if(window.localCatalog)Artwork.roster($('default-army'),{electro_dragon:11,minion:11});
 const params=new URLSearchParams(location.search);
 const controls=['task','board','seed'];
 for(let i=1;i<=12;i++)$('board').add(new Option(base(i),i));
 for(const s of [17,29,53,71,97])$('seed').add(new Option(s,s));
 for(const k of controls){
   if([...$(k).options].some(o=>o.value===params.get(k)))$(k).value=params.get(k);
   $(k).onchange=()=>{const url=new URL(location.href);for(const id of controls)url.searchParams.set(id,$(id).value);history.replaceState(null,'',url);draw()};
 }
 function map(b){
   const s=ClashBenchScouts.cases[b-1].scout;
   let m=Artwork.wallLayer(s.walls);
   for(const {kind,footprint:[l,t,w,h]} of s.buildings){
     m+=Artwork.svg(kind,l*10-1,t*10-2,w*10+2,h*10+2)||`<rect x="${l*10}" y="${t*10}" width="${w*10-2}" height="${h*10-2}" rx="5" fill="${kind==='town_hall'?'#ffb733':'#3e5162'}"/>`;
   }
   return m;
 }
 function describe(x){
   if(x.side)return 'Entry from '+sides['NESW'.indexOf(x.side)]+' with Town Hall at ('+x.hall.join(', ')+'). Defense counts in N, E, S, W order were '+Object.values(x.coverage).join(', ')+'.';
   if(x.freeze)return 'Freeze at ('+x.freeze.join(', ')+')';
   if(x.plan){
     const p=x.plan;
     return sides[p[0]]+' entry, slot '+(p[1]+1)+'. First spell at ('+p.slice(13,15).join(', ')+'), then every '+p[12]+' seconds.';
   }
   return '';
 }
 function draw(){
   const r=rows.find(x=>x.b===+$('board').value&&x.seed===+$('seed').value&&x.task===$('task').value);
   $('target').textContent='Both raids are scored on '+base(r.b)+'.';
   for(const k of ['correct','shuffled']){
     const x=r[k],b=k==='correct'?r.b:r.shown;
     $(k+'-label').textContent=(k==='correct'?'Correct map, ':'Shuffled map, ')+base(b);
     $(k+'-map').innerHTML=map(b);
     $(k+'-map').setAttribute('aria-label',base(b)+' shown to Inkling');
     $(k+'-score').textContent=x.stars+' / 3 stars, '+x.damage.toFixed(2)+'% destruction';
     $(k+'-choice').textContent=describe(x);
     const lines=[];
     if(x.draft)lines.push(JSON.stringify(x.draft,null,2));
     if(x.plan){
       const a=x.plan;
       lines.push('Main entry: '+sides[a[0]]+', slot '+(1+a[1]),'Flank: '+sides[a[2]]+', slot '+(1+a[3]),'Groups on main entry: '+a[4], 'Group IDs in order: '+a.slice(5,12).join(', '));
       for(let i=0;i<9;i++)lines.push('Cast at '+(7+i*a[12])+'s: ('+a.slice(13+i*2,15+i*2).join(', ')+')');
     }
     $(k+'-more').hidden=!lines.length;
     $(k+'-raw').textContent=lines.join('\n');
     Artwork.roster($(k+'-army'),x.army);
     $(k+'-army').hidden=!x.army;
   }
 }
 draw();
})();
