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
  const stage = window.LabStage;
  if (!stage || !window.LabScenes?.length) {
    $('#saved').disabled = true;
    return;
  }
  const scenes = window.LabScenes.map(row => row.createSide ? row : stage.adapt(row));
  // A lesson starts with the original presets, separate from the user's
  // tuning. Expanding the desk keeps this comparison and any edits in place.
  const guided = new URLSearchParams(location.search).get('focus') === '1';
  const moreTools = $('#moreTools');
  if (guided) {
    moreTools.hidden = false;
    document.body.classList.add('focused');
    $('#tryControls').onclick = () => {
      moreTools.click();
      $('#inspector').open = true;
      $('#presetLabel').focus();
    };
    moreTools.onclick = () => {
      const simple = document.body.classList.toggle('focused');
      moreTools.textContent = simple ? 'Show full controls' : 'Back to comparison';
      moreTools.setAttribute('aria-expanded', String(!simple));
      $('#prompt').textContent = simple && guidance() ? guidance().why : scene.prompt;
    };
  }
  function guidance() {
    return typeof guideData !== 'undefined' && guideData.lessons?.find(row => row.id === scene.id);
  }
  const canvases = all('.views canvas');
  const buffers = canvases.map(() => document.createElement('canvas'));
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  const narrow = matchMedia('(width < 680px)');
  const plot = element('div');
  plot.id = 'inputPlot';
  plot.hidden = true;
  $('.views').after(plot);
  const lowerGrid = element('button','Start fresh at 256 × 144');
  lowerGrid.hidden = true;
  $('#cadence').after(lowerGrid);
  const seed = 1729;
  const sides = ['A','B'];
  const dialog = $('#handoffDialog');
  const picker = $('#picker');
  const time = $('#time');
  const storagePrefix = 'visual-labs.v1.';
  const sessions = new Map();
  let scene, state, metrics, playing = false, frame;
  let audible = false, solo = 'A';
  let instances = [], pair, generation = 0, pending, forcedCPU = false, restoring;
  let reducedBlit = false, stride = 1, speed = 0, cadence = 0;
  const spatial = () => scene.renderer === 'G';
  const clock = () => state.tick / 60;
  const grid = () => [state.width,state.width*9/16];
  const camera = () => state.lens ? {fov:state.lens} : {};
  const isValid = (n,{min,max,step}) => Number.isFinite(n) && n >= min && n <= max &&
    Math.abs((n-min)/step - Math.round((n-min)/step)) < 1e-6;

  function warn() {
    all('.warning').forEach(p => p.hidden = false);
  }
  const sessionOnly = new Map();
  window.labDirty = () => [...sessionOnly.keys()].some(key => key.startsWith('handoff.'));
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

  function freshState(saved = read(scene.id)) {
    const defaults = {
      edit:scene.pack ? 'B' : 'A',view:'B',chosen:'B',parameter:0,overlay:['movement','vfx'].includes(scene.id),
      tick:scene.pack ? scene.diagnosticTick : scene.markers[Math.floor(scene.markers.length/2)]?.tick ?? scene.diagnosticTick,
      speed:'1',loop:true,stack:false,
      width:384, calibration:/^(light-(0[6-9]|1[012])|surface-0[56])$/.test(scene.id), lens:0
    };
    for (const [i,side] of sides.entries()) {
      defaults[side] = {...scene.presets[i].values};
      for (const c of scene.controls) {
        const n = saved?.[side]?.[c.key];
        if (isValid(n,c)) defaults[side][c.key] = n;
      }
    }
    for (const key of ['edit','view','chosen']) if (sides.includes(saved?.[key])) defaults[key] = saved[key];
    for (const key of ['overlay','loop','stack']) if (typeof saved?.[key] === 'boolean') defaults[key] = saved[key];
    if (['.25','.5','1','2'].includes(saved?.speed)) defaults.speed = saved.speed;
    if (Number.isInteger(saved?.tick) && saved.tick >= 0 && saved.tick <= scene.durationTicks) defaults.tick = saved.tick;
    if (Number.isInteger(saved?.parameter) && scene.controls[saved.parameter]) defaults.parameter = saved.parameter;
    if (saved?.width === 256 || saved?.grid?.[0] === 256) defaults.width = 256;
    if (spatial()) {
      if (typeof saved?.calibration === 'boolean') defaults.calibration = saved.calibration;
      const lens = saved?.lens ?? saved?.camera?.fov;
      if ([32,44].includes(lens)) defaults.lens = lens;
    }
    return defaults;
  }
  function persist() {
    if (!guided) store(scene.id,{...state,schema:2,revision:scene.revision});
  }
  const number = n => String(Number(n.toFixed(8)));
  const units = (n,unit,precision = 8) => n == null ? 'Unavailable' :
    number(Number(n.toFixed(precision))) + (unit ? ' ' + unit : '');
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
      scene.sound(clock(),state[solo],shouldPlay)?.catch(audioUnavailable);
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

  function describe(row) {
    const {label,A,B,delta,unit,precision} = row;
    const effect = delta == null ? 'cannot compare' : delta === 0 ? 'equal' : delta > 0 ? 'B is higher' : 'B is lower';
    return label + ' · A ' + units(A,unit,precision) + ' · B ' + units(B,unit,precision) +
      ' · B − A ' + signed(delta,unit) + ' (' + effect + ')';
  }

  function renderTable() {
    const body = $('.readings tbody');
    if (body.rows.length !== metrics.length) {
      body.replaceChildren(...metrics.map(() => {
        const tr = element('tr');
        const th = element('th');
        th.scope = 'row';
        tr.append(th,element('td'),element('td'),element('td'));
        return tr;
      }));
    }
    metrics.forEach(({label,A,B,delta,unit,provenance,precision},i) => {
      const cells = body.rows[i].cells;
      [label + ' · ' + provenance,units(A,unit,precision),units(B,unit,precision),signed(delta,unit)].forEach((text,j) => {
        if (cells[j].textContent !== text) cells[j].textContent = text;
      });
    });
    $('#difference').textContent = describe(metrics[0]);
  }
  function compareMetrics(a,b) {
    return a.map(({label,value,unit,precision,provenance},i) => {
      const other = b[i];
      if (other.label !== label || other.unit !== unit) throw Error('Mismatched metric');
      const places = Math.max(precision,other.precision);
      const delta = value == null || other.value == null || provenance !== other.provenance ?
        null : Number((other.value-value).toFixed(places));
      return {label,unit,A:value,B:other.value,delta,precision:places,
        provenance:provenance === other.provenance ? provenance : provenance + ' / ' + other.provenance};
    });
  }
  function fallbackSamples() {
    $('#play').disabled = $('#replay').disabled = true;
    $('.stage').setAttribute('aria-busy','false');
    plot.hidden = false;
    $('#recovery').hidden = false;
    let outputs;
    if (scene.sampleSignal) {
      try {
        outputs = compareMetrics(...sides.map(side => scene.sampleSignal(state[side],state.tick,seed,grid())));
      } catch {
        // A failed signal calculation must not leave a previous pair on screen.
      }
    }
    $('#measurements').textContent = outputs ? 'CPU output samples' : 'CPU input samples';
    $('#recovery span').textContent = 'Canvas 2D unavailable. ' + (outputs ?
      'Showing simulated signals. Rendered pixels unavailable.' :
      'Showing inputs only. ' + (spatial() ? 'GPU effects and output measurements unavailable.' : 'Pixel and signal outputs unavailable.'));
    metrics = outputs || scene.controls.map(({key,label,unit}) => ({
      label,unit,A:state.A[key],B:state.B[key],delta:Number((state.B[key]-state.A[key]).toFixed(8)),
      precision:8,provenance:'input'
    }));
    renderTable();
    const rows = outputs || [metrics[state.parameter]];
    plot.replaceChildren(element('strong','Tick ' + state.tick));
    for (const row of rows) {
      const plotted = value => value == null ? null : Number(value.toFixed(row.precision));
      const {min,max} = outputs ? {min:0,max:Math.max(plotted(row.A),plotted(row.B)) || 1} : scene.controls[state.parameter];
      plot.append(element('div',row.label + ' · ' + units(min,row.unit) + ' to ' + units(max,row.unit,row.precision)));
      for (const side of sides) {
        const value = units(row[side],row.unit,row.precision);
        const label = element('label',side + ' ' + value);
        if (row[side] != null) {
          const meter = element('meter');
          meter.min = min;
          meter.max = max;
          meter.value = plotted(row[side]);
          meter.setAttribute('aria-label',side + ' ' + row.label);
          meter.setAttribute('aria-valuetext',value);
          label.append(meter);
        }
        plot.append(label);
      }
    }
    $('#effects').textContent = rows.map(describe).join('. ');
    $('#feedback').textContent = $('#recovery span').textContent + ' Tick ' + state.tick + '. ' + $('#effects').textContent;
    timelinePosition();
    persist();
  }
  function readings() {
    renderTable();
    const summaries = pair.map(({description},i) => sides[i] + ' · ' + profileName(sides[i]) +
      (description && description !== scene.question ? ' — ' + description : ''));
    $('#effects').textContent = summaries.join('  /  ').replace(/\.$/,'') + '. ' + metrics.map(describe).join('. ');
    $('#lock').textContent = 'Seed ' + seed + ' · 60 Hz · Grid ' + grid().join(' × ') +
      ' · ' + pair.map(({renderer,source,samples},i) => sides[i] + ' ' + renderer + ' ' +
        source.join(' × ') + ' · ' + samples + (samples === 1 ? ' sample' : ' samples')).join(' / ');
    if (!playing) {
      $('#feedback').textContent = $('#viewStatus').textContent + '. ' + seconds(clock()) + '. ' + $('#effects').textContent;
      persist();
    }
  }
  function timelinePosition() {
    time.value = clock();
    time.setAttribute('aria-valuetext',seconds(clock()) + ', tick ' + state.tick);
    fill(time);
    $('#elapsed').textContent = seconds(clock());
    all('#markers button').forEach((b,i) => pressed(b,!playing && state.tick === scene.markers[i].tick));
  }

  // Neither visible canvas is touched until both independent histories have caught up.
  function commit(results) {
    if (results.some(r => r.tick !== state.tick || r.revision !== scene.revision ||
        r.renderer !== results[0].renderer || r.grid.join() !== grid().join())) {
      throw Error('Mismatched comparison');
    }
    const [a,b] = results;
    metrics = compareMetrics(a.metrics,b.metrics);
    const width = reducedBlit && playing ? Math.min(256,state.width) : state.width;
    canvases.forEach((canvas,i) => {
      if (canvas.width !== width) {
        canvas.width = width;
        canvas.height = width*9/16;
      }
      const ctx = canvas.getContext('2d');
      ctx.clearRect(0,0,canvas.width,canvas.height);
      ctx.drawImage(buffers[i],0,0,canvas.width,canvas.height);
      canvas.hidden = false;
    });
    if (playing && pair && pair[0].tick !== state.tick) {
      samples++;
      advance += state.tick === 0 ? 1 : state.tick-pair[0].tick;
    }
    pair = results;
    $('#save').disabled = false;
    $('#seekStatus').hidden = true;
    $('.stage').setAttribute('aria-busy','false');
    $('#recovery').hidden = !a.fallback;
    if (a.fallback) $('#recovery span').textContent = 'CPU diagram · WebGL unavailable. Pixel effects may be missing. Differences require both readings.';
    readings();
    timelinePosition();
    if (restoring) {
      const saved = restoring;
      restoring = null;
      if (saved.revision !== scene.revision || String(saved.grid) !== String(grid()) ||
          saved.seed !== seed || saved.step !== 1/60 || saved.calibration !== state.calibration ||
          sides.some((side,i) => {
            const old = saved.sources?.[side], current = results[i];
            return old?.renderer !== current.renderer || old?.fallback !== current.fallback ||
              old?.samples !== current.samples || String(old?.source) !== String(current.source);
          })) {
        explain('Saved quality or revision differs or is unknown. This is a fresh run of both sides. The original capture stays separate.','#quality');
      }
    }
    if (playing) audio(true);
  }

  function cancelWork() {
    ++generation;
    clearTimeout(pending);
    pending = undefined;
  }
  function draw() {
    cancelWork();
    if (!plot.hidden) return fallbackSamples();
    const token = generation, to = state.tick;
    $('#save').disabled = true;
    function seekPair() {
      if (token !== generation) return;
      pending = undefined;
      try {
        // Spend at most one short burst per task, yielding even on a fast device.
        const deadline = performance.now()+6;
        let ready;
        for (let i = 0; i < 12; i++) {
          ready = instances.map(instance => instance.seek(to,scene.temporal ? 1 : 4));
          if (!ready.includes(false) || performance.now() >= deadline) break;
        }
        if (ready.includes(false)) {
          $('#seekStatus').hidden = false;
          $('.stage').setAttribute('aria-busy','true');
          pending = setTimeout(seekPair,0);
          return;
        }
        const results = instances.map((instance,i) => instance.render(buffers[i],state.overlay));
        if (token === generation) commit(results);
      } catch {
        if (token === generation) recover();
      }
    }
    seekPair();
  }
  function dispose() {
    cancelWork();
    plot.hidden = lowerGrid.hidden = true;
    $('#measurements').textContent = 'Measurements';
    $('#play').disabled = $('#replay').disabled = false;
    instances.forEach(instance => instance.dispose());
    instances = [];
    pair = null;
    metrics = null;
    $('#save').disabled = true;
    $('#seekStatus').hidden = true;
    $('.readings tbody').replaceChildren();
    for (const id of ['difference','effects','lock','cadence']) $('#' + id).textContent = '';
    canvases.forEach(canvas => canvas.hidden = true);
  }
  function rebuild() {
    dispose();
    const [width,height] = grid();
    reducedBlit = false;
    stride = 1;
    speed = cadence = 0;
    try {
      if (canvases.some(canvas => !canvas.getContext('2d'))) return fallbackSamples();
      sides.forEach((side,i) => {
        buffers[i].width = width;
        buffers[i].height = height;
        const instance = scene.createSide(side,{},{width,height,cpu:forcedCPU,calibration:state.calibration});
        instances.push(instance);
        instance.reset(state[side],seed,camera());
      });
      draw();
    } catch {
      recover();
    }
  }
  function recover() {
    pause();
    if (spatial() && !forcedCPU) {
      forcedCPU = true;
      rebuild();
      return;
    }
    dispose();
    fallbackSamples();
  }
  window.addEventListener('labstagecontextlost',() => {
    if (spatial()) {
      pause();
      forcedCPU = true;
      rebuild();
    }
  });
  $('#retry').onclick = () => {
    pause();
    forcedCPU = spatial() && !stage.retry();
    rebuild();
  };

  let lastTime, debt, samples, advance, windowStart, lateSince;
  function tick(now) {
    if (!playing) return;
    const rate = Number(state.speed);
    const elapsed = now - lastTime;
    lastTime = now;
    debt = Math.min(8,debt + elapsed*rate*.06);
    if (!pending && debt >= stride) {
      const n = Math.min(6,Math.floor(debt));
      debt -= n;
      // Every stateful instance replays all intervening ticks in seek().
      if (state.tick === scene.durationTicks) {
        if (!state.loop) return pause();
        state.tick = 0;
      } else state.tick = Math.min(scene.durationTicks,state.tick+n);
      draw();
      if (!playing) return;
    }
    const interval = now-windowStart;
    if (interval >= 1000) {
      speed = advance*1000/(60*interval);
      cadence = samples*1000/interval;
      const target = (narrow.matches ? 30 : 60)*Math.min(rate,1)/stride;
      if (cadence < target*.85 || speed < rate*.85) {
        lateSince ??= windowStart;
        if (now-lateSince >= 2000) {
          if (!reducedBlit) reducedBlit = true;
          else if (stride < 3) stride++;
          else {
            pause();
            lowerGrid.hidden = state.width === 256;
            const message = 'Playback paused at ' + speed.toFixed(2) + '× actual. Step through the comparison' +
              (lowerGrid.hidden ? ' at the smallest grid.' : ' or start a fresh run at 256 × 144.');
            $('#cadence').textContent = $('#feedback').textContent = message;
            return;
          }
          lateSince = now;
        }
      } else lateSince = undefined;
      $('#cadence').textContent = cadence.toFixed(1) + ' pairs/s · ' + speed.toFixed(2) + '× actual' +
        (reducedBlit ? ' · Reduced display size. Pause to step or choose a smaller measurement grid.' : '');
      samples = advance = 0;
      windowStart = now;
    }
    frame = requestAnimationFrame(tick);
  }
  function playbackButton() {
    const label = playing ? 'Pause' : 'Play';
    const button = $('#play');
    button.replaceChildren(icon(label.toLowerCase()));
    button.title = label;
    button.setAttribute('aria-label',label);
    timelinePosition();
  }
  function pause() {
    cancelAnimationFrame(frame);
    const wasPlaying = playing;
    playing = false;
    audio(false);
    playbackButton();
    if (wasPlaying && !pending && pair?.[0].tick === state.tick) {
      if (reducedBlit) commit(pair);
      else readings();
    }
  }
  function play() {
    if (playing || document.hidden || dialog.open || picker.open || !instances.length) return;
    lowerGrid.hidden = true;
    $('#cadence').textContent = '';
    if (state.tick >= scene.durationTicks) seek(0);
    playing = true;
    playbackButton();
    lastTime = windowStart = performance.now();
    debt = samples = advance = 0;
    lateSince = undefined;
    draw();
    if (playing) frame = requestAnimationFrame(tick);
  }
  function seek(tick) {
    pause();
    if (!instances.length && plot.hidden) return;
    state.tick = Math.max(0,Math.min(scene.durationTicks,tick));
    timelinePosition();
    draw();
  }
  $('#play').onclick = () => playing ? pause() : play();
  $('#replay').onclick = () => { seek(0); play(); };
  $('#cancel').onclick = () => seek(pair?.[0].tick ?? 0);
  $('#backStep').onclick = () => seek(state.tick-1);
  $('#step').onclick = () => seek(state.tick+1);
  time.oninput = () => seek(Math.round(time.valueAsNumber*60));
  time.onpointerdown = () => pause();
  time.onkeydown = event => {
    if (!['ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(event.key)) return;
    event.preventDefault();
    seek(state.tick + (['ArrowLeft','ArrowDown'].includes(event.key) ? -1 : 1));
  };
  function timeline() {
    time.max = scene.duration;
    $('#duration').textContent = seconds(scene.duration);
    $('#ticks').replaceChildren();
    $('#markers').replaceChildren();
    for (const {tick,label} of scene.markers) {
      const mark = element('i');
      mark.style.left = tick/scene.durationTicks*100+'%';
      $('#ticks').append(mark);
      const b = element('button',label);
      b.prepend(element('span',seconds(tick/60)));
      b.onclick = () => seek(tick);
      $('#markers').append(b);
    }
  }
  function profileName(side) {
    return scene.presets.find(({values}) =>
      scene.controls.every(({key}) => values[key] === state[side][key]))?.name || 'Custom';
  }
  function showTuning() {
    const desk = $('#desk');
    desk.dataset.side = state.edit;
    desk.dataset.view = state.view;
    desk.classList.toggle('stacked',$('#stack').checked);
    for (const b of all('[data-profile]')) {
      const side = b.dataset.profile;
      pressed(b,narrow.matches ? side === state.view : side === state.edit);
      b.querySelector('span').textContent = profileName(side);
      b.title = (narrow.matches ? 'View ' : 'Edit ') + side;
      b.setAttribute('aria-label',b.title + ', ' + profileName(side));
    }
    all('[data-edit]').forEach(b => pressed(b,b.dataset.edit === state.edit));
    all('#presets button').forEach(b => pressed(b,b.textContent === profileName(state.edit)));
    $('#reset span').textContent = 'Reset ' + state.edit;
    all('#controls input[type=range]').forEach((range,i) => {
      const {key,label,unit} = scene.controls[i];
      const value = state[state.edit][key];
      range.value = value;
      range.setAttribute('aria-label',label + ', edit ' + state.edit);
      range.setAttribute('aria-valuetext',units(value,unit));
      range.closest('label').querySelector('.value').textContent = units(value,unit);
      fill(range);
    });
    for (const field of all('#controls input[type=number]')) {
      field.value = state[field.dataset.side][field.dataset.key];
    }
    const c = scene.controls[state.parameter];
    $('#parameter').selectedIndex = state.parameter;
    const field = $('#quick');
    field.min = c.min;
    field.max = c.max;
    field.step = c.step;
    field.value = state[state.edit][c.key];
    field.setAttribute('aria-label',c.label + ' ' + state.edit + ' ' + c.unit);
    $('#quickUnit').textContent = c.unit;
    $('#viewStatus').textContent = 'Viewing ' + (narrow.matches && !$('#stack').checked ? state.view : 'A and B') +
      ' · Editing ' + state.edit;
    $('#chosen').value = state.chosen;
    $('#overlay').checked = state.overlay;
    $('#grid').value = state.width;
    $('#lens').value = state.lens;
    $('#calibration').checked = state.calibration;
    for (const control of [$('#calibration').parentElement,$('#lens').parentElement,$('#resetCamera')]) control.hidden = !spatial();
  }
  function update(changed = []) {
    pause();
    showTuning();
    if (!plot.hidden) return fallbackSamples();
    if (instances.length) {
      for (const side of changed) instances[sides.indexOf(side)].reset(state[side],seed,camera());
      draw();
    }
  }
  function changeNumber(field,i,side) {
    const c = scene.controls[i];
    const value = field.valueAsNumber;
    if (!isValid(value,c)) {
      showTuning();
      $('#feedback').textContent = 'Use ' + c.min + ' to ' + c.max + ' in steps of ' + c.step;
      return;
    }
    state.edit = side;
    state.parameter = i;
    state[side][c.key] = value;
    update([side]);
  }
  function makeControls() {
    $('#presets').replaceChildren(...scene.presets.map(({name,values}) => {
      const b = element('button',name);
      b.onclick = () => {
        state[state.edit] = {...values};
        update([state.edit]);
      };
      return b;
    }));
    $('#parameter').replaceChildren(...scene.controls.map(c => element('option',c.label)));
    $('#controls').replaceChildren(...scene.controls.map(({key,label,min,max,step,unit},i) => {
      const row = element('span',label);
      row.className = 'row';
      const value = element('span');
      value.className = 'value';
      value.setAttribute('aria-hidden','true');
      row.append(value);
      const range = element('input');
      Object.assign(range,{type:'range',min,max,step});
      range.oninput = () => changeNumber(range,i,state.edit);
      const wrapper = element('label');
      wrapper.append(row,range);
      const group = element('div');
      group.append(wrapper);
      const fields = element('div');
      fields.className = 'numbers';
      for (const side of sides) {
        const field = element('input');
        Object.assign(field,{type:'number',min,max,step});
        Object.assign(field.dataset,{side,key});
        field.setAttribute('aria-label',side + ' ' + label + ' ' + unit);
        field.onchange = () => changeNumber(field,i,side);
        const caption = element('label',side);
        caption.append(field);
        fields.append(caption);
      }
      group.append(fields);
      return group;
    }));
    showTuning();
  }
  function selectSide() {
    showTuning();
    if (!plot.hidden) return fallbackSamples();
    if (!playing && pair && !pending) readings();
  }
  all('[data-edit],[data-profile]').forEach(b => b.onclick = () => {
    if (b.dataset.profile && narrow.matches) state.view = b.dataset.profile;
    else state.edit = b.dataset.edit || b.dataset.profile;
    selectSide();
  });
  narrow.addEventListener('change',selectSide);
  $('#speed').onchange = $('#loop').onchange = $('#stack').onchange = () => {
    state.speed = $('#speed').value;
    state.loop = $('#loop').checked;
    state.stack = $('#stack').checked;
    persist();
    selectSide();
  };
  $('#viewEdit').onclick = () => {
    state.view = state.edit;
    state.stack = $('#stack').checked = false;
    persist();
    selectSide();
  };
  $('#chosen').onchange = () => {
    state.chosen = $('#chosen').value;
    selectSide();
  };
  $('#parameter').onchange = () => {
    state.parameter = $('#parameter').selectedIndex;
    selectSide();
  };
  $('#quick').onchange = () => changeNumber($('#quick'),state.parameter,state.edit);
  for (const id of ['less','more']) $('#' + id).onclick = () => {
    const field = $('#quick');
    if (id === 'more') field.stepUp();
    else field.stepDown();
    field.onchange();
  };
  $('#duplicate').onclick = () => {
    state.B = {...state.A};
    state.edit = 'B';
    update(['B']);
  };
  $('#swap').onclick = () => {
    pause();
    [state.A,state.B] = [state.B,state.A];
    instances.reverse();
    update();
  };
  $('#reset').onclick = () => {
    state[state.edit] = {...scene.presets[sides.indexOf(state.edit)].values};
    update([state.edit]);
  };
  $('#overlay').onchange = () => {
    state.overlay = $('#overlay').checked;
    update();
  };
  function changeLock() {
    pause();
    state.width = Number($('#grid').value);
    state.lens = Number($('#lens').value);
    state.calibration = $('#calibration').checked;
    rebuild();
  }
  $('#resetCamera').onclick = () => {
    $('#lens').value = 0;
    changeLock();
  };
  for (const id of ['grid','calibration','lens']) $('#' + id).onchange = changeLock;
  lowerGrid.onclick = () => {
    $('#grid').value = '256';
    changeLock();
    $('#play').focus();
  };

  // Each lab and its notes have independent writes. Typing in an open dialog
  // must never publish a stale snapshot over another tab's newer comparison.
  const captures = new Map();
  window.labEvidence = () => structuredClone([...captures.values()]);
  const failedNotes = new Map();
  function noteConflict(id) {
    if (!failedNotes.has(id)) return false;
    const saved = durable('handoff.' + id + '.notes');
    const snapshot = durable('handoff.' + id);
    const before = failedNotes.get(id);
    // Unknown storage state permits local edits only. Never infer a competing write.
    if (saved === undefined || snapshot === undefined) return null;
    return saved !== (before.notes ?? null) || JSON.stringify(snapshot) !== (before.snapshot ?? 'null');
  }
  function storeNotes(id,notes) {
    const key = 'handoff.' + id;
    // If saving or removing the comparison failed, leave the on-disk notes
    // with their original comparison too.
    const name = key + '.notes';
    const before = {notes:durable(name),snapshot:JSON.stringify(durable(key))};
    if (notes === null) failedNotes.delete(id);
    if (sessionOnly.has(key) || noteConflict(id) !== false) sessionOnly.set(name,notes);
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
          !item.metrics.every(row => row && [row.A,row.B,row.delta].every(n => n === null || Number.isFinite(n))) ||
          !item.controls.every(row => Number.isFinite(row?.A) && Number.isFinite(row.B))) continue;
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
    const sources = Object.fromEntries(pair.map(({source,samples,renderer,fallback},i) =>
      [sides[i],{source,samples,renderer,fallback}]));
    const item = {
      schema:2,revision:scene.revision,chosen:state.chosen,tick:state.tick,step:1/60,
      A:{...state.A},B:{...state.B},camera:camera(),calibration:state.calibration,
      exposure:scene.id === 'light-15' ? 'adaptation' : 'scene default',
      grid:grid(),sources,display:{size:[canvases[0].width,canvases[0].height],cadence,speed},
      limits:scene.limits ?? $('#limits').textContent,
      id:scene.id,title:scene.title,question:scene.question,seed,input:scene.input,
      timeSeconds:clock(),durationSeconds:scene.duration,overlay:state.overlay,
      profiles:{A:profileName('A'),B:profileName('B')},controls,metrics,
      terms:scene.terms,notes:captures.get(scene.id)?.notes || ''
    };
    // Embedded notes double as a fallback for legacy handoffs without a notes key.
    const key = 'handoff.' + scene.id;
    const conflict = noteConflict(scene.id);
    if (conflict) return;
    if (conflict === null) sessionOnly.set(key,item);
    else store(key,item);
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
      '- Experiment — ' + item.id + ' · Revision ' + (item.revision ?? 'unknown'),
      '- Keep — ' + (item.chosen ?? 'unspecified'),
      '- Input — ' + item.input,
      '- Seed — ' + item.seed,
      '- Time — ' + item.timeSeconds + ' s of ' + item.durationSeconds + ' s',
      '- Tick — ' + (item.tick ?? 'unknown') + (item.step === 1/60 ? ' at 60 Hz' : ''),
      '- Overlays — ' + (item.overlay ? 'on' : 'off'),
      '- Grid — ' + (item.grid?.join(' × ') ?? 'unknown'),
      '- Lens — ' + (item.camera?.fov ? item.camera.fov + '°' : 'scene default') +
        ' · Calibration ' + (item.calibration ?? 'unknown') + ' · Exposure ' + (item.exposure ?? 'unknown'),
      ...sides.map(side => {
        const path = item.sources?.[side];
        return '- ' + side + ' renderer — ' + (path ? path.renderer + (path.fallback ? ' (fallback)' : '') +
          ' · ' + path.source.join(' × ') + ' · ' + path.samples + ' samples' : 'unknown');
      }),
      '- A — ' + item.profiles.A,
      '- B — ' + item.profiles.B,
      '', '### Settings', '',
      '| Control | A | B |', '| --- | ---: | ---: |',
      ...item.controls.map(({label,A,B,unit}) =>
        '| ' + [label,units(A,unit),units(B,unit)].join(' | ') + ' |'),
      '', '### Measurements', '',
      '| Metric | A | B | Δ B − A |', '| --- | ---: | ---: | ---: |',
      ...item.metrics.map(({label,A,B,unit,delta,precision,provenance}) =>
        '| ' + [label + ' · ' + (provenance ?? 'unknown'),units(A,unit,precision),units(B,unit,precision),signed(delta,unit)].join(' | ') + ' |'),
      '', 'Limits — ' + (item.limits ?? 'unknown'),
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
    const restore = element('button','Restore');
    restore.onclick = () => {
      dialog.close();
      window.restoreLab(id,captures.get(id));
      $('#question').focus();
    };
    row.append(element('h3'),restore,remove);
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
    if (save && (!pair || pending)) return;
    refreshCaptures();
    if (save) saveCapture();
    showCaptures();
    dialog.showModal();
    dialog.scrollTop = 0;
    if (save) $('#captures [data-id="' + scene.id + '"]')?.scrollIntoView({block:'nearest'});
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
  const tabs = scenes.filter(row => !row.pack).map(({id,title}) => {
    const link = element('a',title);
    link.prepend(icon(id));
    link.href = '#' + id;
    nav.append(link);
    return link;
  });
  const packNames = ['all','core','light','surface','terrain','dynamics','motion','image'];
  const pageSize = 12;
  let filter = 'all', pageIndex = 0, results = scenes;
  const catalog = scenes.map(row => {
    const pack = row.pack || 'core';
    const aliases = row.id === 'light-01' ? 'god rays light shafts' : '';
    const keywords = slug([row.id,row.title,pack,row.question,row.mechanism,row.prompt,...row.terms,
      ...row.controls.map(c => c.label),aliases].join(' '));
    return {row,pack,keywords};
  });
  function showResults() {
    const query = slug($('#search').value).split('-');
    results = catalog.filter(({pack,keywords}) => (filter === 'all' || pack === filter) &&
      query.every(word => keywords.includes(word))).map(entry => entry.row);
    const pages = Math.ceil(results.length/pageSize);
    $('#matches').textContent = results.length ? results.length + ' matching experiments' :
      'No matches. Try a shorter term or clear filters.';
    $('#page').textContent = (results.length ? pageIndex+1 : 0) + ' / ' + pages;
    $('#prevPage').disabled = !pageIndex;
    $('#nextPage').disabled = pageIndex+1 >= pages;
    for (const b of all('#packs button')) pressed(b,b.dataset.pack === filter);
    const start = pageIndex*pageSize;
    const buttons = results.slice(start,start+pageSize).map(row => {
      const b = element('button');
      b.append(element('span',row.id),element('strong',row.title),element('span',row.question));
      if (row === scene) b.setAttribute('aria-current','true');
      b.onclick = () => {
        picker.close();
        navigate(row);
      };
      return b;
    });
    $('#results').replaceChildren(...buttons);
    $('#results').scrollTop = 0;
  }
  function search() {
    pageIndex = 0;
    showResults();
  }
  for (const pack of packNames) {
    const size = catalog.filter(c => pack === 'all' || c.pack === pack).length;
    const b = element('button',pack[0].toUpperCase() + pack.slice(1) + ' (' + size + ')');
    b.dataset.pack = pack;
    b.disabled = !size;
    b.onclick = () => { filter = pack; search(); };
    $('#packs').append(b);
  }
  if (scenes.length < 105) {
    $('#incomplete').textContent = 'Some packs are missing. Restore the extracted script files and reload for all 105 experiments.';
    $('#incomplete').hidden = false;
  }
  $('#browse').textContent = 'Browse ' + scenes.length + ' labs';
  $('#browse').onclick = () => {
    pause();
    showResults();
    picker.showModal();
    $('#search').focus();
  };
  $('#search').oninput = search;
  $('#search').onkeydown = e => {
    if (e.key === 'Enter' || e.key === 'Escape') {
      e.preventDefault();
      if (e.key === 'Escape') picker.close();
      else $('#results button')?.click();
    }
  };
  $('#clear').onclick = () => {
    filter = 'all';
    $('#search').value = '';
    search();
    $('#search').focus();
  };
  $('#dismiss').onclick = () => picker.close();
  $('#nextPage').onclick = () => { pageIndex++; showResults(); };
  $('#prevPage').onclick = () => { pageIndex--; showResults(); };
  function navigate(row) {
    if (!location.hash.startsWith('#gdt1=')) location.hash = row.id;
    else {
      // A different lab starts fresh. Retain the return destination without
      // carrying the previous lab's controls or evidence into this one.
      try {
        const {route} = window.Handoff.readLink();
        const next = {v:1,route:{...route,id:row.id},items:[],draft:null};
        window.Handoff.validate(next,true);
        history.replaceState(null,'','#gdt1='+encodeURIComponent(JSON.stringify(next)));
      } catch { location.hash = row.id; }
    }
    selectLab(row);
  }
  function adjacent(offset) {
    const list = results.includes(scene) ? results : scenes;
    navigate(list[(list.indexOf(scene)+offset+list.length)%list.length]);
  }
  $('#previous').onclick = () => adjacent(-1);
  $('#next').onclick = () => adjacent(1);

  function selectLab(next,restore) {
    if (scene === next && !restore) return;
    if (scene) {
      pause();
      silence();
      dispose();
    }
    scene = next;
    restoring = restore;
    const previous = sessions.get(scene.id) || freshState(guided ? {stack:true} : undefined);
    state = restore ? freshState({...restore,speed:previous.speed,loop:previous.loop,stack:previous.stack}) : previous;
    $('#speed').value = state.speed;
    $('#loop').checked = state.loop;
    $('#stack').checked = state.stack;
    sessions.set(scene.id,state);
    const index = scenes.indexOf(scene);
    tabs.forEach(tab => tab.removeAttribute('aria-current'));
    const selected = tabs.find(tab => tab.hash.slice(1) === scene.id);
    if (selected) selected.setAttribute('aria-current','location');
    $('#title').textContent = scene.title;
    $('#index').textContent = String(index+1).padStart(2,'0') + ' / ' + scenes.length;
    $('#question').textContent = scene.question;
    const tip = guided && guidance();
    const simple = document.body.classList.contains('focused');
    $('#prompt').textContent = simple && tip ? tip.why : scene.prompt;
    $('#watch').hidden = !guided;
    $('#watch p').textContent = tip ? tip.try : scene.prompt;
    $('#fogChoices').hidden = !['light-01','light-02','light-03','light-04'].includes(scene.id);
    $('#input').textContent = scene.input === scene.prompt ? 'Shared input · 60 ticks per second' : scene.input;
    $('#mechanism').textContent = scene.mechanism || scene.input;
    $('#limits').textContent = scene.limits || 'These examples use a simplified model. Test the same settings in your game before adopting them.';
    $('#audioControls').hidden = !scene.sound;
    $('#audioStatus').textContent = '';
    solo = 'A';
    soundButton();
    guideLinks();
    makeControls();
    timeline();
    count();
    playbackButton();
    $('#desk').hidden = false;
    $('#error').hidden = true;
    $('#missing').hidden = true;
    $('#quality').hidden = true;
    document.title = scene.title + ' · Visual Labs · Game Dev Translator';
    rebuild();
    if (selected) {
      const active = selected.getBoundingClientRect();
      const strip = nav.getBoundingClientRect();
      nav.scrollLeft += active.left - strip.left - (strip.width-active.width)/2;
    }
  }
  function explain(text,selector = '#missing') {
    $(selector).hidden = false;
    $(selector).textContent = text;
    $('#feedback').textContent = text;
  }
  window.restoreLab = (id,config) => {
    const next = scenes.find(row => row.id === id);
    if (!next) {
      explain('Experiment unavailable. Restore the missing pack files and reload.');
      return false;
    }
    if (!location.hash.startsWith('#gdt1=')) location.hash = id;
    if (config?.controls && !config.A) {
      config = {...config,tick:Math.round(config.timeSeconds*60)};
      for (const side of sides) config[side] = Object.fromEntries(config.controls.map(c => [c.key,c[side]]));
    }
    selectLab(next,config);
    return true;
  };
  function route() {
    if (location.hash.startsWith('#gdt1=')) {
      if (!scene) selectLab(scenes[0]);
      return;
    }
    const id = location.hash.slice(1);
    const next = scenes.find(row => row.id === id);
    $('#missing').hidden = true;
    selectLab(next || scenes[0]);
    if (!next && id) explain('Experiment unavailable. Check the link or restore any missing packs and reload.');
  }
  nav.onclick = event => {
    const tab = event.target.closest('a');
    if (!tab || !location.hash.startsWith('#gdt1=')) return;
    event.preventDefault();
    navigate(scenes.find(row => row.id === tab.hash.slice(1)));
  };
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
    if (pending) cancelWork();
  }
  document.addEventListener('visibilitychange',() => {
    if (document.hidden) suspend();
    else if (!$('#seekStatus').hidden && !pending) draw();
  });
  window.addEventListener('pagehide',suspend);
  reduced.addEventListener('change',() => { if (reduced.matches) { pause(); silence(); } });
  $('.skip').onclick = event => {
    event.preventDefault();
    $('#question').focus();
  };
  window.addEventListener('hashchange',route);
  route();
})();
