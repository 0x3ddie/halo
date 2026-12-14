function drawVillage(panel,scout,label,marks=[]){
 const project=(x,y)=>[260+(x-y)*5.55,22+(x+y)*3.28];
 const items=[];
 const {links,posts}=Artwork.walls(scout.walls);
 const polygon=(points,color)=>`<polygon points="${points.map(p=>p.join(',')).join(' ')}" fill="${color}"/>`;
 // Each segment overlaps its neighbors by half a cap. The two vertical faces
 // have different shading so their direction stays visible on small screens.
 for(const [x,y,u,v] of links){
   const east=u>x, lo=x+.19, top=y+.19, hi=u+.81, bottom=v+.81;
   const [a,b,c,d]=[[lo,top],[hi,top],[hi,bottom],[lo,bottom]].map(([i,j])=>project(i,j));
   const roof=([i,j])=>[i,j-5.4];
   const face=(a,b,color)=>polygon([a,b,roof(b),roof(a)],color);
   const start=project(x+.5,y+.5),end=project(u+.5,v+.5);
   const ridge=(dy,color,width)=>`<path d="M${start[0]} ${start[1]-dy}L${end[0]} ${end[1]-dy}" stroke="${color}" stroke-width="${width}" stroke-linecap="round"/>`;
   const block=face(d,c,'#554135')+face(b,c,'#322d35')+polygon([a,b,c,d].map(roof),'#ac9058')+ridge(5.4,'#403340',1.9)+ridge(4.1,'#f1bb51',.65);
   items.push([x+y+1.5,`<g data-wall="${x},${y},${east?'e':'s'}">${block}</g>`]);
 }
 for(const {x,y} of posts){
   const [a,b]=project(x+.5,y+.5);
   items.push([x+y+1.65,Artwork.svg('wall',a-5,b-9,10,12)||`<rect x="${a-3}" y="${b-7}" width="6" height="8" fill="#54484a" stroke="#cfaa56"/>`]);
 }
 for(const b of scout.buildings){
   const [x,y,w,h]=b.footprint;
   const [a,c]=project(x+w/2,y+h/2);
   const size=(w+h)*4.9;
   const pic=Artwork.svg(b.kind,a-size/2,c+size*.27-size,size,size);
   const fallback=`<rect x="${a-size*.32}" y="${c-size*.5}" width="${size*.64}" height="${size*.61}" rx="3" fill="${b.kind==='town_hall'?'#df7b29':'#486278'}"/>`;
   items.push([x+y+(w+h)/2,`<ellipse cx="${a}" cy="${c+3}" rx="${size*.41}" ry="${size*.19}" fill="#375321" opacity=".23"/>`+(pic||fallback)]);
 }
 const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
 svg.classList.add('village-art');svg.setAttribute('viewBox','0 0 520 337');
 svg.setAttribute('role','img');svg.setAttribute('aria-label',label);
 svg.innerHTML='<path fill="#709745" d="M10 168 260 20 510 168V175L260 323 10 175Z"/><path fill="#96c854" d="M10 168 260 20 510 168 260 316Z"/>'+items.sort((a,b)=>a[0]-b[0]).map(i=>i[1]).join('');
 for(const [x,y] of marks){
   const [cx,cy]=project(x,y);
   svg.innerHTML+=`<circle cx="${cx}" cy="${cy-5}" r="21" fill="none" stroke="#111" stroke-width="5"/><circle cx="${cx}" cy="${cy-5}" r="21" fill="none" stroke="#ffdf42" stroke-width="3"/>`;
 }
 panel.querySelector('.village-art').replaceWith(svg);
}
// Replay the observations of a matched pair from the public dev results. The walls use the same neighbor graph as replay.
(()=>{
 if(!window.shuffleTrials)return;
 const panel=document.querySelector('.village-panel');
 const trial=window.shuffleTrials.find(r=>r.task==='full'&&r.b===11&&r.seed===97);
 const controls=document.querySelectorAll('.map-switch button');
 function show(view){
 const decision=trial[view];
 const board=view==='correct'?trial.b:trial.shown;
 const scout=ClashBenchScouts.cases[board-1].scout;
 drawVillage(panel,scout,'Base '+board+' shown to Inkling for its attack on Base '+trial.b);
 panel.querySelector('figcaption').textContent='Map shown: Base '+String(board).padStart(2,'0');
 for(const button of controls)button.setAttribute('aria-pressed',String(button.dataset.view===view));
 const [main,,flank,,n]=decision.plan;
 const sides=['north','east','south','west'];
 document.getElementById('raid-score').textContent=decision.stars+(decision.stars===1?' star':' stars')+' on Base '+trial.b;
 document.getElementById('raid-order').textContent=(n===7||main===flank?'All groups from the '+sides[main]:'Split entry from the '+sides[main]+' and '+sides[flank]);
 }
 for(const button of controls)button.addEventListener('click',()=>show(button.dataset.view));
 show('correct');
})();
