(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const picks={fixed_air:'Dragons',electro_air:'Electro Air',riders:'Riders',witch_titan:'Witches and Titans',N:'North',E:'East',S:'South',W:'West'};
  const models={base:['Base Inkling','Inkling-2-Mini'],tuned:['Tuned Inkling','Checkpoint 229']};
  const views = {
    menu: {
      title:'Army picks',
      finding:'Base Inkling earned nine triples. Tuned Inkling earned seven.',
      detail:'Base Inkling picked Electro Air 10 times and tuned Inkling picked it eight times. Both completed all 12 choices from the same rotating menu.',
      subtitle:'Each cell shows the army selected and its measured outcome.',
      note:'Electro Air led or tied on every development base. A fixed choice can reach the highest possible score here.',
      link:['How picks work','method.html#choices'],
      teams:{...models,fixed_air:['Scripted air','Always dragons'],electro_air:['Electro Air','Best fixed army on this set']}
    },
    direction: {
      title:'Entry picks',
      finding:'Base Inkling earned two stars on all 12 bases.',
      detail:'Both models chose one edge per map. Always entering from the south earned the most stars among fixed directions. East earned the most destruction.',
      subtitle:'Each cell shows the chosen side and its measured outcome.',
      note:'The army and deployment rules stayed fixed across all four entries. The army picks experiment is scored separately.',
      link:['How picks work','method.html#choices'],
      teams:{...models,S:['Always south','Fixed entry'],E:['Always east','Fixed entry']}
    },
    draft: {
      title: 'Model drafts',
      finding: 'Tuned Inkling matched the scripted army on every base.',
      detail: 'All 36 tuned drafts chose the same army. Base Inkling made 18 stat lookups and returned 108 empty replies across 36 attempts. Its zeroes represent failed submissions. No troops deployed.',
      subtitle: 'Each model score averages three drafts per base. The scripted army ran once per base.',
      note: 'Legal drafts count accepted submissions. The two first-place rows earned identical scores. The same controller deployed every legal army.',
      link: ['How drafting works', 'method.html#drafting'],
      teams: {
        tuned: ['Tuned Inkling', 'Inkling-2-Mini, checkpoint 229'],
        fixed_air: ['Scripted air', 'Fixed dragon army'],
        base: ['Base Inkling', 'Inkling-2-Mini']
      }
    },
    entry: {
      title: 'Entry sides',
      finding: 'South earned two stars on all 12 bases.',
      detail: 'East had the highest average destruction, but earned one star on Base 04. These are fixed-side simulations using the same dragon army. See Entry picks for the model decisions.',
      subtitle: 'All four choices use the center tile of the selected edge. Each cell shows stars and destruction.',
      note: 'Highlighted scores lead on that base. Watch the east and south replays for Bases 02 and 03 to see the advantage switch.',
      link: ['Compare the replays', 'replay.html?base=900001&side=E'],
      teams: {N:['North','Top edge'], E:['East','Right edge'], S:['South','Bottom edge'], W:['West','Left edge']}
    },
    army: {
      title: 'Fixed armies',
      finding: 'Electro Air led or tied on every base.',
      detail: 'It earned three stars on ten bases and two on the other two. Choosing this army every time matched the best result available from the four choices on each map.',
      subtitle: 'Each scripted army ran once on each base. All four used the same deployment rules.',
      note: 'Highlighted scores lead on that base, including ties. These results cover four fixed armies in this simulator. Other army combinations may perform differently.',
      link: ['See the rules', 'method.html#armies'],
      teams: {fixed_air:['Scripted air','Dragons and minions'], electro_air:['Electro Air','Electro Dragons and balloons'], riders:['Dragon Riders','Riders, dragons and balloons'], witch_titan:['Witches and Titans','Ground army']}
    }
  };
  const fmt = n => n.toFixed(2);
  const pct = n => fmt(n)+'%';
  const buttons = [...document.querySelectorAll('.results-tabs button')];
  const better = (a,b) => a[0] > b[0] || (a[0] === b[0] && a[1]>b[1]);
  const best = (a,others) => !others.some(b => better(b,a));
  const keyFromURL = () => {
    const value = new URL(location.href).searchParams.get('view');
    return Object.hasOwn(views,value) ? value : 'menu';
  };
  const star = '<img aria-hidden="true" alt="" src="kit/assets/icons/star.svg" width="18" height="18">';
  function render(key) {
    const config = views[key];
    const results = window.CLASH_RESULTS[key];
    const teams = Object.keys(config.teams).sort((a,b) => results[b].stars-results[a].stars || results[b].damage-results[a].damage);
    const drafts = key==='draft';
    for(const b of buttons) b.setAttribute('aria-pressed',String(b.dataset.view===key));
    $('csv').href='downloads/'+key+'.csv';
    $('finding').textContent=config.finding;
    $('explanation').textContent=config.detail;
    $('related').textContent=config.link[0]; $('related').href=config.link[1];
    $('detail-subtitle').textContent=config.subtitle;
    $('footnote').textContent=config.note;
    const entity = ['direction','menu'].includes(key) ? 'Strategy' : drafts ? 'Army selector' : key==='entry' ? 'Entry side' : 'Army';
    const rows = teams.map(a=>{
      const r=results[a];
      const rank=1+teams.filter(b=>better([results[b].stars,results[b].damage],[r.stars,r.damage])).length;
      const triples=r.boards.filter(b=>b[0]===3).length;
      const [name,desc]=config.teams[a];
      return `<tr><td class="rank-cell"><span class="cb-rank ${rank===1?'cb-rank--first':''}">${rank}</span></td>
        <th scope="row"><span class="cb-model"><strong>${name}</strong><span>${desc}</span></span></th>
        <td data-col="Stars" class="avg-stars"><span>${star}${fmt(r.stars)}</span></td>
        <td data-col="Destruction" class="avg-dmg"><div class="cb-score"><span class="cb-bar" aria-hidden="true"><span style="width:${r.damage}%"></span></span><strong>${pct(r.damage)}</strong></div></td>
        <td data-col="${drafts?'Legal drafts':'Three-star raids'}" class="success-cell">${drafts ? r.valid+'/'+r.total : triples+'/12'}</td></tr>`;
    }).join('');
    $('rankings').innerHTML=`<table class="rankings"><caption class="sr-stats">${config.title} on 12 development bases</caption>
      <thead><tr><th scope="col" class="rank-cell">Rank</th><th scope="col">${entity}</th>
      <th scope="col">Mean stars</th><th scope="col">Mean destruction</th>
      <th scope="col" class="success-cell">${drafts?'Legal drafts':'Three-star raids'}</th></tr></thead><tbody>${rows}</tbody></table>`;
    const body = Array.from({length:12},(_,i)=>{
      const name='Base '+String(i+1).padStart(2,'0');
      const scores=teams.map(a=>results[a].boards[i]);
      const cells=scores.map((r,j)=>{
        if(r[2]===0) return '<td><span class="no-draft">No raid</span></td>';
        const pick=results[teams[j]].picks?.[i];
        const leading=!drafts&&best(r,scores);
        return `<td><span class="res-cell ${leading?'best-cell':''}">${leading?'<span class="sr-stats">Best score, </span>':''}<b>${r[0]}${star}<span class="sr-stats"> stars</span></b><span>${pct(r[1])}</span></span>${pick?'<span class="pick-name">'+picks[pick]+'</span>':''}</td>`;
      });
      const linked=key==='entry' && (i===1||i===2);
      const side=i===1?'E':'S';
      return `<tr><th scope="row">${linked?'<a class="stats-link" href="replay.html?base='+(900000+i)+'&amp;side='+side+'" aria-label="Watch '+name+'">'+name+'</a>':name}</th>${cells.join('')}</tr>`;
    }).join('');
    $('breakdown').innerHTML=`<caption class="sr-stats">${config.title} by base</caption><thead><tr><th scope="col">Base</th>${teams.map(a=>'<th scope="col">'+config.teams[a][0]+'</th>').join('')}</tr></thead><tbody>${body}</tbody>`;
    $('breakdown').parentElement.scrollLeft=0;
  }
  buttons.forEach(btn=>btn.addEventListener('click',()=>{
    const url=new URL(location.href);
    if(keyFromURL()===btn.dataset.view) return;
    url.searchParams.set('view',btn.dataset.view);
    history.pushState(null,'',url);
    render(btn.dataset.view);
  }));
  window.addEventListener('popstate',()=>render(keyFromURL()));
  render(keyFromURL());
})();
