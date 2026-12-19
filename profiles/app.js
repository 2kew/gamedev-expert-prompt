(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const node = (tag, text, cls) => {
    const el = document.createElement(tag);
    if (text != null) el.textContent = text;
    if (cls) el.className = cls;
    return el;
  };
  function button(text, action) {
    const el = node('button', text);
    el.onclick = action;
    return el;
  }
  function link(text, href) {
    const el = node('a', text);
    el.href = href;
    el.target = '_blank';
    el.rel = 'noopener noreferrer';
    return el;
  }
  const norm = text => String(text).toLowerCase().replace(/[™®’']/g,'').normalize('NFKD')
    .replace(/\p{M}/gu,'').replace(/[^\p{L}\p{N}]+/gu,' ').trim();
  const label = area => ['ai','ui'].includes(area) ? area.toUpperCase() : area[0].toUpperCase()+area.slice(1);
  const retry = () => button('Retry', () => location.reload());
  const rows = typeof gameProfiles !== 'undefined' && Array.isArray(gameProfiles) ? gameProfiles : [];
  const valid = rows.filter(g => Number.isSafeInteger(g?.appid) && g.appid > 0 && g.game);
  if (!valid.length) {
    $('warning').append('Game catalog unavailable. Restore profiles/catalog.js and reload. ', retry());
    $('brief').disabled = true;
    return;
  }
  const index = valid.map(g => {
    const facts = Array.isArray(g.facts) ? g.facts.filter(f => f?.area && f.term && f.observation && f.locator && f.url) : [];
    const areas = [...new Set(facts.map(f => f.area))];
    const genres = g.genres || [];
    const names = [g.game, g.appid, ...(g.aliases || [])].map(norm);
    const text = norm([...names, ...genres, g.decision, ...facts.flatMap(f => [f.area,f.term,f.observation])].join(' '));
    return {g, areas, genres, names, text, ready: facts.length >= 10 && facts.length === g.facts.length &&
      g.scope && g.decision && Array.isArray(g.analysis) && g.analysis.length === 3 && Array.isArray(g.unknown)};
  });
  const games = new Map(index.map(row => [String(row.g.appid), row]));
  const terms = new Map((window.Handoff?.catalog() || []).map(t => [norm(t.title), t]));
  const suggestions = [...new Set(index.flatMap(row => row.ready ? row.g.facts.map(f => f.term) : []))].sort();
  const selected = new Map();
  const pageSize = 24;
  let page = 0, results = index, current, focusedId;
  const list = $('results');
  const dialog = document.querySelector('dialog');
  const compact = matchMedia('(width < 1000px)');
  $('workspace').hidden = false;
  for (const [id,key] of [['genre','genres'],['area','areas']]) {
    for (const value of [...new Set(index.flatMap(row => row[key]))].sort()) {
      $(id).add(new Option(label(value), value));
    }
    $(id).onchange = filter;
  }
  window.gameEvidence = () => Array.from(selected.values());
  function updateSelection() {
    $('limit').hidden = selected.size < 2048;
    $('count').textContent = selected.size;
    $('send-design').disabled = !selected.size || !window.Handoff;
    for (const el of document.querySelectorAll('[data-key]')) {
      const active = selected.has(el.dataset.key);
      el.setAttribute('aria-pressed', active);
      el.textContent = active ? 'Included ✓' : 'Include';
    }
  }
  function review() {
    const items = $('items');
    items.replaceChildren();
    if (!selected.size) items.append(node('p','Use Include beside an observation to add it here.'));
    for (const [key,item] of selected) {
      const g = games.get(item.id.slice(8)).g;
      const f = g.facts[item.config.index];
      const row = node('section');
      const remove = button('Remove', () => {
        selected.delete(key);
        updateSelection();
        review();
        $('close').focus();
      });
      remove.setAttribute('aria-label','Remove '+g.game+' · '+f.term);
      row.append(node('h3',g.game+' · '+f.term),node('p',f.observation),remove);
      items.append(row);
    }
  }
  $('brief').onclick = () => { review(); dialog.showModal(); };
  $('close').onclick = () => dialog.close();

  // Design exercises, never claims about a game's renderer or implementation.
  // Match the subject first so incidental words in a description do not win.
  const cues = [
    [/\b(guard timing|deflect\w*|melee|parry|strike\w*|knockback|hitstop)\b/,'combat','Combat','Compare windup and hitstop to separate an incoming warning from confirmation of contact.'],
    [/\b(sneak\w*|stealth|detect\w*|concealment|patrol\w*|spotting)\b/,'ai','Stealth AI','Compare how the cone angle affects the time available to cross unseen.'],
    [/\b(aim\w*|sights|marksman|sniping)\b/,'motion-13','Aim distribution','Move the aim correction between joints and check whether the pose still communicates direction.'],
    [/\b(jump\w*|platforming|gravity|leap\w*)\b/,'movement','Movement','Vary gravity and compare airtime before choosing a landing window.'],
    [/\b(climb\w*|reach\w*|grapple|grappling|grip)\b/,'motion-05','Hand reach','Move the hand target beyond reach and watch for a visible gap.'],
    [/\b(walk\w*|run\w*|sprint\w*|footwork)\b/,'motion-10','Stride warp','Compare foot placement at different stride lengths to catch visible sliding.'],
    [/\b(boat\w*|shipboard|sailing|sea passage|vessels?)\b/,'dynamics-14','Hull ballast','Adjust ballast and compare how far the hull sits below the waterline.'],
    [/\b(ice|slid\w*|drift\w*|skid\w*)\b/,'dynamics-10','Friction','Vary friction and compare how far momentum carries an object.'],
    [/\b(camera|framing|lookahead|racing|driving)\b/,'camera','Camera','Adjust lookahead and compare how early the next turn becomes visible.'],
    [/\b(collapse|demolition|demolish\w*|destructible)\b/,'dynamics-08','Support removal','Remove a support and check which pieces move first.'],
    [/\b(capes?|flags?|cloth|fabric|wind)\b/,'dynamics-03','Wind gusts','Vary gust frequency to test how clearly a moving surface signals wind.'],
    [/\b(flood\w*|rain\w*|storm\w*)\b/,'terrain-07','Rain duration','Compare flooded ground at two rainfall durations before positioning safe routes.'],
    [/\b(caves?|caverns?|tunnels?)\b/,'terrain-13','Cave density','Change the density threshold to compare openings and enclosed passages.'],
    [/\b(mountains?|hills?|routes?|paths?|trails?)\b/,'terrain-16','Switchbacks','Vary the cost of turning to compare a winding route with a direct approach.'],
    [/\b(procedural\w*|world generation|landscape\w*|terrain)\b/,'terrain-01','Terrain frequency','Change noise frequency to compare the spacing of landmarks.'],
    [/\b(glow\w*|bloom|neon)\b/,'light-16','Bloom','Change the threshold and check whether a halo obscures the next marker.'],
    [/\b(light\w*|fog|mist|visibility|haze|darkness)\b/,'light-02','Fog extinction','Adjust extinction and compare how far ahead a landmark remains visible.'],
    [/\b(reflections?|polished|metallic|gloss\w*)\b/,'surface-03','Reflection roughness','Change roughness to see when reflected details stop competing with the subject.'],
    [/\b(audio|sound\w*|hearing|voice\w*|noise|echo\w*|music)\b/,'audio','Audio','Compare the same signal behind a wall and in the open using the occlusion control.'],
    [/\b(turn based|turn order|dice|cards?|deck\w*|chess|tiles?)\b/,'image-12','Outlines','Vary outline sensitivity and check which overlapping pieces remain distinct.'],
    [/\b(craft\w*|loot\w*|reward\w*|drops?|harvest\w*|collect\w*)\b/,'vfx','VFX','Compare short and long particle lifetimes as feedback for an item gained.'],
    [/\b(squad\w*|team\w*|allies|faction\w*|multiplayer|co op)\b/,'image-14','Palette size','Reduce the palette to see how closely spaced team markers could merge into one tone.'],
    [/\b(weapons?|attacks?|damage|enemies|boss\w*)\b/,'combat','Combat','Compare windups to decide how much warning a threat needs.']
  ];
  const byArea = {
    combat:['combat','Combat','Vary hitstop to make a resolved action legible without delaying the next decision.'],
    progression:['vfx','VFX','Compare burst lifetimes for marking a milestone while keeping the next action visible.'],
    systems:['image-14','Palette size','Reduce the palette to test whether a state indicator would need a shape or text label too.'],
    'level design':['camera','Camera','Compare lookahead settings for revealing a landmark before a route choice.'],
    movement:['motion-14','Look-ahead','Compare preview times for keeping the next change of direction in frame.'],
    graphics:['image-11','Toon bands','Change the number of shading bands and check which surface details remain readable.'],
    ai:['ai','Stealth AI','Try a perception cue for an autonomous actor. Change the vision cone and compare alert times.'],
    'animation/camera':['image-16','Animation cadence','Hold poses for more frames and check how the timing of motion reads.'],
    audio:['audio','Audio','Test how much a wall masks a cue by varying occlusion.'],
    ui:['image-14','Palette size','Reduce the palette to check how many distinct indicator colors survive.']
  };
  function exercise(f) {
    for (const text of [norm(f.term),norm(f.observation)]) {
      const match=cues.find(([cue])=>cue.test(text));
      if(match) return match.slice(1);
    }
    return byArea[f.area];
  }
  function observation(g, f, i) {
    const section = node('section');
    const steam = f.url === 'https://store.steampowered.com/app/'+g.appid+'/';
    const support = g.appid === 814380 && /^https:\/\/support\.activision\.com\/sekiro\/articles\/(sekiro-shadows-die-twice-game-mechanics|using-the-shinobi-prosthetic-in-sekiro-shadows-die-twice)$/.test(f.url);
    const source = steam ? g.game+' on Steam' : support ?
      (f.url.endsWith('game-mechanics') ? 'Sekiro game mechanics' : 'Using the Shinobi Prosthetic in Sekiro') : null;
    const meta = node('div',label(f.area)+' · '+(steam ? 'Publisher listing' : support ? 'Support guide' : 'Unknown source'),'meta');
    section.append(meta,node('h3',f.term),node('p',f.observation));
    const lab = exercise(f);
    if (lab) {
      const [id,title,reason] = lab;
      // The original tab holds the query, filters, page, selection and focus.
      // A copied link reveals only the two public catalog identifiers.
      const route = {page:'labs',id,returnTo:{page:'games',id:String(g.appid),focus:'detail'}};
      const hash = '#gdt1='+encodeURIComponent(JSON.stringify({v:1,route,items:[],draft:null}));
      const test = node('div',null,'experiment');
      const open = link('Try '+title+' ↗','../labs/index.html'+hash);
      open.onclick=()=>open.focus({preventScroll:true});
      test.append(open,'Design exercise · '+reason);
      section.append(test);
    }
    const tools = node('div',null,'actions');
    const term = terms.get(norm(f.term));
    const key = g.appid+'/'+i;
    const include = button('Include', () => {
      if (selected.has(key)) selected.delete(key);
      else if (selected.size >= 2048) return $('brief').focus();
      else selected.set(key,{kind:'observation',id:'profile/'+g.appid,revision:1,config:{index:i}});
      updateSelection();
    });
    include.dataset.key = key;
    include.setAttribute('aria-label','Include '+f.term);
    include.disabled = !window.Handoff || !source || !f.locator;
    tools.append(include);
    if (term) tools.append(link(term.title+' in Field guide ↗','../index.html#'+term.id));
    const details = node('details');
    details.append(node('summary','Sources'),source ? link(source+' ↗',f.url) : 'Source unavailable',
      node('p',f.locator || 'Locator unknown'));
    section.append(tools,details);
    return section;
  }
  function show(row, focus = false) {
    current = row;
    $('detail').hidden = !row;
    $('workspace').classList.toggle('open', Boolean(row && location.hash));
    $('selected').textContent = row ? 'Selected · '+row.g.game : '';
    for (const result of list.querySelectorAll('[data-id]')) {
      if (result.dataset.id === String(row?.g.appid)) result.setAttribute('aria-current','true');
      else result.removeAttribute('aria-current');
    }
    const profile = $('profile');
    profile.replaceChildren();
    if (!row) return;
    const {g,areas,genres} = row;
    const title = node('h2',g.game);
    title.tabIndex = -1;
    profile.append(node('div',[...genres,'AppID '+g.appid].join(' · '),'meta'), title);
    if (!row.ready) profile.append(node('p','Details unavailable. Restore the local catalog and retry.'),retry());
    else {
      profile.append(node('div',areas.slice(0,2).map(label).join(' / '),'systems'),
        node('p',g.decision,'decision'),node('p',g.scope,'scope'));
      const analysis = node('div',null,'analysis');
      for (const [i,part] of g.analysis.entries()) {
        const prefix = part.match(/^(Interpretation(?: of responsiveness)?|Proposed adaptation|Proposed (?:prototype test|playtest))\.\s*/);
        const p = node('p');
        p.append(node('strong',(prefix?.[1] || ['Interpretation','Proposed adaptation','Proposed playtest'][i])+'. '),
          part.slice(prefix?.[0].length || 0));
        analysis.append(p);
      }
      profile.append(analysis);
      if (g.unknown.length) profile.append(node('p','Unknown from these sources · '+g.unknown.map(label).join(', '),'unknown'));
      profile.append(node('h3',g.facts.length+' documented observations','heading'));
      g.facts.forEach((f,i) => profile.append(observation(g,f,i)));
      const footer = node('div',null,'actions');
      footer.append(button('← Back to results',back),button('Review brief',() => $('brief').click()),
        button('Top of page',() => $('brief').focus()));
      profile.append(footer);
      updateSelection();
    }
    if (focus) {
      title.focus({preventScroll:true});
      $('detail').scrollIntoView({block:'start'});
    }
  }

  function render() {
    const pages = Math.ceil(results.length/pageSize);
    $('total').textContent = results.length+' '+(results.length===1?'game':'games');
    $('pager').hidden = !pages;
    $('position').textContent = 'Page '+(page+1)+' of '+pages;
    $('prev').disabled = !page;
    $('next').disabled = page+1 >= pages;
    list.replaceChildren();
    if (!pages) {
      list.append(node('p','No games match. Clear filters or search for a related term.'));
      const words = norm($('search').value).split(' ');
      const matches = suggestions.filter(term => words.some(w => w && norm(term).includes(w)));
      for (const term of (matches.length ? matches : suggestions).slice(0,4)) {
        list.append(button(term, () => reset(term)));
      }
    }
    for (const {g} of results.slice(page*pageSize,(page+1)*pageSize)) {
      const el = button('', () => {
        focusedId = String(g.appid);
        if (location.hash === '#'+g.appid) show(games.get(focusedId),true);
        else location.hash = focusedId;
      });
      el.dataset.id = g.appid;
      el.replaceChildren(node('strong',g.game),node('span',g.decision || 'Details unavailable'));
      el.title = g.game+' — '+(g.decision || 'Details unavailable');
      list.append(el);
    }
    list.scrollTop = 0;
  }
  function unroute() {
    if (location.hash) history.replaceState(null,'',location.href.split('#')[0]);
    $('warning').replaceChildren();
  }
  function turn(number) {
    unroute();
    page = number;
    render();
    show(results[page*pageSize]);
  }
  function filter() {
    const query = norm($('search').value);
    const words = query.split(' ');
    results = index.filter(r => (!$('genre').value || r.genres.includes($('genre').value)) &&
      (!$('area').value || r.areas.includes($('area').value)) && words.every(w => r.text.includes(w)));
    const rank = r => r.names[0] === query ? 0 : r.names.includes(query) ? 1 : r.names.some(n => n.includes(query)) ? 2 : 3;
    if (query) results.sort((a,b) => rank(a)-rank(b));
    turn(0);
  }
  function reset(query='') {
    $('genre').value = $('area').value = '';
    $('search').value = query;
    filter();
    $('search').focus();
  }
  $('clear').onclick = () => reset();
  $('search').oninput = filter;
  $('prev').onclick = () => { turn(page-1); list.firstElementChild.focus(); };
  $('next').onclick = () => { turn(page+1); list.firstElementChild.focus(); };
  function back() {
    unroute();
    $('workspace').classList.remove('open');
    const el = list.querySelector('[aria-current]') || $('search');
    el.focus();
    el.scrollIntoView({block:'nearest'});
  }
  $('back').onclick = back;
  function route() {
    $('warning').replaceChildren();
    if (!window.Handoff) $('warning').textContent = 'Brief transfer unavailable. Restore web/handoff.js and reload.';
    if (!location.hash) {
      if (focusedId && current) back();
      else show(results[page*pageSize]);
      return;
    }
    try {
      let id = location.hash.slice(1);
      if (location.hash.startsWith('#gdt1=')) {
        const data = window.Handoff.readLink();
        if (data.route.page !== 'games') throw Error();
        window.Handoff.reviewItems(data.items);
        id = data.route.id;
        if (!id) { show(undefined); return; }
      }
      const row = games.get(id);
      if (!row) throw Error();
      if (!results.includes(row)) {
        $('genre').value = $('area').value = $('search').value = '';
        results = index;
        page = -1;
      }
      const target = Math.floor(results.indexOf(row)/pageSize);
      if (target !== page) { page = target; render(); }
      focusedId = id;
      show(row,true);
      const el = list.querySelector('[aria-current]');
      if (!compact.matches && el) {
        const bounds = list.getBoundingClientRect(), box = el.getBoundingClientRect();
        if (box.top < bounds.top) list.scrollTop += box.top-bounds.top;
        if (box.bottom > bounds.bottom) list.scrollTop += box.bottom-bounds.bottom;
      }
    } catch {
      show(undefined);
      $('warning').textContent = 'This game link is invalid or unavailable in this catalog. Search for a game below.';
    }
  }
  render();
  route();
  window.addEventListener('hashchange',route);
})();
