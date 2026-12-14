(()=>{
 const {maps,means,fixed}=window.metaBases;
 const $=s=>document.querySelector(s);
 const names={base:'Base',sft:'SFT 142',grpo:'GRPO','sft-grpo':'SFT + GRPO'};
 const fmt=([s,p])=>`<td>${s.toFixed(2)}</td><td>${p.toFixed(1)}%</td>`;
 const select=$('#village');
 maps.forEach((m,i)=>select.add(new Option(m.name,i)));
 const dirs={N:'north',E:'east',S:'south',W:'west'};
 const best=Object.keys(fixed).sort((a,b)=>fixed[b][0]-fixed[a][0])[0];
 $('#means').innerHTML=Object.keys(names).map(k=>`<tr><th>${names[k]}</th>${fmt(means[k])}</tr>`).join('')+`<tr><th>Always ${dirs[best]}</th>${fmt(fixed[best])}</tr>`;
 function render(){
   const m=maps[select.value];
   drawVillage($('figure'),m,m.name+' on a 44 by 44 grid');
   $('#name').textContent=m.name;
   $('#source').href=m.url;
   $('#source').textContent='Goofy Goblins';
   $('#credit').textContent=(m.author?' by @'+m.author:'')+' ('+m.date+')';
   $('#modes').textContent='On this layout, we standardized '+m.modes.length+' mode settings. The download lists each change.';
   $('#local').innerHTML=Object.entries(m.models).map(([k,r])=>`<tr><th>${names[k]}</th><td>${r.sides.join(' ')}</td>${fmt(r.mean)}</tr>`).join('');
   const avg=d=>m.runs.reduce((s,r)=>s+r[d][0],0)/m.runs.length;
   const top=Math.max(...Object.keys(dirs).map(avg));
   const sides=Object.keys(dirs).filter(d=>avg(d)===top).map(d=>dirs[d]);
   $('#best').textContent='Highest average from the '+sides.join(' or ')+', with '+top.toFixed(1)+' stars.';
 }
 select.value=maps.findIndex(m=>m.slug==='iJbft6Lc6H');
 select.onchange=render;
 render();
})();
