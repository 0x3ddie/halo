(()=>{
 const {boards,seeds,confirmation}=window.pairedBases;
 const names={town_hall:'Town Hall',air_defense:'Air Defense',monolith:'Monolith',wall:'Wall opening'};
 const directions={N:'North',E:'East',S:'South',W:'West'};
 const $=s=>document.querySelector(s);
 const models=window.pairedModels;
 const signed=(n,digits)=> (n>0?'+':'')+n.toFixed(digits);
 const avgGain=(r,key='gain')=>r.reduce((sum,t)=>sum+t[key],0)/r.length;
 for(const [key,label] of [['base','Base Inkling'],['sft','SFT 142'],['grpo','GRPO'],['sft-grpo','SFT + GRPO']]){
   const rows=models[key], moves=rows.filter(t=>t.old!==t.new);
   $('#overall').insertAdjacentHTML('beforeend',`<tr><th scope="row">${label}</th><td>${moves.length}</td><td>${moves.filter(t=>t.gain>0).length}</td><td>${moves.filter(t=>t.gain<0).length}</td><td>${signed(avgGain(rows),3)}</td></tr>`);
 }
 const board=$('#board'),edit=$('#edit'),seed=$('#seed');
 const options=(el,items)=>items.forEach(([k,v])=>el.add(new Option(v,k)));
 options(board,boards.map((_,i)=>[i,'Base '+(i+1)]));
 options(edit,Object.entries(names));
 const follow=confirmation.cases.filter(c=>c.repeated);
 const firstCase=follow[0]||confirmation.cases[0];
 if(firstCase){board.value=firstCase.board-1;edit.value=firstCase.kind}
 let first, switches=0, stays=0, after=false;
 for(const [key,name] of Object.entries(names)){
   const totals={switch:0,stay:0,mixed:0};
   boards.forEach((b,i)=>{
     totals[b[key].label]++;
     if(b[key].label==='switch'&&!first)first=[i,key];
   });
   switches+=totals.switch;
   stays+=totals.stay;
   $('#counts').insertAdjacentHTML('beforeend',`<tr><th scope="row">${name}</th><td>${totals.switch}</td><td>${totals.stay}</td><td>${totals.mixed}</td></tr>`);
 }
 if(first){board.value=first[0];edit.value=first[1]}
 $('#finding').textContent=`Across all five seeds, ${switches} of 48 edits consistently required a switch. For ${stays} edits, one entry stayed competitive throughout. The other ${48-switches-stays} were inconclusive.`;
 $('#replication').textContent=`On six bases, swapping the Town Hall changed which side earned the most stars on average. On ten fresh seeds, ${follow.length} of those six changes repeated.`;
 function average(runs){
   return Object.fromEntries(Object.keys(directions).map(d=>[d,[0,1].map(j=>runs.reduce((sum,r)=>sum+r[d][j],0)/runs.length)]));
 }
 function render(){
   const i=Number(board.value), k=edit.value, b=boards[i], test=b[k];
   const post=$('#stage').value==='post';
   $('#cold').textContent=post?'GRPO':'Base Inkling';
   $('#warm').textContent=post?'SFT + GRPO':'SFT 142';
   const pick=(m,s)=>models[m].find(t=>t.board===i+1&&t.edit===k&&t.seed===s);
   $('#picks').innerHTML=seeds.map(s=>{
     const cells=(post?['grpo','sft-grpo']:['base','sft']).map(m=>{
       const r=pick(m,s);
       const choice=r.old===r.new?'Kept '+r.old:r.old+' to '+r.new;
       return '<td>'+choice+' &nbsp; '+signed(r.gain,1)+' ★</td>';
     });
     return '<tr><th scope="row">'+s+'</th>'+cells.join('')+'</tr>';
   }).join('');
   const scout=structuredClone(ClashBenchScouts.cases[i].scout);
   const marks=[];
   let description;
   if(k==='wall'){
     const [x,y]=test.edit;
     if(after)scout.walls=scout.walls.filter(([a,b])=>a!==x||b!==y);
     marks.push([x+.5,y+.5]);
     description='One wall tile near the center was removed.';
   }else{
     const [a,c]=test.edit.map(id=>{
       const pos=id.lastIndexOf('_');
       return scout.buildings.filter(item=>item.kind===id.slice(0,pos))[Number(id.slice(pos+1))];
     });
     if(after)[a.footprint,c.footprint]=[c.footprint,a.footprint];
     const [x,y,w,h]=a.footprint;
     marks.push([x+w/2,y+h/2]);
     description=`The circled ${names[k]} traded places with ${k==='town_hall'?'an Army Camp':'a Gold Storage'}.`;
   }
   const caption='Base '+(i+1)+(after?' after':' before');
   drawVillage($('.experiment figure'),scout,caption+' the edit. '+description,marks);
   $('figcaption').textContent=caption;
   document.querySelectorAll('[data-version]').forEach(el=>el.setAttribute('aria-pressed',String((el.dataset.version==='after')===after)));
   const extra=confirmation.cases.find(c=>c.board===i+1&&c.kind===k);
   const prev=seed.value;
   seed.replaceChildren();
   options(seed,[['avg','5-seed mean'],...(extra?[['fresh','10 new seeds']]:[]),...seeds.map((s,j)=>[j,'Seed '+s])]);
   seed.value=prev&&(prev!=='fresh'||extra)?prev:'avg';
   const rows=['original',k].map(key=>seed.value==='fresh'?average(extra.runs[key]):
     seed.value==='avg'?average(b[key].runs):b[key].runs[seed.value]);
   const best=rows.map(row=>Object.values(row).sort(([s,p],[t,q])=>t-s||q-p)[0]);
   const sides=runs=>Object.keys(directions).filter(d=>runs.every(row=>{
     const [stars,pct]=row[d];
     return Object.values(row).every(([s,p])=>stars>s||stars===s&&p-pct<5);
   }));
   const left=sides(b.original.runs), right=sides(test.runs);
   const title={switch:'Switch sides',stay:'Keep the same side',mixed:'No consistent answer'};
   $('#verdict').textContent=title[test.label];
   const list=arr=>arr.map(d=>directions[d].toLowerCase()).join(' or ');
   $('#detail').textContent=description+' '+(test.label==='switch'?
     `Across all five seeds, enter from the ${list(left)} before the edit and the ${list(right)} afterward.`:
     test.label==='stay'?`Entering from the ${list(left.filter(d=>right.includes(d)))} stayed competitive on both layouts across all five seeds.`:
     'The five seeds do not give a clear rule for this edit.');
   if(extra&&['avg','fresh'].includes(seed.value)){
     const winners=rows.map(row=>list(Object.keys(row).filter(d=>row[d][0]===Math.max(...Object.values(row).map(v=>v[0])))));
     $('#verdict').textContent=seed.value==='avg'?'Average stars':'Fresh seed check';
     $('#detail').textContent=description+' The highest average came from the '+winners[0]+' before and the '+winners[1]+' after. '+(extra.repeated?'The shift repeated on new seeds.':'The shift did not repeat on new seeds.');
   }
   $('.experiment tbody').innerHTML=Object.entries(directions).map(([d,name])=>{
     const cols=rows.map((row,j)=>{
       const [s,p]=row[d], label=`${s} ★ &nbsp; ${p.toFixed(1)}%`;
       return '<td>'+(s===best[j][0]&&p===best[j][1]?'<strong>'+label+'</strong>':label)+'</td>';
     });
     return '<tr><th scope="row">'+name+'</th>'+cols.join('')+'</tr>';
   }).join('');
 }
 for(const el of [board,edit,seed,$('#stage')])el.onchange=render;
 for(const el of document.querySelectorAll('[data-version]'))el.onclick=()=>{after=el.dataset.version==='after';render()};
 render();
})();
