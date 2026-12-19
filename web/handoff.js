// A link may contain public IDs and bounded experiment settings only.
// Private measurements, notes and unfinished rules require an explicit file.
(() => {
  'use strict';
  const MAX=4194304, prefix='#gdt1=', encoder=new TextEncoder();
  const obj=x=>x!==null&&typeof x==='object'&&!Array.isArray(x);
  const integer=(x,max=1e7)=>Number.isInteger(x)&&x>=0&&x<=max;
  const finite=x=>Number.isFinite(x)&&Math.abs(x)<=1e15;
  const has=(x,k)=>Object.prototype.hasOwnProperty.call(x,k);
  const slug=s=>s.toLowerCase().replace(/['’]/g,'').replace(/[^a-z0-9]+/g,' ').trim().replaceAll(' ','-');
  const sort=x=>Array.isArray(x)?x.map(sort):obj(x)?Object.fromEntries(Object.keys(x).sort().map(k=>[k,sort(x[k])])):x;
  const key=item=>JSON.stringify(sort(item));
  function need(test,path){
    if(!test)throw Error('Check '+path+'. Restore missing files or correct this field and retry.');
  }
  function shape(x,keys,path,optional=[]){
    need(obj(x)&&keys.every(k=>has(x,k))&&Object.keys(x).every(k=>keys.includes(k)||optional.includes(k)),path);
  }
  function bounded(x,path,depth=0){
    need(depth<=12,path+' nesting');
    if(Array.isArray(x)||obj(x)){
      for(const k of Object.keys(x)){
        need(!['__proto__','constructor','prototype'].includes(k)&&encoder.encode(k).length<=16384,path+' key');
        bounded(x[k],path+'.'+k,depth+1);
      }
    }else need(x===null||typeof x==='boolean'||finite(x)||typeof x==='string'&&encoder.encode(x).length<=16384,path);
  }
  let entries;
  function index(){
    if(entries)return entries;
    entries=new Map();
    if(typeof guideData!=='undefined'){
      for(const kind of ['mechanics','names','games']){
        for(const row of guideData[kind])entries.set(kind+'/'+(row.id||slug(row.term)),row);
      }
    }
    if(typeof gameProfiles!=='undefined')for(const g of gameProfiles)entries.set('profile/'+g.appid,g);
    return entries;
  }
  const scenes=id=>window.LabScenes?.find(s=>s.id===id);
  const dimensions=x=>Array.isArray(x)&&x.length===2&&x.every(n=>integer(n,65536)&&n>0);
  function experiment(item,path){
    const s=scenes(item.id), c=item.config;
    need(s&&item.revision===(s.revision??1),path+' experiment revision');
    shape(c,['A','B','tick','chosen','overlay','camera','calibration','seed','grid','sources','metrics'],path,['display','provenance','step']);
    need(!has(c,'step')||c.step===1/60,path+'.step');
    if(c.display){
      shape(c.display,['size','cadence','speed'],path+'.display');
      need(dimensions(c.display.size)&&[c.display.cadence,c.display.speed].every(n=>finite(n)&&n>=0),path+' presentation');
    }
    need(integer(c.tick,Math.round(s.duration*60))&&c.seed===1729&&['A','B'].includes(c.chosen),path+' time or choice');
    shape(c.camera,[],path+'.camera',['fov']);
    need((!has(c.camera,'fov')||[32,44].includes(c.camera.fov))&&typeof c.overlay==='boolean'&&
      typeof c.calibration==='boolean'&&dimensions(c.grid)&&['384,216','256,144'].includes(c.grid.join()),path+' view');
    shape(c.sources,['A','B'],path+'.sources');
    for(const side of ['A','B']){
      shape(c[side],s.controls.map(t=>t.key),path+'.'+side);
      for(const {key:k,min,max,step} of s.controls){
        const n=c[side][k], q=(n-min)/step;
        need(finite(n)&&n>=min&&n<=max&&Math.abs(q-Math.round(q))<1e-6,path+'.'+side+'.'+k);
      }
      const r=c.sources[side];
      shape(r,['renderer','fallback','source','samples'],path+'.sources.'+side);
      const source=s.id==='image-06'?c.grid.map(n=>Math.round(n*c[side].scale)):c.grid;
      const samples=({'light-01':c[side].steps,'light-05':32,'light-12':64,
        'image-02':Math.min(c.tick+1,c[side].phases),'image-08':c[side].taps,'image-09':24,'image-10':24})[s.id]??1;
      need((s.renderer==='G'?['webgl2','diagram']:['canvas']).includes(r.renderer)&&
        r.renderer===c.sources.A.renderer&&r.fallback===(r.renderer==='diagram')&&
        dimensions(r.source)&&r.source.join()===source.join()&&r.samples===samples,path+'.sources.'+side);
    }
    const readings=readingsFor(item);
    need(readings.length&&Array.isArray(c.metrics)&&c.metrics.length===readings.length,path+'.metrics count');
    if(has(c,'provenance'))need(Array.isArray(c.provenance)&&c.provenance.length===readings.length,path+'.provenance');
    for(const [i,m] of c.metrics.entries()){
      const field=path+'.metrics['+i+']';
      need(Array.isArray(m)&&m.length===3&&m.every(n=>n===null||finite(n)),field);
      const [a,b,delta]=m, {precision,provenance}=readings[i];
      need(delta===(a===null||b===null?null:Number((b-a).toFixed(precision))),field+' delta');
      // Image probes read GPU pixels except for the analytical vector and blur lengths.
      const measured=s.pack==='image'&&c.sources.A.renderer==='webgl2'&&
        !(i===0&&['image-03','image-09'].includes(s.id));
      if(c.provenance)need(c.provenance[i]===(measured?'measured':provenance),path+'.provenance['+i+']');
    }
  }
  const units={mean:'fraction',contrast:'fraction',saturation:'fraction',edges:'fraction',white:'fraction',
    shadows:'fraction',highlights:'fraction',angle:'deg',changed:'fraction',shift:'fraction',dx:'px',dy:'px',
    support:'count',agreement:'fraction'};
  function readings(data,path){
    need(obj(data)&&Object.keys(data).length>0,path);
    for(const [k,m] of Object.entries(data)){
      shape(m,['value','unit'],path+'.'+k);
      need(has(units,k)&&m.unit===units[k]&&finite(m.value),path+'.'+k);
      if(m.unit==='fraction')need(m.value>=(k==='shift'?-1:0)&&m.value<=1,path+'.'+k);
      if(m.unit==='count')need(integer(m.value),path+'.'+k);
      if(m.unit==='deg')need(m.value>=0&&m.value<180,path+'.'+k);
    }
  }
  function change(data,path){
    if(data===null)return;
    shape(data,['measurements','flags'],path);
    need(Array.isArray(data.flags)&&data.flags.every(f=>['pan','cut','local','exposure'].includes(f)),path+'.flags');
    readings(data.measurements,path+'.measurements');
  }
  const uuid=x=>typeof x==='string'&&/^[\da-f]{8}-(?:[\da-f]{4}-){3}[\da-f]{12}$/i.test(x);
  const time=x=>finite(x)&&x>=0;
  function sample({id,config:c,revision},path){
    need(uuid(id)&&revision===1,path+' capture');
    shape(c,['frames','grid','cueIds','comparison','temporal'],path,['samples','range']);
    need(dimensions(c.grid)&&Array.isArray(c.frames)&&[1,2].includes(c.frames.length)&&
      typeof c.temporal==='boolean'&&Array.isArray(c.cueIds)&&c.cueIds.every(x=>
        ['air','pose','beam','glow','blur','surface','motion','camera','impact'].includes(x)),path+' frames');
    for(const f of c.frames){
      shape(f,['source','kind','width','height','seconds','rect','measurements','histogram','palette'],path+' frame');
      need(uuid(f.source)&&['still','pin','video','demo'].includes(f.kind)&&dimensions([f.width,f.height])&&
        (f.seconds===null||time(f.seconds)),path+' frame source');
      shape(f.rect,['x','y','w','h'],path+' crop');
      const {x,y,w,h}=f.rect;
      need([x,y,w,h].every(finite)&&x>=0&&y>=0&&w>0&&h>0&&x+w<=1.000001&&y+h<=1.000001,path+' crop');
      need(Array.isArray(f.histogram)&&f.histogram.length===10&&f.histogram.every(n=>integer(n))&&
        Array.isArray(f.palette)&&f.palette.length<=6&&f.palette.every(v=>typeof v==='string'&&/^#[a-f0-9]{6}$/i.test(v)),path+' histogram');
      readings(f.measurements,path+' frame measurements');
    }
    change(c.comparison,path+' comparison');
    if(has(c,'samples')||has(c,'range')){
      need(Array.isArray(c.range)&&c.range.length===2&&c.range.every(time)&&c.range[1]>c.range[0]&&
        Array.isArray(c.samples)&&c.samples.length>=2&&c.samples.length<=12,path+' range');
      for(const point of c.samples){
        shape(point,['seconds','measurements','change'],path+' sample');
        need(time(point.seconds),path+' seconds');
        readings(point.measurements,path+' sequence');
        change(point.change,path+' change');
      }
    }
  }
  function resolve({id,config}){
    const row=index().get(id);
    if(!row)return {};
    const pos=config.index;
    if(row.facts)return {row,note:row.facts[pos],game:row.game};
    const eg=row.examples?.[pos];
    if(typeof eg==='string'){
      const g=index().get('games/'+eg);
      return {row,note:row.observations?.[eg]||g,game:g?.title};
    }
    return {row,note:eg,game:eg?.game};
  }
  function validate(data,publicOnly=false){
    bounded(data,'brief');
    need(encoder.encode(JSON.stringify(data)).length<=MAX,'file size (4 MiB maximum)');
    shape(data,['v','route','items','draft'],'brief');
    const destination=({page,id})=>['designer','guide','games','reference','labs'].includes(page)&&typeof id==='string'&&
      (!id||(page==='labs'?scenes(id):page==='games'?index().has('profile/'+id):page==='guide'&&index().has(id)));
    shape(data.route,['page','id'],'route',['returnTo']);
    need(data.v===1&&destination(data.route),'version or destination');
    if(has(data.route,'returnTo')){
      const back=data.route.returnTo;
      shape(back,['page','id'],'return route',['focus','pageNumber','filters']);
      need(destination(back)&&(!has(back,'focus')||['search','detail','results','brief','goal','library','stage'].includes(back.focus))&&
        (!has(back,'pageNumber')||integer(back.pageNumber,100000)),'return destination');
      if(has(back,'filters'))need(Array.isArray(back.filters)&&back.filters.length<=16&&
        back.filters.every(id=>index().has(id)),'return filters');
    }
    need((data.draft===null||(!publicOnly&&obj(data.draft)))&&Array.isArray(data.items)&&data.items.length<=2048,'draft or item count');
    const seen=new Set();
    data.items.forEach((item,i)=>{
      const p='items['+i+']';
      shape(item,['kind','id','revision','config'],p);
      need(typeof item.id==='string'&&obj(item.config),p);
      if(item.kind==='lab')experiment(item,p);
      else if(item.kind==='sample'&&!publicOnly)sample(item,p);
      else{
        const obs=item.kind==='observation';
        need(item.revision===1&&(obs||item.kind==='term'),p+' type or version');
        shape(item.config,obs?['index']:[],p+'.config');
        const {row,note}=resolve(item);
        need(row&&(obs?integer(item.config.index)&&note:!row.facts),p+' catalog selection');
      }
      const k=key(item);
      need(!seen.has(k),p+' duplicate');
      seen.add(k);
    });
    return data;
  }
  const envelope=(items,draft=null,page='designer',id='')=>({v:1,route:{page,id},items,draft});
  function fragment(data){
    const encoded=prefix+encodeURIComponent(JSON.stringify(validate(data,true)));
    need(encoded.length<=4096,'link length');
    return encoded;
  }
  function readLink(){
    if(!location.hash.startsWith(prefix))return null;
    need(location.hash.length<=4096,'link length');
    return validate(JSON.parse(decodeURIComponent(location.hash.slice(prefix.length))),true);
  }
  const labLink=item=>'../labs/index.html'+fragment(envelope([item],null,'labs',item.id));
  async function readFile(file){
    need(file.size<=MAX,'file size (4 MiB maximum)');
    return validate(JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer())));
  }
  function save(data){
    const blob=new Blob([JSON.stringify(validate(data))],{type:'application/json'});
    const a=document.createElement('a');
    a.href=URL.createObjectURL(blob);
    a.download='game-design-recovery.json';
    a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),30000);
  }
  const measured=ms=>Object.entries(ms).map(([k,m])=>k+' '+m.value+' '+m.unit).join(', ');
  // Resolve labels only from the installed experiment, never from text in a link.
  const descriptors=new Map();
  function readingsFor(item){
    const scene=scenes(item.id);
    if(!descriptors.has(scene)){
      let side;
      try{
        const canvas=document.createElement('canvas');
        canvas.width=384;canvas.height=216;
        side=(scene.createSide?scene:LabStage.adapt(scene)).createSide('A',{},{cpu:true});
        side.reset(scene.presets[0].values,1729);
        side.seek(0);
        descriptors.set(scene,side.render(canvas).metrics.map(({label,unit,precision,provenance})=>({label,unit,precision,provenance})));
      }catch{ return []; }
      finally{ side?.dispose(); }
    }
    return descriptors.get(scene);
  }
  function describe(item){
    const c=item.config;
    if(item.kind==='lab'){
      const s=scenes(item.id),labels=readingsFor(item);
      return {title:s.title,href:labLink(item),labels,lines:[s.question,s.input,
        'Exposure · '+(s.id==='light-15'?'adaptation':'scene default')+' · calibration '+(c.calibration?'on':'off'),
        ...(c.display?['Display '+c.display.size.join(' × ')+' · '+c.display.cadence+' fps · '+c.display.speed+'× playback']:[]),
        ...['A','B'].map(side=>side+' · '+c.sources[side].renderer+' · '+c.sources[side].source.join(' × ')+' · '+c.sources[side].samples+' samples'),
        'Keep '+c.chosen+' at tick '+c.tick+' of 60 Hz, seed '+c.seed+', '+c.grid.join(' × ')+', '+c.sources.A.renderer,
        ...s.controls.map(t=>t.label+' · A '+c.A[t.key]+' / B '+c.B[t.key]+' '+(t.unit||'')),
        ...c.metrics.map(([a,b,d],i)=>(labels[i]?.label||'Reading '+(i+1))+' · '+(labels[i]?.unit||'')+' · '+(c.provenance?.[i]||'provenance unknown')+' · A '+(a??'unknown')+' / B '+(b??'unknown')+' · B minus A '+(d??'unknown')),
        s.limits||'Illustrative simulation.']};
    }
    if(item.kind==='sample'){
      const lines=c.frames.map((f,i)=>'AB'[i]+' '+f.kind+(f.seconds===null?'':' at '+f.seconds+' s')+' · '+measured(f.measurements));
      if(c.comparison)lines.push('Difference · '+measured(c.comparison.measurements)+' '+c.comparison.flags.join(', '));
      for(const r of c.samples||[])lines.push(r.seconds+' s · '+measured(r.measurements)+' '+(r.change?.flags||[]).join(', '));
      return {title:'Local measurement '+item.id.slice(0,8),href:null,lines};
    }
    const {row,note,game}=resolve(item);
    if(item.kind==='observation')return {title:game+' · '+(note.term||row.term),href:note.url,
      lines:[note.observation,note.locator||'Game overview',note.url]};
    return {title:row.term||row.title,href:'../index.html#'+item.id,
      lines:[row.definition||row.observation,row.implementation,row.check||row.tests?.[0]].filter(Boolean)};
  }
  function promptUser(message,actions=[]){
    const d=document.createElement('dialog');
    d.setAttribute('aria-label','Design handoff');
    d.style.cssText='color:#f7f5ff;background:#1c1b25;border:1px solid #c5acff;max-width:min(92vw,34rem);padding:1.4rem;border-radius:10px';
    const text=document.createElement('p');
    text.textContent=message;
    d.append(text);
    for(const [label,fn] of [['Stay',()=>d.close()],...actions]){
      const b=document.createElement('button');
      b.textContent=label;
      b.style.margin='4px';
      b.onclick=()=>{try{fn();}catch(e){text.textContent=e.message;}};
      d.append(b);
    }
    d.onclose=()=>d.remove();
    document.body.append(d);
    d.showModal();
  }
  const designer=()=> (window.guideEvidence?'':'../')+'designer/index.html';
  let departing=false;
  function leave(url){
    departing=true;
    location.assign(url);
  }
  window.addEventListener('pageshow',()=>{departing=false;});
  function transfer(items,draft=null){
    const data=validate(envelope(items,draft));
    const publicItems=items.filter(t=>t.kind!=='sample');
    let link;
    try{link=fragment(envelope(publicItems));}catch{link=null;}
    const next=()=>leave(designer()+link);
    if(link&&draft===null&&items.length===publicItems.length){next();return;}
    const actions=[['Export recovery JSON',()=>save(data)]];
    if(link)actions.push(['Continue with '+publicItems.length+' public items',next]);
    promptUser((link?String(items.length-publicItems.length)+' private measurements and any draft text stay out of links. ':
      'This selection exceeds the link limit. ')+
      'Export the full draft as plain text JSON and import it in System designer to keep everything. The file can contain private information.',actions);
  }
  function captures(rows=window.labEvidence()){
    const items=[],notes={},history=[];
    for(const r of rows){
      const {A,B,tick,chosen,overlay,camera,calibration,seed,grid,sources}=r;
      const config={A,B,tick,chosen,overlay,camera,calibration,seed,grid,sources};
      const item={kind:'lab',id:r.id,revision:r.revision,config};
      try{
        need(r.schema===2&&A&&B,'saved comparison');
        need(r.step===1/60,'saved timestep');
        config.step=r.step;
        if(r.display)config.display=r.display;
        config.provenance=r.metrics.map(m=>m.provenance);
        config.metrics=r.metrics.map(m=>[m.A,m.B,m.delta]);
        experiment(item,'saved comparison');
      }catch{
        // Never replay obsolete inputs against the current model or include
        // their raw text in a link. Keep the known measurements in the file.
        const {notes='',...details}=r;
        const raw=JSON.stringify(details);
        // Preserve long historical payloads in bounded UTF-8 fields. The
        // overall 4 MiB envelope and record count limits still apply.
        if(encoder.encode(raw).length<=16384&&encoder.encode(notes).length<=16384)
          history.push({details:raw,notes});
        else {
          const parts=JSON.stringify(r).match(/[\s\S]{1,4000}/gu);
          parts.forEach((part,i)=>history.push({details:part,
            notes:'Historical record '+(history.length-i+1)+', part '+(i+1)+' of '+parts.length+'. Join details in order.'}));
        }
        continue;
      }
      if(r.notes)notes[key(item)]=r.notes;
      items.push(item);
    }
    const draft={};
    if(Object.keys(notes).length)draft.notes=notes;
    if(history.length)draft.history=history;
    return [items,Object.keys(draft).length?draft:null];
  }
  function reviewItems(items){
    if(items.length)promptUser('This link contains '+items.length+' public selections. Preview them in System designer before merging.',[
      ['Review in designer',()=>protect(designer()+fragment(envelope(items)))]]);
  }
  window.Handoff=Object.freeze({transfer,validate,key,save,readFile,readLink,describe,labLink,captures,reviewItems,
    catalog:()=>Array.from(index(),([id,r])=>({id,title:r.term||r.title})).filter(r=>r.id.startsWith('names/')||r.id.startsWith('mechanics/'))});
  function selection(){
    if(window.labEvidence)return captures();
    if(window.gameEvidence)return [window.gameEvidence(),null];
    if(window.guideEvidence)return window.guideEvidence();
    if(window.referenceSelections)return window.referenceSelections();
    throw Error('The source tool is unavailable. Restore its files and reload.');
  }
  function exportSelection(){save(envelope(...selection()));}
  const dirty=()=>!departing&&(window.guideDirty||window.referenceDirty?.()||window.labDirty?.()||window.gameEvidence?.().length>0);
  function protect(url){
    if(!dirty()){leave(url);return;}
    promptUser('Edits on this page may be lost. Export recovery JSON first to keep your selections and notes. The file contains plain text. Import it in System designer.',[
      ['Export recovery JSON',exportSelection],['Leave without saving',()=>leave(url)]]);
  }
  const button=document.getElementById('send-design');
  if(button){
    button.addEventListener('click',()=>{
      try{transfer(...selection());}catch(e){promptUser(e.message);}
    });
    const recover=document.createElement('button'), open=document.createElement('button');
    recover.textContent='Export recovery JSON';
    open.textContent='Import in designer';
    recover.type=open.type='button';
    recover.title='This plain text file can contain private measurements and notes.';
    recover.onclick=()=>{try{exportSelection();}catch(e){promptUser(e.message);}};
    open.onclick=()=>protect(designer()+'#import');
    button.after(recover,open);
    window.addEventListener('beforeunload',e=>{
      if(dirty()){e.preventDefault();e.returnValue=true;}
    });
    document.addEventListener('click',e=>{
      const a=e.target.closest('a');
      if(!a||!dirty()||e.defaultPrevented||e.ctrlKey||e.metaKey||e.shiftKey||a.target||
          a.hasAttribute('download')||a.getAttribute('href')?.startsWith('#'))return;
      e.preventDefault();
      protect(a.href);
    });
  }
  if(window.guideEvidence||window.referenceSelections){
    const page=window.guideEvidence?'guide':'reference';
    function routePage(){
      if(!location.hash.startsWith(prefix))return;
      try{
        const {route,items}=readLink();
        need(route.page===page,'destination');
        if(items.length)reviewItems(items);
        else if(page==='guide')window.showGuideRoute(route.id);
        else document.querySelector('#library').scrollIntoView();
      }catch(e){
        const warning=document.querySelector(page==='guide'?'#notice':'#status');
        if(warning)warning.textContent='Could not read link. '+e.message;
      }
    }
    window.addEventListener('hashchange',routePage);
    routePage();
  }
  if(window.restoreLab){
    const restore=()=>{
      document.getElementById('profile-return')?.remove();
      if(!location.hash.startsWith(prefix))return;
      try{
        const {route,items}=readLink();
        need(route.page==='labs'&&items.length<=1&&(!items.length||
          (items[0].kind==='lab'&&items[0].id===route.id)),'lab destination');
        const back=route.returnTo;
        if(back?.page==='games'&&back.id) {
          const title=index().get('profile/'+back.id).game;
          const area=document.createElement('div'), link=document.createElement('a');
          area.id='profile-return';
          link.href='../profiles/index.html#'+back.id;
          link.textContent='Open '+title+' profile';
          if(history.length===1) {
            const close=document.createElement('button');
            close.textContent='Close lab tab and return to Games';
            close.onclick=()=>window.close();
            area.append(close,' ');
          }
          area.append(link);
          document.querySelector('main').prepend(area);
        }
        const item=items[0];
        window.restoreLab(route.id,item?{step:1/60,...item.config,revision:item.revision}:undefined);
      }catch(e){promptUser(e.message);}
    };
    window.addEventListener('hashchange',restore);
    restore();
  }
})();
