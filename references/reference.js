(() => {
  'use strict';
  const $ = s=>document.querySelector(s);
  const stage=$('#stage'), screen=$('canvas'), main=screen.getContext('2d');
  const thumb=document.createElement('canvas');
  thumb.width=160; thumb.height=90;
  const context=thumb.getContext('2d',{willReadFrequently:true});
  const search=$('#search'), focus=$('#focus'), status=$('#status');
  const norm=s=>s.toLowerCase().replace(/['’]/g,'').replace(/[^\p{L}\p{N}]+/gu,' ').trim();
  const slug=s=>s.toLowerCase().replace(/['’]/g,'').replace(/[^a-z0-9]+/g,' ').trim().replaceAll(' ','-');
  const pct=v=>(100*v).toFixed(1)+'%';
  const stamp=v=>v.toFixed(2)+' s';
  function el(tag,text,parent){
    const e=document.createElement(tag);
    if(text!=null)e.textContent=text;
    if(parent)parent.append(e);
    return e;
  }
  function link(text,url,parent){
    const a=el('a',text,parent);
    a.href=url; a.target='_blank'; a.rel='noreferrer'; return a;
  }
  const catalog=new Map(), evidence=[], chosen=new Map();
  const gamesById=new Map(guideData.games.map(g=>[g.id,g]));
  const aliasesByTitle=new Map(guideData.games.map(g=>[norm(g.title),g.aliases||[]]));
  const glossaryByTerm=new Map();
  function sameClaim(a,b){
    // Promoted game titles may need a qualifier to distinguish an existing alias or term.
    const title=norm(b.title.replace(/ \((original|video game|board game|payoff matrix)\)$/i,''));
    return (a.keys[0]===b.keys[0] || a.keys[0]===title) &&
      a.source.split('#')[0]===b.source.split('#')[0] && a.observation===b.observation;
  }
  for(const [kind,rows] of [['names',guideData.names],['mechanics',guideData.mechanics]]){
    for(const row of rows){
      const url='../index.html#'+kind+'/'+(row.id||slug(row.term));
      catalog.set(row.term,url);
      const claims=kind==='mechanics' ? glossaryByTerm.get(row.id)||glossaryByTerm.get(norm(row.term)) : null;
      const entries=[];
      for(const item of row.examples||[]){
        const game=typeof item==='string'?gamesById.get(item):item;
        if(!game)continue;
        const note=typeof item==='string' ? row.observations?.[item]||game : game;
        const title=game.title||game.game;
        const citation={title,term:row.term,url,source:note.url,observation:note.observation,
          locator:note.locator||'Game overview',kind:note.kind||'Related game note',reviewed:note.reviewed,
          keys:[title,row.term,...(row.note?.aliases||[]),...(row.aliases||[]),...(aliasesByTitle.get(norm(title))||game.aliases||[])].map(norm)};
        const prior=claims?.find(c=>sameClaim(c,citation));
        if(prior){
          // Keep both sets of searchable aliases and link to the worked mechanic.
          citation.keys=[...new Set([...citation.keys,...prior.keys])];
          Object.assign(prior,citation);
        } else {
          evidence.push(citation);
          entries.push(citation);
        }
      }
      if(kind==='names' && entries.length)glossaryByTerm.set(row.mechanic||norm(row.term),entries);
    }
  }
  let source=null,objectURL=null,current=null,pin=null,delta=null,shown=0,filtered=[],sample=false;
  function updateSelections(){
    $('#kept').textContent=chosen.size ? 'In brief · '+Array.from(chosen.values(),s=>s.label).join(' · ') :
      'Select a technique or source to include it in the brief.';
  }
  function keep(container,id,label,lines){
    const btn=el('button','',container);
    function update(){
      btn.setAttribute('aria-pressed',String(chosen.has(id)));
      btn.textContent=chosen.has(id)?'Included ✓':'Include';
      btn.setAttribute('aria-label',btn.textContent+' '+label);
    }
    btn.onclick=()=>{
      if(chosen.has(id))chosen.delete(id);
      else chosen.set(id,{label,lines});
      update();updateSelections();
    };
    update();
  }
  function suggest(){
    const box=$('#matches');
    box.replaceChildren();
    const options=FrameStudy.suggest(current,delta,focus.value);
    if(!options.length)el('p','Choose a visual cue or load a frame to begin.',box);
    for(const [name,why,lab] of options){
      const article=el('article',null,box);
      el('h3',name,article);
      el('p',why,article);
      const links=el('div',null,article);
      if(catalog.has(name))link('Guide ↗',catalog.get(name),links);
      link('Experiment ↗','../labs/index.html#'+lab,links);
      keep(links,'cue:'+name,name,['Possible technique · '+name,why,'Test in Visual Labs / '+lab]);
    }
  }
  function discardMeasurements(){
    for(const key of chosen.keys())if(key.startsWith('cue:'))chosen.delete(key);
    updateSelections();
  }
  function renderFrame(input,time){
    discardMeasurements();
    const w=input.videoWidth||input.naturalWidth||input.width,h=input.videoHeight||input.naturalHeight||input.height;
    if(!w||!h)return;
    const scale=Math.min(screen.width/w,screen.height/h);
    main.fillStyle='#08080d'; main.fillRect(0,0,screen.width,screen.height);
    main.imageSmoothingEnabled=!sample;
    main.drawImage(input,(screen.width-w*scale)/2,(screen.height-h*scale)/2,w*scale,h*scale);
    context.fillStyle='#000';context.fillRect(0,0,160,90);
    context.drawImage(input,0,0,160,90);
    current={...FrameStudy.analyze(context.getImageData(0,0,160,90).data,160),time,w,h};
    $('#observed').hidden=false;
    $('#frameLabel').textContent=(sample?'Lab sample · ':time!=null?stamp(time)+' · ':'')+w+' × '+h;
    $('#palette').replaceChildren();
    for(const c of current.palette){
      const swatch=el('span',null,$('#palette'));swatch.style.backgroundColor=c;swatch.title=c;
    }
    $('#hex').textContent=current.palette.join('  ·  ');
    $('dl').replaceChildren();
    for(const [label,key] of [['Mean luma','mean'],['Contrast (SD)','contrast'],['Saturation','saturation'],['Near white','white']]){
      const v=el('div',null,$('dl'));el('dt',label,v);el('dd',pct(current[key]),v);
    }
    delta=pin?FrameStudy.compare(pin,current):null;
    $('#delta').textContent=pin?'Since '+stamp(pin.time)+' · '+pct(delta.changed)+' of samples changed by over 10 luma points. Mean shift '+pct(delta.shift)+'.':
      '160 × 90 samples · near white counts luma above 93%. '+(time==null?'A still cannot show timing.':'Pin this frame and scrub to compare.');
    $('#time').textContent=stamp(time||0);
    suggest();
  }
  function clearMedia(){
    const old=source;
    source=null;
    if(old){
      old.onerror=old.onload=old.onloadeddata=old.onseeked=null;
      old.removeAttribute('src');
      if(old.tagName==='VIDEO')old.load();
    }
    if(objectURL)URL.revokeObjectURL(objectURL);
    objectURL=null;
    current=pin=delta=null;sample=false;
    discardMeasurements();
    context.clearRect(0,0,thumb.width,thumb.height);
    for(const id of ['#palette','dl','#delta','#hex'])$(id).replaceChildren();
    $('#palette').removeAttribute('aria-label');
    $('#scrub').max=$('#scrub').value='0';
    $('#time').textContent='0 s';
    focus.value='';
    $('#file').value='';
    $('#timeline').hidden=$('#observed').hidden=true;
    $('#frameLabel').textContent='Drop an image or video';
    main.clearRect(0,0,screen.width,screen.height);
    status.textContent='Choose another file or search by game below.';
    suggest();
  }
  function fail(){
    clearMedia();
    status.textContent='Could not read this media. Try PNG, JPEG, WebP, a browser-supported MP4 or WebM, or search by game.';
  }
  function open(file){
    clearMedia();
    if(!file)return;
    if(file.size>250*1024*1024){status.textContent='Choose a local file no larger than 250 MB.';return;}
    const movie=/^video\/(webm|mp4|quicktime)$/.test(file.type);
    if(!movie&&!/^image\/(jpeg|png|webp|bmp)$/.test(file.type))return fail();
    const item=source=document.createElement(movie?'video':'img');
    let findingEnd=false;
    item.onerror=()=>{if(source===item)fail();};
    status.textContent='Reading local file…';
    const display=()=>{
      if(item!==source)return;
      try{
        if(movie){
          if(!item.videoWidth||!item.videoHeight)return fail();
          // MediaRecorder WebM streams can omit a duration. Seek to the last
          // decodable frame, then rewind once the browser knows the range.
          if(!findingEnd && item.duration===Infinity){
            findingEnd=true;
            item.currentTime=1e9;
            return;
          }
          if(!Number.isFinite(item.duration)||item.duration<=0)return fail();
          if(findingEnd){findingEnd=false;item.currentTime=0;return;}
          $('#timeline').hidden=false;
          $('#scrub').max=item.duration;
          $('#scrub').value=item.currentTime;
        }
        renderFrame(item,movie?item.currentTime:null);
        status.textContent='Local only · replace or clear the file at any time.';
      }catch{ fail(); }
    };
    if(movie){item.muted=true;item.playsInline=true;item.preload='auto';item.onloadeddata=item.onseeked=display;}
    else item.onload=display;
    item.src=objectURL=URL.createObjectURL(file);
  }
  $('#choose').onclick=()=>$('#file').click();
  $('#file').onchange=e=>open(e.target.files[0]);
  $('#clear').onclick=clearMedia;
  $('#scrub').oninput=e=>{
    if(source?.tagName==='VIDEO'){
      source.currentTime=Number(e.target.value);
      $('#time').textContent=stamp(source.currentTime);
    }
  };
  $('#pin').onclick=()=>{
    if(source?.tagName==='VIDEO'&&!source.seeking&&current){
      pin=current;renderFrame(source,current.time);
    }
  };
  $('#sample').onclick=()=>{
    clearMedia();
    const scene=window.LabScenes?.find(s=>s.id==='light');
    if(!scene)return;
    const still=document.createElement('canvas');
    still.width=480;still.height=270;
    scene.draw(still.getContext('2d'),scene.duration*.5,scene.presets[0].values,false,42);
    sample=true;renderFrame(still,null);
    status.textContent='Sample from Light Lab · drop a local screenshot or clip to replace it.';
  };
  focus.onchange=()=>{discardMeasurements();suggest();};
  for(const event of ['dragover','drop'])document.addEventListener(event,e=>e.preventDefault());
  stage.ondragover=()=>{$('#dropLabel').hidden=false;};
  stage.ondragleave=e=>{if(!stage.contains(e.relatedTarget))$('#dropLabel').hidden=true;};
  stage.ondrop=e=>{$('#dropLabel').hidden=true;open(e.dataTransfer.files[0]);};
  function showMore(){
    const end=Math.min(shown+8,filtered.length);
    for(;shown<end;shown++){
      const row=filtered[shown],article=el('article',null,$('#sources'));
      const name=row.title+' · '+row.term;
      el('h3',name,article);
      el('p',row.observation,article);
      const note=[row.kind,row.locator,row.reviewed].join(' · ');
      el('small',note,article);
      const actions=el('div',null,article);
      link('Source ↗',row.source,actions);
      link('Guide ↗',row.url,actions);
      keep(actions,'source:'+evidence.indexOf(row),name,[name,row.observation,note,row.source]);
    }
    $('#more').hidden=end===filtered.length;
  }
  function find(){
    const q=norm(search.value);
    const canonical=evidence.filter(r=>r.keys[0]===q);
    const exact=canonical.length?canonical:evidence.filter(r=>r.keys.includes(q));
    filtered=!q?[]:exact.length?exact:evidence.filter(r=>q.split(' ').every(w=>r.keys.some(k=>k.includes(w))));
    $('#summary').textContent=!q?'':filtered.length?filtered.length+' linked records'+(exact.length?' · exact matches':' · partial matches'):
      'No sourced match. Try a shorter name, another edition or the field guide.';
    $('#sources').replaceChildren();shown=0;showMore();
  }
  for(const label of ['Fallout 4','Hitstop','Portal','Light shafts']){
    const btn=el('button',label,$('#suggest'));
    btn.onclick=()=>{search.value=label;find();};
  }
  search.oninput=find;
  $('#more').onclick=showMore;
  function save(){
    if(source?.seeking){status.textContent='Wait for the selected frame to finish loading.';return;}
    const text=['# Reference brief','','Goal and exceptions',$('#notes').value,''];
    if(current && (!sample || Array.from(chosen.keys()).some(key=>key.startsWith('cue:')))){
      text.push('## Sampled facts',sample?'Light Lab sample':current.time==null?'Still image':'Frame at '+stamp(current.time),
        current.w+' × '+current.h+' sampled at 160 × 90','Palette · '+current.palette.join(', '),
        'Mean luma '+pct(current.mean)+' · standard deviation '+pct(current.contrast)+' · saturation '+pct(current.saturation)+' · near white '+pct(current.white),$('#delta').textContent,'');
    }
    text.push('## Ideas and sources','Treat visual matches as hypotheses. Verify implementation against the project.','');
    for(const item of chosen.values())text.push(...item.lines,'');
    const url=URL.createObjectURL(new Blob([text.join('\n')],{type:'text/markdown;charset=utf-8'}));
    const a=el('a');a.href=url;a.download='reference-brief.md';a.click();
    setTimeout(()=>URL.revokeObjectURL(url),1000);
  }
  $('#save').onclick=$('#export').onclick=save;
  $('#sample').click();
  if(location.hash.length>1){
    try {search.value=decodeURIComponent(location.hash.slice(1)).slice(0,180);find();$('#library').scrollIntoView();}
    catch { search.value=''; }
  }
})();
