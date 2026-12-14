// Private local guide art. Offline exports retain the original vector symbols.
window.Artwork=(()=>{
  const catalog=window.localCatalog||{}, cache=new Map();
  const has=k=>Object.hasOwn(catalog,k);
  const path=k=>'art/game/'+k+'.webp';
  const svg=(k,x,y,w,h)=>has(k)?`<image href="${path(k)}" x="${x}" y="${y}" width="${w}" height="${h}" preserveAspectRatio="xMidYMax meet" pointer-events="none"/>`:'';
  function unit(k,x,y,count,enemy,life){
    const color=enemy?'#b13535':'#2353ae';
    const picture=svg(k,x-11,y-12,22,22);
    const offset=picture?7:0, r=picture?5.7:7;
    return `<g pointer-events="none">${picture}<circle cx="${x+offset}" cy="${y+offset}" r="${r}" stroke="white" fill="${color}"/><text x="${x+offset}" y="${y+offset+3}" fill="white" font-size="8.7" text-anchor="middle" font-weight="700">${count}</text>${Number.isFinite(life)&&life<1?`<rect x="${x-9}" y="${y-15}" width="18" height="3.5" fill="#29212d"/><rect x="${x-8}" y="${y-14.4}" width="${16*Math.max(0,life)}" height="2.2" fill="#9bff59"/>`:''}</g>`;
  }
  function roster(host,army){
    host.replaceChildren();
    for(const [k,n] of Object.entries(army||{})){
      if(!has(k)||!Number.isInteger(n)||n<=0)continue;
      const item=document.createElement('span'), img=new Image();
      img.src=path(k);img.alt='';item.append(img,document.createTextNode(n+' × '+k.replaceAll('_',' ')));
      host.append(item);
    }
  }
  function paint(ctx,k,x,y,w,h){
    if(!has(k))return false;
    if(!cache.has(k)){
      const im=new Image();cache.set(k,im);
      im.onload=()=>window.dispatchEvent(new Event('artready'));im.src=path(k);
    }
    const im=cache.get(k);
    if(!im.naturalWidth)return false;
    const size=Math.min(w/im.naturalWidth,h/im.naturalHeight);
    ctx.drawImage(im,x-im.naturalWidth*size/2,y+h/2-im.naturalHeight*size,im.naturalWidth*size,im.naturalHeight*size);return true;
  }
  // Join orthogonal neighbors exactly once. Missing tiles stay open after a breach.
  function walls(tiles){
    const cells=new Map(tiles.filter(([, ,hp])=>hp===undefined||hp>0).map(([x,y])=>[[x,y].join(','),{x,y,mask:0}]));
    const links=[];
    for(const cell of cells.values()){
      const {x,y}=cell;
      for(const [dx,dy,from,to] of [[1,0,2,8],[0,1,4,1]]){
        const next=cells.get([x+dx,y+dy].join(','));
        if(!next)continue;
        cell.mask|=from;
        next.mask|=to;
        links.push([x,y,next.x,next.y]);
      }
    }
    return {links,posts:[...cells.values()].filter(c=>c.mask!==5&&c.mask!==10)};
  }
  const bands=[['#3b3028',8,1],['#65524a',7,0],['#b59862',5,-1],['#443a44',3,-1]];
  function wallLayer(tiles){
    const {links,posts}=walls(tiles);
    const d=links.map(([x,y,u,v])=>'M'+(10*x+5)+' '+(10*y+5)+'L'+(10*u+5)+' '+(10*v+5)).join('');
    const runs=bands.map(([color,size,dy])=>`<path d="${d}" transform="translate(0 ${dy})" stroke="${color}" stroke-width="${size}" stroke-linecap="round"/>`).join('');
    const caps=posts.map(({x,y})=>svg('wall',10*x-1,10*y-2,12,13)||`<rect x="${x*10+1}" y="${y*10}" width="8" height="9" rx="1" fill="#54484a" stroke="#cfaa56"/>`).join('');
    return `<g class="walls" fill="none" pointer-events="none">${runs}${caps}</g>`;
  }
  function paintWalls(ctx,tiles){
    const {links,posts}=walls(tiles);
    ctx.save();
    ctx.lineCap='round';
    for(const [color,size,dy] of bands){
      ctx.beginPath();
      for(const [x,y,u,v] of links){
        ctx.moveTo(10*x+5,10*y+5+dy);
        ctx.lineTo(10*u+5,10*v+5+dy);
      }
      ctx.strokeStyle=color;ctx.lineWidth=size;ctx.stroke();
    }
    for(const {x,y} of posts){
      if(!paint(ctx,'wall',10*x+5,10*y+4.5,12,13)){
        ctx.fillStyle='#54484a';ctx.fillRect(10*x+1,10*y,8,9);
      }
    }
    ctx.restore();
  }
  return {svg,unit,paint,roster,walls,wallLayer,paintWalls};
})();
