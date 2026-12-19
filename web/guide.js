(() => {
  'use strict';
  if (typeof guideData==='undefined' || typeof createScene==='undefined' || typeof Motion==='undefined') return;
  const $ = s => document.querySelector(s);
  const input = $('input'), list = $('#results'), detail = $('#detail'), dialog = $('dialog');
  const compact = matchMedia('(max-width:800px)');
  const {mechanics, names, games, cases} = guideData;
  // Search rows use kind for the tab. Keep the source's evidence kind intact.
  const gameById = new Map(games.map(g=>[g.id,g]));
  const families = {mechanics, names, games:games.map(g=>({...g,linked:[]}))};
  const esc = s => String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
  const norm = s => s.toLowerCase().normalize('NFKD').replace(/\p{M}/gu,'').replace(/['’]/g,'').replace(/[^\p{L}\p{N}]+/gu,' ').trim();
  // Keep existing bookmarks and saved drafts stable as search normalization evolves.
  const slug = s => s.toLowerCase().replace(/['’]/g,'').replace(/[^a-z0-9]+/g,' ').trim().replaceAll(' ','-');
  const byKey = new Map(), linkedGames = new Map(families.games.map(g=>[g.id,g]));
  const evidence = $('#evidence'), termsByGame = new Map();
  const gameKey = title => norm(title).replaceAll(' ','');
  const count = n => n.toLocaleString('en-US');
  // A glossary example belongs to one term. Mechanics use separate game IDs.
  const glossary=names.filter(row=>row.definition);
  let covered=0, exampleCount=0;
  for(const row of glossary) {
    if(!row.examples?.length) continue;
    covered++;
    exampleCount+=row.examples.length;
    row.gameTitles=[...new Set(row.examples.map(e=>e.game))];
    for(const game of row.gameTitles) {
      const key=gameKey(game);
      if(!termsByGame.has(key)) termsByGame.set(key,new Set());
      termsByGame.get(key).add(row);
    }
  }
  $('#covered').textContent=count(covered)+' of '+count(glossary.length)+' glossary terms covered';
  $('#coverage progress').max=glossary.length || 1;
  $('#coverage progress').value=covered;
  $('#totals').textContent=count(glossary.length-covered)+' missing · '+count(exampleCount)+
    (exampleCount===1?' example':' examples')+' · '+count(termsByGame.size)+(termsByGame.size===1?' game':' games');
  const lab = {
    Jump:'coyote-time jump-buffering variable-jump-height apex-gravity',
    Move:'acceleration deceleration air-control planar-speed',
    Land:'landing-recovery animation-blending',
    Camera:'camera-damping camera-lookahead camera-shake',
    Hit:'hitstop hitbox knockback recovery'
  };
  const glyphs = {
    locomotion:'M4 4v9l4-4m-4 4-3-3M2 19h20M13 5h7v7m0-7-8 8',
    movement:'M3 19C3 4 15 1 21 15m-6-2 6 3 1-7',
    combat:'M5 3l12 12-2 2L3 5V3zm7 16 7-7m-3 4 5 5M4 14v7m-3-4h6',
    camera:'M2 7h6l2-3h4l2 3h6v13H2zM16 13a4 4 0 1 1-8 0 4 4 0 0 1 8 0',
    games:'M8 6h8q4 0 5 6l1 5q0 5-6-1H8q-6 6-6 1l1-5q1-6 5-6M6 11h5m-2.5-2.5v5M16 12h.3m2-2h.3',
    names:'M12 5Q8 2 2 4v15q6-2 10 1 4-3 10-1V4q-6-2-10 1v15',
    other:'M12 2l10 6-10 6L2 8zM2 13l10 6 10-6M2 17l10 6 10-6'
  };
  const featured = ['landing-recovery','coyote-time','jump-buffering','hitstop','camera-damping','air-control','drifting'];
  const stem = w => w.replace(/(?:ing|ed|s)$/,'');
  const tokens = s => norm(s).split(' ').filter(w=>w.length>1 && !/^(the|it|that|for|to|when|on|me|my|let|and|in|is|can|make|want|like|should|with)$/.test(w)).map(stem);
  const frequencies = new Map();
  for (const [kind, rows] of Object.entries(families)) {
    for (const row of rows) {
      row.kind = kind;
      row.name = row.term || row.title;
      row.key = kind+'/'+(row.id || slug(row.name));
      row.hint = row.phrases?.[0] || row.request || row.observation;
      row.family = kind === 'mechanics' ? row.topic : kind;
      row.labels = [row.name, row.id || row.name, ...(row.aliases || []), ...(row.note?.aliases || [])].map(norm);
      const hints = [...(row.phrases || [row.hint]),row.topic || '',row.definition || '',
        ...(row.note?.phrases || []),
        ...(kind==='mechanics' ? row.examples.map(id=>gameById.get(id).title) : row.gameTitles || []),
        ...(row.linked || []).map(t=>t.term)];
      row.terms = new Set(tokens([...row.labels,...hints].join(' ')));
      row.examplesText = hints.map(norm);
      byKey.set(row.key,row);
      for (const w of row.terms) frequencies.set(w,(frequencies.get(w)||0)+1);
    }
    const priority = r => featured.includes(r.id) ? featured.indexOf(r.id) : 100;
    rows.sort((a,b)=>priority(a)-priority(b) || a.name.localeCompare(b.name));
    if(kind==='mechanics') {
      for(const m of rows) for(const id of m.examples) linkedGames.get(id).linked.push(m);
    }
  }
  const incoming = new Map();
  for(const row of mechanics) for(const {target} of row.links || []) {
    if(!incoming.has(target)) incoming.set(target,new Set());
    incoming.get(target).add(row);
  }
  const mechanic = id => byKey.get('mechanics/'+id);
  const byTerm = new Map([...names,...mechanics].map(r=>[r.term,r]));
  function rank(row,q,words,gameTerms) {
    if (!q) return 1;
    // A sequel can use the original game's name as a shorthand. Prefer the
    // exact edition's evidence unless a canonical title matches too.
    if (row.kind==='games' && gameTerms && gameKey(row.title)!==gameKey(q) &&
        row.labels.some(label=>gameKey(label)===gameKey(q))) return 7500;
    if (row.labels.includes(q)) return 10000;
    if (row.labels.some(label=>label.replaceAll(' ','')===q.replaceAll(' ',''))) return 9000;
    if (gameTerms?.has(row)) return 8000;
    if (row.examplesText.includes(q)) return 8000;
    if (row.labels.some(s=>s.startsWith(q))) return 3000;
    if (row.labels.some(s=>s.includes(q))) return 1500;
    if (row.id==='landing-recovery' && /\bland(ing)?\b/.test(q) && /heav|slow|speed/.test(q) && !/punch|hit|plane/.test(q)) return 1000;
    if (row.id==='slow-motion' && /land (a )?(hit|punch)/.test(q)) return 1000;
    let score=0;
    for(const word of words) {
      if(row.terms.has(word)) score += Math.log((byKey.size+1)/frequencies.get(word));
    }
    return score;
  }
  let tab='mechanics', selected, results, shown, previousScroll=0, selectionGoal='', linkedGame='';
  const sessionKey='gamedev.guide.v1';
  let picks=new Set(), manualMode=false;
  const pickedGames = new Map();
  try {
    const draft=JSON.parse(sessionStorage.getItem(sessionKey));
    if(draft) {
      picks=new Set(draft.keys.filter(k=>byKey.has(k)));
      for (const key of picks) {
        const value=draft.games?.[key];
        if(typeof value==='string') pickedGames.set(key,value);
      }
      $('#goal').value=draft.goal;
      $('#limits').value=draft.limits;
      $('#mode').value=draft.mode;
      manualMode=Boolean(draft.manualMode);
    }
  } catch {}
  function save() {
    $('#count').textContent=picks.size;
    try {
      sessionStorage.setItem(sessionKey,JSON.stringify({keys:[...picks],games:Object.fromEntries(pickedGames),goal:$('#goal').value,
        limits:$('#limits').value,mode:$('#mode').value,manualMode}));
      window.guideDirty=false;
    } catch {
      window.guideDirty=!!(picks.size||$('#goal').value||$('#limits').value);
      $('#count').title='Draft kept on this page only';
      $('#notice').textContent='Session only. Export recovery JSON before leaving.';
    }
  }
  function visibleRows() {
    for (const r of results[tab].slice(shown,shown+40)) {
      const b=document.createElement('button');
      const family=r.family;
      const match=r.gameTitles?.find(t=>gameKey(t)===gameKey(input.value));
      const titles=match ? [match,...r.gameTitles.filter(t=>t!==match)] : r.gameTitles;
      b.className='result';
      b.dataset.key=r.key;
      b.setAttribute('aria-current',r===selected);
      b.innerHTML='<i data-family="'+esc(family)+'"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="'+(glyphs[family]||glyphs.other)+'"/></svg></i>'+
        '<span><strong>'+esc(r.name)+'</strong><small>'+esc(r.hint)+'</small>'+
        (r.gameTitles?'<small class="titles">'+esc(titles.slice(0,3).join(' · ')+(r.gameTitles.length>3?' +'+(r.gameTitles.length-3):''))+'</small>':'')+'</span>';
      list.append(b);
    }
    shown+=40;
    if (shown<results[tab].length) list.insertAdjacentHTML('beforeend','<button id="more">Show more</button>');
  }
  function matchesFilter(row) {
    if(evidence.value==='all') return true;
    if(!row.definition) return false;
    return evidence.value==='with' ? row.examples?.length : !row.examples?.length;
  }
  function render(auto=false, target=null) {
    const q=norm(input.value), words=new Set(tokens(q));
    const gameTerms=termsByGame.get(q.replaceAll(' ',''));
    const score=row=>rank(row,q,words,gameTerms);
    if(tab!=='names' || (target && !matchesFilter(target))) evidence.value='all';
    results={};
    for(const [kind,rows] of Object.entries(families)) {
      const filtered=kind==='names' ? rows.filter(matchesFilter) : rows;
      results[kind]=filtered.map(r=>[r,score(r)]).filter(x=>x[1]).sort((a,b)=>b[1]-a[1]).map(x=>x[0]);
    }
    if(auto && q && evidence.value==='all') {
      const best=Object.keys(families).map(k=>results[k][0]).filter(Boolean)
        .sort((a,b)=>score(b)-score(a))[0];
      if(best) tab=best.kind;
    }
    $('#coverage').hidden=tab!=='names';
    for (const b of document.querySelectorAll('#tabs button')) {
      b.setAttribute('aria-pressed',b.dataset.tab===tab);
      b.querySelector('b').textContent=count(results[b.dataset.tab].length);
    }
    selected=target || results[tab][0];
    $('#status').textContent=results[tab].length+' results in '+(tab==='names'?'glossary':tab);
    list.replaceChildren();
    shown=0;
    if (!selected) {
      list.innerHTML=evidence.value!=='all' ?
        '<p>No terms match this filter and search.</p><button id="reset">Show all glossary terms</button>' :
        '<p>No results in this section. Try another tab or a shorter phrase.</p><button id="clear">Clear search</button>';
    } else {
      // Keep a deep link visible without constructing thousands of earlier rows.
      const index=results[tab].indexOf(selected);
      if(index>=40) results[tab].unshift(...results[tab].splice(index,1));
      visibleRows();
    }
    list.scrollTop=0;
    showDetail();
    if(target && !compact.matches) list.querySelector('[aria-current=true]')?.scrollIntoView({block:'nearest'});
  }
  const jump = r => '<button class="text" data-key="'+esc(r.key)+'">'+esc(r.name)+'</button>';
  const section = (title,content) => '<section><h3>'+title+'</h3>'+content+'</section>';
  const bullets = rows => '<ul>'+rows.map(r=>'<li>'+r+'</li>').join('')+'</ul>';
  function mechanicExample(row,id) {
    return {...gameById.get(id),...row.observations?.[id]};
  }
  function observation(game) {
    const source=[game.kind,game.locator,'Checked '+game.reviewed].filter(Boolean).join(' · ');
    return '<p>'+esc(game.observation)+'</p><a href="'+esc(game.url)+'" target="_blank" rel="noreferrer">View source ↗</a> <small> · '+esc(source)+'</small>';
  }
  function examplesFor(row,key=linkedGame||gameKey(input.value)) {
    const matches=row.examples.filter(e=>gameKey(e.game)===key);
    return matches.length ? matches : row.examples;
  }
  function gameExamples(row) {
    if(!row.examples?.length) return '<p>No verified game example yet.</p>';
    const group=row.examples.length>6?examplesFor(row):row.examples;
    const all=group.length>6 ? '<a href="references/index.html#'+encodeURIComponent(row.term)+'">Browse all '+count(group.length)+' observations ↗</a>':'';
    return all+group.slice(0,6).map(e=>'<div class="example"><strong>'+esc(e.game)+'</strong> <small>'+esc(e.kind)+'</small>'+
      '<p>'+esc(e.observation)+'</p><a href="'+esc(e.url)+'" target="_blank" rel="noreferrer">'+
      'Source · '+esc(e.locator)+' ↗</a> <small> · Checked '+esc(e.reviewed)+'</small></div>').join('');
  }
  function showDetail() {
    const r=selected;
    detail.replaceChildren();
    if(!r) return;
    const isName=r.kind==='names', isGame=r.kind==='games';
    const area=Object.keys(lab).find(k=>lab[k].split(' ').includes(r.id));
    const label=isName?(r.definition?'Glossary · ':'Candidate · ')+r.topic:isGame?'Game source':'Reviewed mechanic · '+r.topic;
    let html='<button id="back">← Back to results</button><span class="eyebrow '+(isName&&!r.definition?'warning':'')+'">'+esc(label)+'</span>'+
      '<h2 tabindex="-1">'+esc(r.name)+'</h2>';
    if (isGame) {
      const game=gameById.get(r.id);
      html+=section(game.kind?'Game observation':'Observed behavior',observation(game))+section('Explore mechanics',bullets(r.linked.map(m=>jump(m)+' — '+esc(m.definition))));
      const terms=termsByGame.get(gameKey(r.name));
      if(terms) html+=section('Glossary examples',bullets([...terms].map(jump)));
    } else {
      html+='<p class="lead">'+esc(r.definition||r.request)+'</p>';
    }
    html+='<div class="actions"><button id="pick" class="primary">'+(picks.has(r.key)?'✓ In brief':'＋ Add to brief')+'</button>';
    if(area) html+='<a class="btn" href="playground/index.html#'+area+'" title="Opens the tuning tab without changing either profile">Open '+area+' in Motion Lab ↗</a>';
    if(isName && r.examples?.length) html+='<a class="btn" href="references/index.html#'+encodeURIComponent(r.term)+'">Check sources ↗</a>';
    html+='</div>';
    if(isName && r.definition) {
      const gameplay=mechanic(r.mechanic);
      if(gameplay) html+=section(gameplay.plan?'Worked plan':'Gameplay details',jump(gameplay));
      const links=(r.connections||[]).filter(l=>l.type!=='compare' && byTerm.has(l.target));
      if(links.length)html+=section('Connections',bullets(links.map(l=>
        '<small>'+esc(l.type.replaceAll('_',' '))+'</small> '+jump(byTerm.get(l.target))+' — '+esc(l.why))));
      const study=r.experiment;
      if(study)html+='<section><details><summary>Build and compare</summary><p>'+esc(study.question)+'</p>'+
        bullets(study.options.map(esc))+'<h3>Steps</h3><ol>'+study.steps.map(s=>'<li>'+esc(s)+'</li>').join('')+
        '</ol><h3>Check the result</h3>'+bullets(study.tests.map(esc))+'<p>'+esc(study.pitfalls.join(' '))+'</p></details></section>';
      html+=section('Game examples',gameExamples(r));
      html+=section('Example request','<p>'+esc(r.request)+'</p>');
      const other=byTerm.get(r.related);
      html+=section('Try this','<p>'+esc(r.implementation)+'</p>')+
        section('How to check','<p>'+esc(r.check)+'</p>');
      if(!r.note) html+=section('Compare','<p>'+(other?jump(other)+' — '+esc(other.definition):esc(r.related))+'</p>');
    }
    if(isName && r.note) {
      const note=r.note, compare=[...new Set([...note.compare,r.related])].map(name=>byTerm.get(name)).filter(Boolean);
      html+=section('Technical note','<p>'+esc(note.definition)+'</p>'+
        (note.aliases.length?'<small>Also called '+esc(note.aliases.join(', '))+'</small>':''));
      if(compare.length) html+=section('Compare',bullets(compare.map(other=>
        jump(other)+' — '+esc(other.note?.definition || other.definition || other.request))));
      html+=section('Further checks','<p>'+esc(note.try)+'</p><p>'+esc(note.check)+'</p><a href="'+esc(note.url)+'" target="_blank" rel="noreferrer">Engine reference ↗</a>');
    } else if(isName && !r.definition) html+=section('Research lead','<p>Check this name against the game before using it. This suggestion has no reviewed definition or game source.</p>');
    if(r.kind==='mechanics') {
      const rule=r.id==='landing-recovery'?'To keep speed, blend into a knee bend and leave horizontal movement alone. For a real slowdown, brake once on touchdown. Choose the rate from takeoff speed and duration from jump height.':r.implementation;
      html+=section('One way to build it','<p>'+esc(rule)+'</p><h3>Watch for</h3><p>'+esc(r.tradeoff)+'</p>');
      if(r.plan) {
        const plan=r.plan;
        html+='<section><details><summary>Compare approaches</summary><p>'+esc(plan.question)+'</p>'+bullets(plan.options.map(esc))+'</details>'+
          '<details><summary>Worked example · values to playtest</summary><ol>'+plan.steps.map(s=>'<li>'+esc(s)+'</li>').join('')+'</ol>'+
          bullets(plan.cases.map(c=>esc(c.when)+' — '+esc(c.then)))+bullets(plan.interrupts.map(esc))+'</details></section>';
      }
      if(r.links?.length) html+=section('How it fits together',bullets(r.links.map(l=>
        '<small>'+({requires:'Requires',exception:'Exception',interacts:'Interacts with',alternative:'Alternative'})[l.type]+'</small> '+jump(mechanic(l.target))+' — '+esc(l.why))));
      const linked = new Set((r.links || []).map(l=>l.target));
      const peers = (r.related || []).filter(id=>!linked.has(id)).map(mechanic).filter(Boolean);
      if(peers.length) html+=section('Also related',bullets(peers.map(row=>jump(row))));
      const back = [...(incoming.get(r.id) || [])].filter(row=>!linked.has(row.id) && !peers.includes(row));
      if(back.length) html+='<section><details><summary>Referenced by '+count(back.length)+
        (back.length===1?' mechanic':' mechanics')+'</summary>'+bullets(back.map(row=>jump(row)))+'</details></section>';
      const tests=[...new Set([...(r.tests||[]),...(r.plan?.tests||[])])];
      if(tests.length) html+=section('Playtest',bullets(tests.map(esc)));
      html+=section('Game references',r.examples.map(k=>'<h3>'+jump(linkedGames.get(k))+'</h3>'+observation(mechanicExample(r,k))).join('') || '<p>No direct example has been verified yet.</p>');
    }
    detail.innerHTML=html;
  }
  function openRow(row,followingLink=false) {
    // A comparison can move outside the filtered list. Keep the original request for the brief.
    if(!followingLink) selectionGoal=input.value;
    linkedGame=followingLink && selected?.kind==='games' && row.kind==='names' ? gameKey(selected.name) : '';
    if(!document.body.classList.contains('reading')) previousScroll=scrollY;
    if(row.kind!==tab || !results[tab].includes(row)) {
      input.value=''; tab=row.kind; render(false,row);
    } else if(results[tab].indexOf(row)>=shown) {
      render(false,row);
    } else {
      selected=row;
      for(const b of list.querySelectorAll('.result')) b.setAttribute('aria-current',b.dataset.key===row.key);
      showDetail();
    }
    document.body.classList.add('reading');
    if(compact.matches) scrollTo(0,0);
    else if(detail.getBoundingClientRect().top<0) detail.scrollIntoView({block:'start'});
    detail.querySelector('h2').focus({preventScroll:true});
    history.replaceState(null,'','#'+row.key);
  }
  function back() {
    document.body.classList.remove('reading');
    history.replaceState(null,'',location.href.split('#')[0]);
    scrollTo(0,previousScroll);
    list.querySelector('[aria-current=true]')?.focus({preventScroll:true});
    list.querySelector('[aria-current=true]')?.scrollIntoView({block:'nearest'});
  }
  function search(auto=true) {
    linkedGame='';
    selectionGoal=input.value;
    document.body.classList.remove('reading');
    if(location.hash) history.replaceState(null,'',location.href.split('#')[0]);
    render(auto);
  }
  input.oninput=()=>search();
  evidence.onchange=()=>search(false);
  input.onkeydown=e=>{if(e.key==='Enter' && selected) openRow(selected);};
  document.addEventListener('keydown',e=>{
    if(dialog.open || e.target===input || e.ctrlKey || e.metaKey || e.altKey) return;
    if(e.key==='/') {
      e.preventDefault();
      if(compact.matches && document.body.classList.contains('reading')) back();
      input.focus();
    } else if(e.key==='Escape' && document.body.classList.contains('reading')) back();
  });
  $('#samples').onclick=e=>{
    if(e.target.matches('button')) {evidence.value='all'; input.value=e.target.textContent; search(); input.focus();}
  };
  $('#tabs').onclick=e=>{
    const button=e.target.closest('button');
    if(button) {tab=button.dataset.tab; search(false);}
  };
  $('#browse').onclick=e=>{
    const b=e.target.closest('button');
    if(!b) return;
    if(b.dataset.key) openRow(byKey.get(b.dataset.key),detail.contains(b));
    if(b.id==='clear') {input.value=''; search(); input.focus();}
    if(b.id==='reset') {input.value=''; evidence.value='all'; search(false); input.focus();}
    if(b.id==='more') {const prev=b.previousElementSibling; b.remove(); visibleRows(); prev.nextElementSibling.focus();}
    if(b.id==='back') back();
    if(b.id==='pick') {
      if(picks.has(selected.key)) { openBrief(); return; }
      if(!picks.size && !$('#goal').value) $('#goal').value=selectionGoal;
      if(selected.id==='landing-recovery') inferLanding();
      picks.add(selected.key);
      const key=linkedGame||gameKey(input.value);
      if(selected.kind==='names' && selected.examples?.some(e=>gameKey(e.game)===key)) {
        pickedGames.set(selected.key,key);
      }
      b.textContent='✓ In brief';
      save();
      $('#status').textContent='Added '+selected.name+' to brief';
    }
  };
  function inferLanding() {
    if(manualMode) return;
    const q=norm($('#goal').value);
    const keep=/\b(keep|without losing|preserve|retain).*?(speed|momentum)|dont slow|do not slow|never slow|no slow|no speed loss|no braking/.test(q);
    let mode='ask';
    if (!$('#limits').value.trim()) {
      if(/\b(short|small|low) hops?.*(keep|not stop).*but.*(big|high) jump/.test(q)) mode='only-high';
      else if (keep && !/\b(unless|except|only)\b/.test(q)) {
        mode=/wall ?jump/.test(q) && !/\b(all|every|any|ordinary|normal)\b/.test(q)?'wall-only':'pose';
      } else if (!keep && /slow.*unless.*fast.*or.*high/.test(q)) mode='slow-low';
    }
    $('#mode').value=mode;
  }
  function excluded(rows, text) {
    const negative=/\b(?:no|without|exclude|avoid|disable|never use|(?:do not|dont) (?:add|use|include))\s+/;
    const negatives=text.split(/[.!?;\n]+/).flatMap(sentence=>norm(sentence).split(negative).slice(1))
      .map(n=>n.split(/\b(?:but|keep|preserve|instead)\b/)[0].trim());
    return new Set(rows.filter(r=>negatives.some(n=>{
      const words=' '+n+' ';
      return r.labels.some(label=>words.includes(' '+label+' ') || words.includes(' '+label.replaceAll(' ','')+' ')) ||
        r.note?.phrases.some(phrase=>norm(phrase)===n);
    })));
  }
  // The browser composes explicitly selected mechanics. Free text stays in the brief as constraints.
  function preview() {
    const rows=[...picks].map(k=>byKey.get(k));
    const chosen=rows.filter(r=>r.kind==='mechanics'), mode=$('#mode').value;
    const hasLanding=chosen.includes(mechanic('landing-recovery'));
    $('#modeLabel').hidden=!hasLanding;
    const lines=['# Mechanics brief','','Goal — '+($('#goal').value||'Confirm the intended player experience.'),
      'Exceptions — '+($('#limits').value||'Preserve unrelated behavior.'),'',
      'Check the existing project first. Resolve any conflict with the goal or exceptions before editing.'];
    const candidates=rows.filter(r=>r.kind==='names');
    const veto=excluded([...mechanics,...candidates],$('#goal').value+'\n'+$('#limits').value);
    const visited=new Set(), conflicts=new Set();
    function cite(example) {
      const label=example.title||example.game;
      const source=[example.locator,'Checked '+example.reviewed,example.url].filter(Boolean).join(' · ');
      lines.push('- '+label+(example.kind?' ('+example.kind+')':'')+' — '+example.observation,'  Source — '+source);
    }
    function add(r) {
      if(visited.has(r)) return;
      if(veto.has(r)) {
        conflicts.add(r.name);
        return;
      }
      visited.add(r);
      const landing=r.id==='landing-recovery';
      for(const l of r.links||[]) {
        if(l.type!=='requires') continue;
        if(landing && ['pose','ask','wall-only'].includes(mode) && l.target!=='ground-detection') continue;
        add(mechanic(l.target));
      }
      lines.push('','## '+r.name+' ['+r.id+']'+(chosen.includes(r)?'':' · prerequisite'));
      if(landing) {
        if(!['ask','wall-only'].includes(mode) && veto.has(mechanic('animation-blending')))
          conflicts.add('Animation blending');
        lines.push('Consume walkable contact once. Cancel on jump, lost support, forced movement or respawn.');
        if(!veto.has(mechanic('jump-buffering'))) lines.push('A legal queued jump wins.');
        if(!veto.has(mechanic('wall-jump'))) lines.push('Exempt wall launches even if the state changes in flight.');
        if(mode==='wall-only' && veto.has(mechanic('wall-jump'))) conflicts.add('Wall jump');
        if(mode==='pose') lines.push('Weight through knee bend only. Add no braking. Compare horizontal speed immediately before and after contact on level ground.');
        else if(mode==='wall-only') lines.push('Preserve wall-jump speed. Confirm ordinary jumps behave exactly as before.');
        else if(mode==='ask') lines.push('Decide whether to change speed or only blend the pose. Confirm exclusions before choosing values.');
        else {
          lines.push('Proposed values. Fast starts at 5 m/s horizontal takeoff speed. High starts at 1.5 m peak rise. Clamp speed at zero. Use one movement owner.');
          for(const c of cases) {
            const skip=mode==='slow-low' && (c.height==='high'||c.speed==='fast') || mode==='only-high' && c.height==='low';
            lines.push('- '+c.speed+' / '+c.height+' — '+(skip?'keep speed':c.brake+' m/s² for '+c.duration_ms+' ms')+', '+c.pose+', blend '+c.blend_ms+' ms.');
          }
          lines.push('Test each boundary and cancel on interruption or respawn.');
        }
      } else if(r.id==='deceleration' && hasLanding && !chosen.includes(r)) {
        lines.push('Replace drive even with run held during active braking. Reduce current speed by rate times elapsed seconds, limited to the remaining window.');
      } else {
        lines.push(r.implementation);
        if(chosen.includes(r)) {
          for(const link of r.links||[]) if(!veto.has(mechanic(link.target)) && (link.type==='exception'||chosen.includes(mechanic(link.target))))
            lines.push('- '+link.target+' — '+link.why);
        }
        if(chosen.includes(r) && r.plan) {
          const plan=r.plan;
          lines.push(plan.question, ...plan.options.map(option=>'- '+option), 'Worked example · values to playtest');
          plan.steps.forEach((step,i)=>lines.push((i+1)+'. '+step));
          for(const c of plan.cases) lines.push('- '+c.when+' — '+c.then);
          for(const rule of plan.interrupts) lines.push('- '+rule);
        }
        for(const test of new Set([...(r.tests||[]),...(r.plan?.tests||[])])) lines.push('- Check — '+test);
      }
      if(chosen.includes(r) && r.observations) {
        lines.push('','Game examples');
        for(const id of r.examples) cite(mechanicExample(r,id));
      }
    }
    chosen.forEach(add);
    for(const r of candidates) if(veto.has(r)) conflicts.add(r.name);
    if(conflicts.size) {
      lines.splice(5);
      lines.push('', 'Conflict — '+[...conflicts].join(', ')+' is both excluded and selected or required. Resolve before building.');
    }
    for(const r of rows) {
      if(r.kind==='names' && !veto.has(r)) {
        lines.push('',(r.definition?'Glossary — ':'Candidate — ')+r.name+' · '+r.request);
        if(r.definition) lines.push(r.definition,'- Try — '+r.implementation,'- Check — '+r.check,'- Compare — '+r.related);
        if(r.note) {
          lines.push(r.note.definition,'- Try — '+r.note.try,'- Check — '+r.note.check);
          if(r.note.compare.length) lines.push('- Compare — '+r.note.compare.join(', '));
          lines.push('- Engine reference — '+r.note.url);
        }
        if(r.examples?.length) {
          lines.push('','Game examples');
          const group=r.examples.length>6?examplesFor(r,pickedGames.get(r.key)||''):r.examples;
          if(group.length>6)lines.push('Showing 6 of '+group.length+' observations. Look up the term in Reference finder for all examples.');
          for(const e of group.slice(0,6)) cite(e);
        }
      }
      if(r.kind==='games') {
        const game=gameById.get(r.id);
        if(game.kind || game.locator) cite(game);
        else lines.push('','Observed in '+r.name+' — '+r.observation,r.url);
      }
    }
    $('#preview').value=picks.size?lines.join('\n'):'';
    $('#copy').disabled=$('#download').disabled=!picks.size;
    $('#notice').textContent='';
    save();
  }
  function openBrief() {
    $('#items').innerHTML=[...picks].map(k=>'<p>'+esc(byKey.get(k).name)+
      '<button data-remove="'+esc(k)+'">Remove</button></p>').join('')||'<p>Add mechanics, sources or glossary entries from the field guide.</p>';
    preview();
    if(!dialog.open) dialog.showModal();
  }
  $('#items').onclick=e=>{
    if(e.target.dataset.remove) {
      picks.delete(e.target.dataset.remove);
      pickedGames.delete(e.target.dataset.remove);
      if(e.target.dataset.remove==='mechanics/landing-recovery') manualMode=false;
      if(selected?.key===e.target.dataset.remove) $('#pick').textContent='＋ Add to brief';
      openBrief();
      $('#close').focus();
    }
  };
  $('#close').onclick=()=>dialog.close();
  $('#brief').onclick=openBrief;
  for(const id of ['#goal','#limits']) $(id).oninput=()=>{inferLanding();preview();};
  $('#mode').onchange=()=>{manualMode=true;preview();};
  $('#copy').onclick=async()=>{
    try {
      await navigator.clipboard.writeText($('#preview').value);
      $('#notice').textContent='Copied';
    } catch {
      $('#preview').focus(); $('#preview').select(); $('#notice').textContent='Selected for manual copy';
    }
  };
  $('#download').onclick=()=>{
    const a=document.createElement('a');
    a.href=URL.createObjectURL(new Blob([$('#preview').value],{type:'text/markdown;charset=utf-8'}));
    a.download='mechanics-brief.md'; a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),5000);
  };
  window.showGuideRoute=id=>{
    const row=byKey.get(id);
    if(row)openRow(row);
  };
  window.guideEvidence=()=>{
    const items=[];
    for(const id of picks){
      const row=byKey.get(id);
      items.push({kind:'term',id,revision:1,config:{}});
      const selected=pickedGames.get(id);
      if(selected&&row.kind==='names'){
        const index=row.examples.findIndex(e=>gameKey(e.game)===selected);
        if(index!==-1)items.push({kind:'observation',id,revision:1,config:{index}});
      }
    }
    const goal=$('#goal').value,preserve=$('#limits').value;
    return [items,goal||preserve?{goal,preserve}:null];
  };
  createScene($('canvas')).cover();
  save();
  render();
  const deepLink=byKey.get(location.hash.slice(1));
  if(deepLink) openRow(deepLink);
  $('#brief').disabled=false;
  input.disabled=false;
  $('#error').hidden=true;
})();
