(() => {
  'use strict';
  const $ = sel => document.querySelector(sel);
  const icons = {
    file:'M5 3h10l4 4v14H5z M14 3v6h5M9 13h6m-6 4h4',
    pause:'M8 5v14M16 5v14', play:'M6 4l13 8-13 8z',
    reset:'M3 11a9 9 0 1 1 2 7M3 5v6h6',
    expand:'M4 9V4h5M15 4h5v5M4 15v5h5M15 20h5v-5',
    tune:'M3 6h5m4 0h9M3 12h11m4 0h3M3 18h3m4 0h11M8 4h4v4H8zM14 10h4v4h-4zM6 16h4v4H6z',
    copy:'M9 9h11v11H9zM5 15H3V3h12v2',
    jump:'M4 19C4 6 13 1 19 12m-6-1 6 2 2-6M3 21h4',
    left:'M20 12H4m7-7-7 7 7 7',right:'M4 12h16m-7-7 7 7-7 7',
    move:'M3 12h18M8 7l-5 5 5 5m8-10 5 5-5 5',
    land:'M12 3v13m-5-5 5 5 5-5M4 20h16',
    camera:'M3 7h4l2-3h6l2 3h4v13H3zM16 13a4 4 0 1 1-8 0 4 4 0 0 1 8 0',
    hit:'M9 15 5 11 5 5l6 1 9 10M14 15l6 6m-7-2 6-6M4 20l4-4m-5-2 7 7M14 7l3-3h4v4l-4 3',
    close:'M6 6l12 12M6 18 18 6',download:'M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5',
    saved:'M7 18H6a5 5 0 0 1-1-10 7 7 0 0 1 13 1 4 4 0 0 1 1 8M9 16l3 3 6-7'
  };
  const icon = name => `<svg viewBox="0 0 24 24" fill="${name==='play'?'currentColor':'none'}" stroke="currentColor" stroke-width="${name==='pause'?3:1.8}" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${icons[name]}"/></svg>`;
  document.querySelectorAll('[data-icon]').forEach(el=>el.innerHTML=icon(el.dataset.icon));
  const storageKey = 'gamedev.motion-lab.v1';
  const canvas = $('canvas'), render = createScene(canvas);
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  let state = Motion.initial();
  try { state = Motion.restore(JSON.parse(localStorage.getItem(storageKey))); } catch {}
  function save() {
    try {
      localStorage.setItem(storageKey,JSON.stringify(state));
      $('#saved').innerHTML = icon('saved')+'Saved locally';
    } catch {
      $('#saved').textContent = 'Session only';
    }
    $('#saved').title = $('#saved').textContent;
  }
  const current = () => state[state.active];
  const other = () => state.active==='A'?'B':'A';
  const selectedPreset = () => Motion.presets.findIndex(p=>Object.keys(p.values).every(k=>p.values[k]===current()[k]));
  const profile = () => Motion.presets[selectedPreset()]?.name || 'Custom';
  let p = Motion.create(), preview, demo = null, tap = false, paused = false, tab = 'Jump';
  const notes = {
    Move:'Try changing direction at full speed, then repeat in midair.',
    Land:'Try a tap and a held jump. Set both braking rates to zero to isolate the pose. A buffered jump skips recovery.',
    Camera:'Run past the first flag to test tracking. Reduced motion disables impact shake.',
    Hit:'Stand within reach of a target and strike with J. Compare a clean hit with a miss.'
  };
  const down = new Map();
  const pressed = key => [...down.values()].includes(key);
  let jumpPress = false, hitPress = false;
  function clearInput() {
    down.clear();
    hitPress = jumpPress = false;
    document.querySelectorAll('.held').forEach(b=>b.classList.remove('held'));
  }
  function setPaused(value) {
    paused = value;
    clearInput();
    $('#paused').hidden = !value;
    const button = $('#pause');
    button.title = value ? 'Resume (P)' : 'Pause (P)';
    button.setAttribute('aria-label',value?'Resume':'Pause');
    button.innerHTML=icon(value?'play':'pause');
  }
  function tag() {
    $('#tag').innerHTML = demo ? 'A / B · '+(tap?'100 ms tap':'Full jump')+' · ½×' :
      '<strong>'+state.active+'</strong>'+profile();
  }
  function exitDemo() {
    demo = null;
    $('#results').hidden = true;
    $('#viewport').classList.remove('comparing');
    $('#compare').innerHTML = icon('play')+'Compare A &amp; B';
    tag();
  }
  function restart() {
    p = Motion.create();
    $('#readout').hidden = true;
    exitDemo();
    setPaused(false);
  }
  function compare() {
    setPaused(false);
    demo = {A:Motion.trace(state.A,tap),B:Motion.trace(state.B,tap),tick:0,delay:0};
    $('#viewport').classList.add('comparing');
    $('#results').hidden = false;
    $('#measurements').innerHTML = ['A','B'].map(slot=>{
      const m=demo[slot];
      return `<div><b class="chip" style="--tone:var(--${slot==='A'?'accent':'mint'})">${slot}</b>${m.peak.toFixed(2)} m ↑ · ${m.time.toFixed(2)} s · <span class="distance">${m.distance.toFixed(1)} m across · </span>${m.exit.toFixed(1)} m/s out</div>`;
    }).join('');
    $('#length').textContent = tap?'Try hold':'Try tap';
    $('#compare').innerHTML=icon('close')+'End comparison';
    tag();
  }
  let confirmCopy = null;
  function cancelCopy() {
    clearTimeout(confirmCopy);
    confirmCopy = null;
    $('#duplicate span').textContent = 'Copy '+state.active+' to '+other();
  }
  function apply() {
    preview = Motion.trace(current());
    $('#lab').dataset.active = state.active;
    $('#trail').checked = state.trail;
    for (const slot of ['A','B']) $('#'+slot).setAttribute('aria-pressed',slot===state.active);
    cancelCopy();
    [...$('#presets').children].forEach((b,i)=>b.setAttribute('aria-pressed',i===selectedPreset()));
    for (const input of document.querySelectorAll('.slider input')) {
      const key=input.name, val=current()[key];
      input.value = val;
      const percent=100*(val-Number(input.min))/(Number(input.max)-Number(input.min));
      input.style.setProperty('--fill',percent+'%');
      const str=val+' '+Motion.fields[key][1];
      input.setAttribute('aria-valuetext',str);
      input.parentNode.querySelector('output').textContent = str;
    }
    if (demo) compare();
    tag();
    save();
  }
  function selectTab(key) {
    tab=key;
    [...$('#tabs').children].forEach(el=>el.setAttribute('aria-pressed',el.textContent===tab));
    $('#reset span').textContent = 'Reset '+tab.toLowerCase();
    const sliders = $('#sliders');
    sliders.classList.toggle('full',tab==='Jump');
    sliders.innerHTML = Object.entries(Motion.groups[key]).map(([k,[label,,min,max,step,,hint]])=>
      `<div class="slider"><label for="s-${k}">${label}</label><output for="s-${k}"></output><small id="hint-${k}">${hint}</small><input type="range" name="${k}" id="s-${k}" aria-describedby="hint-${k}" min="${min}" max="${max}" step="${step}"></div>`
    ).join('')+(notes[tab]?'<p class="subnote">'+notes[tab]+'</p>':'');
    apply();
  }
  $('#sliders').addEventListener('input',e=>{
    current()[e.target.name]=+e.target.value;
    apply();
  });
  for (const key of Object.keys(Motion.groups)) {
    const button=document.createElement('button');
    button.innerHTML=icon(key.toLowerCase())+key;
    button.onclick=()=>selectTab(key);
    $('#tabs').append(button);
  }
  for (const preset of Motion.presets) {
    const btn=document.createElement('button');
    const frames = Motion.trace({...Motion.defaults,...preset.values},true).frames;
    const pts = frames.filter((f,i)=>!i || f.y>0).map(f=>[9+f.x*10,42-f.y*12].map(n=>n.toFixed(1)));
    const [x,y]=pts.at(-1);
    btn.innerHTML = `<svg viewBox="0 0 130 48" class="arc" preserveAspectRatio="xMinYMid meet" aria-hidden="true">
      <path d="M6 42H124" stroke="#ffffff30" stroke-dasharray="3 4"/>
      <polyline points="${pts.join(' ')}" fill="none" stroke="${preset.color}" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/>
      <circle cx="9" cy="42" r="3.5" fill="${preset.color}"/><circle cx="${x}" cy="${y}" r="3.5" fill="${preset.color}"/>
      </svg><strong>${preset.name}</strong><small>${preset.hint}</small>`;
    btn.style.setProperty('--tint',preset.color);
    btn.title='Apply jump settings only. The curve shows a 100 ms tap.';
    btn.onclick=()=>{
      Object.assign(current(),preset.values);
      if (demo) tap=preset.name==='Short hop';
      selectTab('Jump');
    };
    $('#presets').append(btn);
  }
  for(const slot of ['A','B']) $('#'+slot).onclick=()=>{
    if(slot===state.active) return;
    state.active=slot;
    if(!demo) restart();
    apply();
  };
  $('#reset').onclick=()=>{
    for (const k in Motion.groups[tab]) current()[k]=Motion.defaults[k];
    apply();
  };
  $('#duplicate').onclick=()=>{
    if (confirmCopy === null) {
      $('#duplicate span').textContent='Replace '+other()+'? Confirm';
      confirmCopy = setTimeout(cancelCopy,4000);
      return;
    }
    state[other()]={...current()};
    apply();
  };
  $('#trail').onchange=e=>{state.trail=e.target.checked;save();};
  $('#pause').onclick=()=>setPaused(!paused);
  $('#restart').onclick=restart;
  $('#resume').onclick=()=>setPaused(false);
  $('#compare').onclick=()=>demo?exitDemo():compare();
  $('#length').onclick=()=>{tap=!tap;compare();};
  $('#replay').onclick=compare;
  $('#back').onclick=exitDemo;
  const viewport=$('#viewport');
  $('#expand').onclick=async()=>{
    if (document.fullscreenElement) await document.exitFullscreen();
    else if (viewport.classList.contains('expanded')) viewport.classList.remove('expanded');
    else try { await viewport.requestFullscreen(); }
    catch { viewport.classList.add('expanded'); }
  };
  const sheet=$('#sheet');
  let wasPaused=false;
  $('#brief').onclick=()=>{
    wasPaused=paused;
    setPaused(true);
    $('#dialog-title').textContent='Build brief · '+state.active;
    $('#details').textContent='Paste this into your coding agent to reproduce this profile in your game.';
    $('textarea').value=buildBrief(current(),'Profile '+state.active+' / '+profile());
    $('#notice').textContent='';
    sheet.showModal();
  };
  $('#close').onclick=()=>sheet.close();
  sheet.onclose=()=>setPaused(wasPaused);
  $('#copy').onclick=async()=>{
    const area=$('textarea');
    try {
      await navigator.clipboard.writeText(area.value);
      $('#notice').textContent='Copied';
    } catch {
      area.focus(); area.select();
      $('#notice').textContent='Select Copy or press Ctrl/Cmd+C';
    }
  };
  $('#download').onclick=()=>{
    const a=document.createElement('a');
    a.download='motion-lab-'+state.active+'.md';
    a.href=URL.createObjectURL(new Blob([$('textarea').value],{type:'text/markdown'}));
    a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),5000);
  };
  const codes={KeyA:'left',ArrowLeft:'left',KeyD:'right',ArrowRight:'right',Space:'jump',KeyW:'jump',ArrowUp:'jump',KeyJ:'strike'};
  function hold(id,key) {
    if(paused) setPaused(false);
    if(demo) exitDemo();
    if(!pressed(key)) {
      if(key==='jump') jumpPress=true;
      if(key==='strike') hitPress=true;
    }
    down.set(id,key);
  }
  window.addEventListener('keydown',e=>{
    if (sheet.open || e.ctrlKey || e.altKey || e.metaKey) return;
    if (e.code==='Escape') {
      viewport.classList.remove('expanded');
      if(demo) exitDemo();
      return;
    }
    if(e.target.matches('input,button') && (e.code.startsWith('Arrow') || e.code==='Space')) return;
    const k=codes[e.code];
    if (!k && !['KeyP','KeyR'].includes(e.code)) return;
    e.preventDefault();
    if(e.repeat) return;
    if(e.code==='KeyP') setPaused(!paused);
    else if(e.code==='KeyR') restart();
    else hold(e.code,k);
  });
  window.addEventListener('keyup',e=>down.delete(e.code));
  // A pointer selection should leave Space available for jumping. Preserve keyboard focus for Tab users.
  document.addEventListener('click',e=>{
    if (e.detail && !sheet.open && e.target.closest('button,input')) e.target.closest('button,input').blur();
  });
  for (const b of document.querySelectorAll('[data-control]')) {
    b.onpointerdown=e=>{
      e.preventDefault();
      b.setPointerCapture(e.pointerId);
      b.classList.add('held');
      hold(e.pointerId,b.dataset.control);
    };
    b.onlostpointercapture=b.onpointercancel=b.onpointerup=e=>{
      b.classList.remove('held');
      down.delete(e.pointerId);
    };
  }
  window.addEventListener('blur',clearInput);
  document.addEventListener('visibilitychange',clearInput);
  const section = location.hash.slice(1);
  selectTab(Object.hasOwn(Motion.groups,section) ? section : 'Jump');
  const readout=$('#readout');
  let readoutUntil=0;
  function announce(message) {
    readout.textContent=message;
    readout.hidden=false;
    readoutUntil=elapsed+2;
  }
  let last = performance.now(), elapsed=0, accumulator=0;
  function frame(now) {
    const delta=Math.min(.1,(now-last)/1000);
    last=now;
    if(!paused) {
      elapsed+=delta;
      accumulator+=delta;
      while (accumulator>=Motion.dt) {
        if(demo) {
          demo.delay++;
          if(demo.delay%2===0) demo.tick++;
          if(demo.tick>Math.max(demo.A.frames.length,demo.B.frames.length)+55) demo.tick=0;
        } else {
          Motion.step(p,current(),{dir:Number(pressed('right'))-Number(pressed('left')),
            press:jumpPress,held:pressed('jump'),strike:hitPress});
          if (p.events.includes('respawn')) announce('Back at the start');
          if (p.events.includes('hit')) announce('Hit · '+current().stop+' ms hitstop');
          if (p.events.includes('recovered') || (p.events.includes('land') && p.stats && !p.landing)) {
            const s=p.stats;
            const kind=(s.speed>=5?'Fast':'Slow')+' / '+(s.peak>=1.5?'high':'low');
            announce(s.buffered?'Buffered jump · No braking':kind+' · '+s.contact.toFixed(1)+' → '+s.exit.toFixed(1)+' m/s');
          }
          if (elapsed>readoutUntil) readout.hidden=true;
          jumpPress=hitPress=false;
        }
        accumulator-=Motion.dt;
      }
    }
    render(p,current(),reduced.matches?0:elapsed,state.trail?preview:null,demo,reduced.matches);
    requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);
})();
