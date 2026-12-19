(() => {
  'use strict';
  const $ = selector => document.querySelector(selector);
  const all = selector => Array.from(document.querySelectorAll(selector));
  const element = (tag, text='') => {
    const node = document.createElement(tag);
    node.textContent = text;
    return node;
  };
  const icons = {
    movement:'M2 16h6m-4-4h5M6 8h5m-1 12 4-7-2-3 3-4 3 4h4m-8 3 5 2 1 5M19 4a1.5 1.5 0 1 1-3 0 1.5 1.5 0 1 1 3 0',
    combat:'M3 3l5 1 10 11-3 3L4 8zM13 20l7-7m-4 3 5 5M4 15v6m-3-3h6M18 3v4m-2-2h4',
    light:'M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0',
    camera:'M3 8V4h5m8 0h5v4m0 8v4h-5m-8 0H3v-4M16 12a4 4 0 1 1-8 0 4 4 0 1 1 8 0',
    materials:'M12 2l9 5v10l-9 5-9-5V7zM3 7l9 5 9-5M12 12v10M7 5l9 5',
    animation:'M3 7v13h14M7 3h14v13H7zM12 7l4 2.5-4 2.5z',
    ai:'M12 2l4 4-4 4-4-4zM12 10v4m-7 2v-2h14v2M3 17h4v4H3zm14 0h4v4h-4z',
    audio:'M3 10v4m4-8v12m5-15v18m5-14v10m4-7v4',
    vfx:'M10 5l2 7 6 2-6 2-2 6-2-6-6-2 6-2zM18 2v6m-3-3h6M4 4v3M2.5 5.5h3',
    file:'M5 3h9l5 5v13H5zM14 3v6h5M9 13h6m-6 4h4',
    sync:'M2 9h4l3-6 5 18 4-12h4',
    play:'M6 4l13 8-13 8z',pause:'M8 5v14M16 5v14',
    replay:'M3 11a9 9 0 1 1 2 7M3 5v6h6',add:'M12 5v14M5 12h14',
    volume:'M3 9h4l5-5v16l-5-5H3zM16 8q4 4 0 8m3-11q7 7 0 14',
    tune:'M3 7h6m4 0h8M3 17h10m4 0h4M9 5h4v4H9zm4 10h4v4h-4z',
    edit:'M4 16 17 3l4 4L8 20l-5 1zM14 6l4 4',
    trial:'M9 3h6M10 3v6l-7 11h18L14 9V3M7 14h10',
    copy:'M9 9h11v11H9zM5 15H3V3h12v2',close:'M6 6l12 12M6 18 18 6',
    download:'M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5'
  };
  function icon(name) {
    const svg = document.createElementNS('http://www.w3.org/2000/svg','svg');
    const path = document.createElementNS(svg.namespaceURI,'path');
    svg.setAttribute('aria-hidden','true');
    svg.setAttribute('viewBox','0 0 24 24');
    path.setAttribute('d', icons[name]);
    svg.append(path);
    return svg;
  }
  all('[data-icon]').forEach(node => node.replaceWith(icon(node.dataset.icon)));
  const scenes = window.LabScenes;
  if (!scenes?.length) {
    $('#saved').disabled = true;
    return;
  }

  const contexts = all('canvas').map(canvas => canvas.getContext('2d'));
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  const seed = 1729;
  const sides = ['A','B'];
  const dialog = $('dialog');
  const time = $('#time');
  const storagePrefix = 'visual-labs.v1.';
  const sessions = new Map();
  let scene, state, metrics, playing = false, frame, start;
  let audible = false, solo = 'A';

  function warn() {
    all('.warning').forEach(p => p.hidden = false);
  }
  const sessionOnly = new Map();
  function read(key) {
    return sessionOnly.has(key) ? sessionOnly.get(key) : durable(key);
  }
  function durable(key) {
    try {
      return JSON.parse(localStorage.getItem(storagePrefix + key));
    } catch {
      warn();
      return undefined;
    }
  }
  function store(key, value) {
    try {
      if (value === null) localStorage.removeItem(storagePrefix + key);
      else localStorage.setItem(storagePrefix + key, JSON.stringify(value));
      sessionOnly.delete(key);
    } catch {
      sessionOnly.set(key,value);
      warn();
    }
  }

  function freshState() {
    const saved = read(scene.id);
    const profiles = scene.presets.map(({values}, i) => {
      const profile = {...values};
      for (const {key,min,max,step} of scene.controls) {
        const n = saved?.[sides[i]]?.[key];
        if (Number.isFinite(n) && n >= min && n <= max &&
            Math.abs((n-min)/step - Math.round((n-min)/step)) < 1e-6) profile[key] = n;
      }
      return profile;
    });
    const middle = scene.markers[Math.floor(scene.markers.length/2)];
    return {
      A: profiles[0], B: profiles[1], edit: saved?.edit === 'B' ? 'B' : 'A',
      overlay: typeof saved?.overlay === 'boolean' ? saved.overlay : ['movement','vfx'].includes(scene.id),
      t: reduced.matches ? middle?.t ?? scene.duration * .45 : 0,
      resume: !reduced.matches
    };
  }
  function persist() {
    const {A,B,edit,overlay} = state;
    store(scene.id, {A,B,edit,overlay});
  }
  const number = n => String(Math.round(n*10000)/10000);
  const units = (n,unit) => number(n) + (unit ? ' ' + unit : '');
  const signed = (n,unit) => (n > 0 ? '+' : '') + units(n,unit);
  const seconds = n => n.toFixed(2) + ' s';
  function fill(range) {
    range.style.setProperty('--fill', (range.valueAsNumber-range.min)/(range.max-range.min)*100+'%');
  }
  function pressed(button, yes) {
    button.setAttribute('aria-pressed', String(yes));
  }

  // Use the same keys as web/guide.js and link only to existing rows.
  const slug = s => s.toLowerCase().replace(/['’]/g,'').replace(/[^a-z0-9]+/g,' ').trim().replaceAll(' ','-');
  const glossary = new Map();
  if (typeof guideData !== 'undefined') {
    for (const kind of ['names','mechanics']) {
      for (const {term,id} of guideData[kind]) {
        const key = kind + '/' + (id || slug(term));
        const row = {term,key};
        glossary.set(key,row);
        glossary.set(slug(term),row);
        if (id) glossary.set(id,row);
      }
    }
  }
  function guideLinks() {
    const links = scene.terms.map(term => {
      const row = glossary.get(term) || glossary.get(slug(term));
      if (!row) return element('span',term);
      const link = element('a', row.term);
      link.href = '../index.html#' + row.key;
      return link;
    });
    $('#terms').replaceChildren(...links);
  }

  function audioUnavailable() {
    audible = false;
    $('#audioStatus').textContent = 'Audio unavailable. The visual comparison still works.';
    soundButton();
  }
  function audio(shouldPlay) {
    if (!audible) return;
    try {
      scene.sound(state.t,state[solo],shouldPlay)?.catch(audioUnavailable);
    } catch {
      audioUnavailable();
    }
  }
  function soundButton() {
    pressed($('#sound'),audible);
    $('#sound span').textContent = audible ? 'Mute sound' : 'Enable sound';
    all('[data-solo]').forEach(b => pressed(b,b.dataset.solo === solo));
  }
  function silence() {
    audio(false);
    audible = false;
    soundButton();
  }
  $('#sound').onclick = () => {
    if (audible) return silence();
    $('#audioStatus').textContent = '';
    audible = true;
    soundButton();
    // Start from the button gesture, including on a reduced-motion first load.
    if (playing) audio(true);
    else play();
  };
  all('[data-solo]').forEach(b => b.onclick = () => {
    audio(false);
    solo = b.dataset.solo;
    soundButton();
    if (playing) audio(true);
  });

  function readings() {
    const body = $('tbody');
    if (body.rows.length !== metrics.length) {
      body.replaceChildren(...metrics.map(() => {
        const tr = element('tr');
        const th = element('th');
        th.scope = 'row';
        tr.append(th,element('td'),element('td'),element('td'));
        return tr;
      }));
    }
    metrics.forEach(({label,A,B,delta,unit},i) => {
      const cells = body.rows[i].cells;
      [label,units(A,unit),units(B,unit),signed(delta,unit)].forEach((text,j) => {
        if (cells[j].textContent !== text) cells[j].textContent = text;
      });
    });
  }

  function draw() {
    const [a,b] = contexts.map((ctx,i) => {
      ctx.save();
      ctx.imageSmoothingEnabled = false;
      const result = scene.draw(ctx,state.t,state[sides[i]],state.overlay,seed);
      ctx.restore();
      return result;
    });
    metrics = a.map(({label,value,unit},i) => ({
      label,unit,A:value,B:b[i].value,delta:Number(number(b[i].value-value))
    }));
    readings();
    time.value = state.t;
    time.setAttribute('aria-valuetext',seconds(state.t));
    fill(time);
    $('#elapsed').textContent = seconds(state.t);
    if (playing) audio(true);
  }
  function tick(now) {
    state.t = Math.round(Math.max(0,now-start)) % Math.round(scene.duration*1000) / 1000;
    draw();
    frame = requestAnimationFrame(tick);
  }
  function playbackButton() {
    const label = playing ? 'Pause' : 'Play';
    const button = $('#play');
    button.replaceChildren(icon(label.toLowerCase()));
    button.title = label;
    button.setAttribute('aria-label',label);
    all('#markers button').forEach((b,i) => pressed(b,!playing && Math.abs(state.t-scene.markers[i].t)<.0001));
  }
  function pause() {
    cancelAnimationFrame(frame);
    playing = false;
    audio(false);
    playbackButton();
  }
  function play() {
    if (playing || document.hidden || dialog.open) return;
    if (state.t >= scene.duration) state.t = 0;
    playing = true;
    playbackButton();
    start = performance.now() - state.t*1000;
    draw();
    frame = requestAnimationFrame(tick);
  }
  function seek(t) {
    state.t = t;
    pause();
    draw();
  }
  $('#play').onclick = () => playing ? pause() : play();
  $('#replay').onclick = () => { seek(0); play(); };
  time.oninput = () => seek(time.valueAsNumber);
  time.onpointerdown = () => pause();
  time.onkeydown = event => {
    if (!['ArrowLeft','ArrowRight'].includes(event.key)) return;
    event.preventDefault();
    const step = event.key === 'ArrowLeft' ? -1 : 1;
    const t = (Math.round(state.t*100)+step)/100;
    seek(Math.max(0,Math.min(scene.duration,t)));
  };
  function timeline() {
    time.max = scene.duration;
    $('#duration').textContent = seconds(scene.duration);
    $('#ticks').replaceChildren();
    $('#markers').replaceChildren();
    for (const {t,label} of scene.markers) {
      const tick = element('i');
      tick.style.left = t/scene.duration*100+'%';
      $('#ticks').append(tick);
      const b = element('button',label);
      b.prepend(element('span',seconds(t)));
      b.onclick = () => seek(t);
      $('#markers').append(b);
    }
  }

  function profileName(side) {
    return scene.presets.find(({values}) =>
      scene.controls.every(({key}) => values[key] === state[side][key]))?.name || 'Custom';
  }
  function showTuning() {
    $('#desk').dataset.side = state.edit;
    all('[data-profile]').forEach(b => {
      const side = b.dataset.profile;
      pressed(b,side === state.edit);
      b.querySelector('span').textContent = profileName(side);
    });
    all('[data-edit]').forEach(b => pressed(b,b.dataset.edit === state.edit));
    all('#presets button').forEach(b => pressed(b,b.textContent === profileName(state.edit)));
    $('#reset span').textContent = 'Reset ' + state.edit;
    all('#controls input').forEach((range,i) => {
      const {key,unit} = scene.controls[i];
      const value = state[state.edit][key];
      const text = units(value,unit);
      range.value = value;
      range.setAttribute('aria-valuetext',text);
      range.closest('label').querySelector('.value').textContent = text;
      fill(range);
    });
  }
  function update(message='') {
    showTuning();
    draw();
    persist();
    $('#feedback').textContent = message;
  }
  function makeControls() {
    $('#presets').replaceChildren(...scene.presets.map(({name,values}) => {
      const b = element('button',name);
      b.onclick = () => {
        state[state.edit] = {...values};
        update('Applied ' + name + ' to ' + state.edit);
      };
      return b;
    }));
    $('#controls').replaceChildren(...scene.controls.map(({key,label,min,max,step}) => {
      const row = element('span',label);
      row.className = 'row';
      const value = element('span');
      value.className = 'value';
      value.setAttribute('aria-hidden','true');
      row.append(value);
      const range = element('input');
      Object.assign(range,{type:'range',min,max,step});
      range.oninput = () => {
        state[state.edit][key] = range.valueAsNumber;
        update();
      };
      const wrapper = element('label');
      wrapper.append(row,range);
      return wrapper;
    }));
    $('#overlay').checked = state.overlay;
    showTuning();
  }
  all('[data-edit],[data-profile]').forEach(b => b.onclick = () => {
    state.edit = b.dataset.edit || b.dataset.profile;
    showTuning();
    persist();
  });
  $('#duplicate').onclick = () => {
    state.B = {...state.A};
    state.edit = 'B';
    update('Copied A to B. Editing B.');
  };
  $('#reset').onclick = () => {
    state[state.edit] = {...scene.presets[sides.indexOf(state.edit)].values};
    update('Reset ' + state.edit);
  };
  $('#overlay').onchange = () => {
    state.overlay = $('#overlay').checked;
    draw();
    persist();
  };

  // Each lab and its notes have independent writes. Typing in an open dialog
  // must never publish a stale snapshot over another tab's newer comparison.
  const captures = new Map();
  const failedNotes = new Map();
  function noteConflict(id) {
    if (!failedNotes.has(id)) return false;
    const saved = durable('handoff.' + id + '.notes');
    const snapshot = durable('handoff.' + id);
    const before = failedNotes.get(id);
    return saved === undefined || snapshot === undefined || saved !== before.notes ||
      JSON.stringify(snapshot) !== before.snapshot;
  }
  function storeNotes(id,notes) {
    const key = 'handoff.' + id;
    // If saving or removing the comparison failed, leave the on-disk notes
    // with their original comparison too.
    const name = key + '.notes';
    const before = {notes:durable(name),snapshot:JSON.stringify(durable(key))};
    if (notes === null) failedNotes.delete(id);
    if (sessionOnly.has(key) || noteConflict(id)) sessionOnly.set(name,notes);
    else store(name,notes);
    if (sessionOnly.has(name) && notes !== null) {
      if (!failedNotes.has(id)) failedNotes.set(id,before);
    } else failedNotes.delete(id);
  }
  function refreshCaptures() {
    const legacy = read('handoff');
    for (const {id} of scenes) {
      let item = read('handoff.' + id);
      // Keep the last good copy on a read failure.
      if (item === undefined || (item === null && legacy === undefined)) continue;
      if (item === null && Array.isArray(legacy)) item = legacy.find(row => row?.id === id);
      if (noteConflict(id) && captures.has(id)) continue;
      if (!item) {
        if (!failedNotes.has(id)) captures.delete(id);
        continue;
      }
      if (item.id !== id || !Array.isArray(item.controls) || !Array.isArray(item.metrics) ||
          !item.profiles || !Array.isArray(item.terms) || !Number.isFinite(item.timeSeconds) ||
          !item.metrics.every(row => Number.isFinite(row?.delta)) ||
          ![...item.controls,...item.metrics].every(row => Number.isFinite(row?.A) && Number.isFinite(row.B))) continue;
      const notes = read('handoff.' + id + '.notes');
      const fallback = notes === undefined ? captures.get(id)?.notes ?? item.notes : item.notes;
      const text = typeof notes === 'string' ? notes : fallback;
      captures.set(id,{...item,notes:typeof text === 'string' ? text : ''});
    }
  }
  refreshCaptures();
  window.addEventListener('storage',event => {
    if (event.key !== null && !event.key.startsWith(storagePrefix + 'handoff')) return;
    refreshCaptures();
    if (dialog.open) showCaptures();
    else count();
  });
  function saveCapture() {
    const controls = scene.controls.map(({key,label,unit}) => ({
      key,label,unit,A:state.A[key],B:state.B[key]
    }));
    const item = {
      id:scene.id,title:scene.title,question:scene.question,seed,input:scene.input,
      timeSeconds:state.t,durationSeconds:scene.duration,overlay:state.overlay,
      profiles:{A:profileName('A'),B:profileName('B')},controls,metrics,
      terms:scene.terms,notes:captures.get(scene.id)?.notes || ''
    };
    // Embedded notes double as a fallback for legacy handoffs without a notes key.
    const key = 'handoff.' + scene.id;
    if (noteConflict(scene.id)) return;
    store(key,item);
    if (!sessionOnly.has(key) && failedNotes.has(scene.id)) {
      failedNotes.get(scene.id).snapshot = JSON.stringify(item);
    }
    // Retry an earlier failed note write once the snapshot can be persisted.
    if (!sessionOnly.has(key) && sessionOnly.has(key + '.notes')) storeNotes(scene.id,item.notes);
    captures.set(scene.id,item);
  }
  function markdown(item) {
    const lines = [
      '## ' + item.title + ' · ' + item.question, '',
      '- Input — ' + item.input,
      '- Seed — ' + item.seed,
      '- Time — ' + item.timeSeconds + ' s of ' + item.durationSeconds + ' s',
      '- Overlays — ' + (item.overlay ? 'on' : 'off'),
      '- A — ' + item.profiles.A,
      '- B — ' + item.profiles.B,
      '', '### Settings', '',
      '| Control | A | B |', '| --- | ---: | ---: |',
      ...item.controls.map(({label,A,B,unit}) =>
        '| ' + [label,units(A,unit),units(B,unit)].join(' | ') + ' |'),
      '', '### Measurements', '',
      '| Metric | A | B | Δ B − A |', '| --- | ---: | ---: | ---: |',
      ...item.metrics.map(({label,A,B,unit,delta}) =>
        '| ' + [label,units(A,unit),units(B,unit),signed(delta,unit)].join(' | ') + ' |'),
      '', 'Field guide terms — ' + item.terms.join(', ')
    ];
    if (item.notes) lines.push('', '### Notes', '', ...item.notes.split('\n').map(line => '    ' + line));
    return lines.join('\n');
  }
  function preview() {
    const items = [...captures.values()];
    $('#notice').textContent = '';
    $('#preview').value = $('#format').value === 'json' ?
      JSON.stringify({version:1,delta:'B - A',experiments:items},null,2) :
      '# Visual Labs handoff\n\n' + items.map(markdown).join('\n\n') + '\n';
  }
  function count() {
    $('#count').textContent = captures.size;
    const exists = captures.has(scene.id);
    $('#save').replaceChildren(icon(exists ? 'edit' : 'add'),exists ? 'Update handoff' : 'Save to handoff');
    $('#save').title = exists ? 'Replace this experiment in the handoff and keep its notes' : 'Save both profiles at this time';
  }
  function showCaptures() {
    count();
    $('#summary').textContent = captures.size ?
      'One comparison per lab. Updating replaces both profiles and measurements, keeping your notes.' :
      'Choose a lab and save a comparison to include both profiles and measurements.';
    $('#export').hidden = !captures.size;
    // Keep existing textareas mounted so a storage event doesn't interrupt typing.
    for (const section of all('#captures section')) {
      if (!captures.has(section.dataset.id)) section.remove();
    }
    for (const [id,item] of captures) {
      let section = $('#captures [data-id="' + id + '"]');
      if (!section) {
        section = captureSection(id,item.title);
        $('#captures').append(section);
      }
      section.querySelector('h3').textContent = item.title + ' · ' + seconds(item.timeSeconds);
      const [profiles,measurements] = section.querySelectorAll('p');
      profiles.textContent = 'A · ' + item.profiles.A + '  /  B · ' + item.profiles.B;
      const changes = item.metrics.map(({label,delta,unit}) => label + ' ' + signed(delta,unit));
      measurements.textContent = 'Δ B − A · ' + changes.join(' · ');
      const notes = section.querySelector('textarea');
      if (notes.value !== item.notes) notes.value = item.notes;
      const conflict = section.querySelector('.note-conflict');
      conflict.hidden = !noteConflict(id);
      if (!conflict.hidden) {
        const saved = durable('handoff.' + id + '.notes');
        conflict.querySelector('div').textContent = 'Another tab changed this handoff. Updates are paused. Saved note: ' +
          (saved ?? '(none available)');
      }
    }
    preview();
  }
  function captureSection(id,title) {
    const section = element('section');
    section.dataset.id = id;
    const row = element('div');
    row.className = 'row';
    const remove = element('button','Remove');
    remove.setAttribute('aria-label','Remove ' + title);
    remove.onclick = () => {
      captures.delete(id);
      // A tombstone also hides this lab in any older combined handoff.
      store('handoff.' + id,false);
      storeNotes(id,null);
      showCaptures();
      ($('#captures button') || $('#close')).focus();
    };
    row.append(element('h3'),remove);
    const label = element('label','Notes for ' + title);
    const notes = element('textarea');
    notes.rows = 2;
    notes.maxLength = 2000;
    notes.placeholder = 'What changed? What should stay the same?';
    notes.oninput = () => {
      captures.get(id).notes = notes.value;
      storeNotes(id,notes.value);
      preview();
    };
    label.append(notes);
    const conflict = element('div');
    conflict.className = 'note-conflict';
    const reload = element('button','Use saved version');
    const replace = element('button','Save my version');
    reload.onclick = () => {
      if (durable('handoff.' + id + '.notes') === undefined) return warn();
      failedNotes.delete(id);
      sessionOnly.delete('handoff.' + id + '.notes');
      sessionOnly.delete('handoff.' + id);
      refreshCaptures();
      showCaptures();
    };
    replace.onclick = () => {
      failedNotes.delete(id);
      store('handoff.' + id,captures.get(id));
      storeNotes(id,notes.value);
      showCaptures();
    };
    conflict.append(element('div'),reload,replace);
    section.append(row,element('p'),element('p'),label,conflict);
    return section;
  }
  function openHandoff(save) {
    pause();
    silence();
    refreshCaptures();
    if (save) saveCapture();
    showCaptures();
    dialog.showModal();
    dialog.scrollTop = 0;
    if (save) $('#captures [data-id="' + scene.id + '"]').scrollIntoView({block:'nearest'});
  }
  $('#saved').onclick = () => openHandoff(false);
  $('#save').onclick = () => openHandoff(true);
  $('#close').onclick = () => dialog.close();
  $('#format').onchange = preview;
  $('#copy').onclick = async () => {
    try {
      await navigator.clipboard.writeText($('#preview').value);
      $('#notice').textContent = 'Copied handoff.';
    } catch {
      $('#notice').textContent = 'Clipboard unavailable. Copy the selected preview with Ctrl+C, ⌘C or the selection menu.';
      $('#preview').focus();
      $('#preview').select();
    }
  };
  $('#download').onclick = () => {
    const format = $('#format').value;
    const type = format === 'json' ? 'application/json' : 'text/markdown';
    const link = element('a');
    link.href = URL.createObjectURL(new Blob([$('#preview').value],{type:type+';charset=utf-8'}));
    link.download = 'visual-labs-handoff.' + format;
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href),1000);
  };

  const nav = $('#experiments');
  const tabs = scenes.map(({id,title}) => {
    const link = element('a',title);
    link.prepend(icon(id));
    link.href = '#' + id;
    nav.append(link);
    return link;
  });
  function selectLab() {
    const next = scenes.find(s => s.id === location.hash.slice(1)) || scenes[0];
    if (scene === next) return;
    if (scene) {
      state.resume = playing;
      pause();
      silence();
    }
    scene = next;
    state = sessions.get(scene.id) || freshState();
    sessions.set(scene.id,state);
    const index = scenes.indexOf(scene);
    tabs.forEach(tab => tab.removeAttribute('aria-current'));
    tabs[index].setAttribute('aria-current','location');
    $('#title').textContent = scene.title;
    $('#index').textContent = String(index+1).padStart(2,'0') + ' / ' + String(scenes.length).padStart(2,'0');
    $('#question').textContent = scene.question;
    $('#prompt').textContent = scene.prompt;
    $('#input').textContent = scene.input;
    $('#audioControls').hidden = !scene.sound;
    $('#audioStatus').textContent = '';
    solo = 'A';
    soundButton();
    guideLinks();
    makeControls();
    timeline();
    count();
    playbackButton();
    draw();
    persist();
    $('#desk').hidden = false;
    $('#error').hidden = true;
    const active = tabs[index].getBoundingClientRect();
    const strip = nav.getBoundingClientRect();
    nav.scrollLeft += active.left - strip.left - (strip.width-active.width)/2;
    document.title = scene.title + ' · Visual Labs · Game Dev Translator';
    if (state.resume && !reduced.matches) play();
  }
  nav.onkeydown = event => {
    const step = {ArrowRight:1,ArrowLeft:-1}[event.key];
    if (!step) return;
    event.preventDefault();
    const next = tabs[(tabs.indexOf(event.target)+step+tabs.length)%tabs.length];
    next.focus();
    next.click();
  };
  function suspend() {
    pause();
    silence();
  }
  document.addEventListener('visibilitychange',() => { if (document.hidden) suspend(); });
  window.addEventListener('pagehide',suspend);
  reduced.addEventListener('change',() => { if (reduced.matches) suspend(); });
  window.addEventListener('hashchange',selectLab);
  selectLab();
})();
