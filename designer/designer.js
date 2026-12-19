(() => {
  'use strict';
  const $=id=>document.getElementById(id);
  const dialog=document.querySelector('dialog');
  const node=(tag,text='')=>{
    const el=document.createElement(tag);
    el.textContent=text;
    return el;
  };
  function button(label,fn,name) {
    const el=node('button',label);
    if(name) el.setAttribute('aria-label',name);
    el.onclick=fn;
    return el;
  }
  function group(type,...children) {
    const el=node('div');
    el.className=type;
    el.append(...children);
    return el;
  }
  function warn(message) { $('warning').textContent=message; }
  function report(message) { $('status').textContent=message; }
  if(!window.Handoff) {
    warn('Restore web/handoff.js and the bundled catalogs, then reload to recover your brief.');
    $('recovery').append(button('Retry',()=>location.reload()));
    return;
  }
  const store='gamedev.designer.v1', historyStack=[];
  let data=Design.blank(), saved=null, baseline=null, blocked=false, damaged=false, dirty=false, editing=null;
  let terms=[], pendingLink='', onCancel=null;
  function focus(id) {
    const el=$(id);
    if(!el) return;
    const section=el.closest('details');
    if(section) section.open=true;
    el.focus();
  }
  function close() {
    onCancel=null;
    dialog.close();
  }
  function cancel() {
    if(onCancel) onCancel();
    close();
  }
  dialog.oncancel=e=>{e.preventDefault();cancel();};
  function show(title,content,actions,cancelFn=null,back='Cancel') {
    onCancel=cancelFn;
    $('title').textContent=title;
    $('body').replaceChildren(...content);
    $('error').textContent='';
    const stay=button(back,cancel);
    $('options').replaceChildren(stay,...actions);
    if(!dialog.open) dialog.showModal();
    stay.focus();
    dialog.scrollTop=0;
  }
  function download(value,type,name) {
    const link=node('a');
    link.href=URL.createObjectURL(new Blob([value],{type}));
    link.download=name;
    link.click();
    setTimeout(()=>URL.revokeObjectURL(link.href),30000);
  }
  function exportJSON(value=data) {
    try { Handoff.save(value); }
    catch(e) { (dialog.open?$('error'):$('warning')).textContent=e.message; }
  }
  function previous() {
    $('recovery').replaceChildren();
    if(baseline) $('recovery').append(button('Export previous local save',()=>{
      if(damaged) download(baseline,'application/json','original-designer-save.json');
      else exportJSON(saved);
    }));
    if(damaged) $('recovery').append(button('Retry after restoring files',()=>location.reload()));
  }
  function state() {
    dirty=JSON.stringify(data)!==JSON.stringify(saved||Design.blank());
    $('state').textContent=blocked||damaged?'Session only'+(dirty?' · Edited':''):dirty?'Edited':saved?'Saved':'New draft';
    $('undo').disabled=!historyStack.length;
    $('save').disabled=damaged;
  }
  function readStore() {
    try { return localStorage.getItem(store); }
    catch { blocked=true; return baseline; }
  }
  function restore() {
    baseline=readStore();
    if(baseline) {
      try {
        saved=Design.load(JSON.parse(baseline));
        data=structuredClone(saved);
      } catch(e) {
        damaged=true;
        warn('Local save preserved. Restore missing packs or export the original. '+e.message);
        previous();
      }
    }
    try { terms=Handoff.catalog(); }
    catch(e) { warn('Restore the guide catalog and reload. '+e.message); }
  }
  function stale(pending) {
    const latest=readStore();
    if(latest===baseline) return false;
    try {
      const current=latest?Design.load(JSON.parse(latest)):Design.blank();
      stage(current,'Another tab changed the local save. Review it before continuing.',false,
        {revision:latest,ancestor:saved||Design.blank(),pending});
    } catch(e) { warn('Could not read changed save. Export your draft before retrying. '+e.message); }
    return true;
  }
  function save() {
    if(damaged || stale()) return;
    try {
      const value=JSON.stringify(Design.load(data));
      localStorage.setItem(store,value);
      if(localStorage.getItem(store)!==value) throw Error('Read-back mismatch.');
      blocked=false;
      baseline=value;
      saved=structuredClone(data);
      $('recovery').replaceChildren();
      labHistory();
      warn('');
      report('Local save verified.');
    } catch {
      blocked=true;
      warn('Local save failed. Export your session as JSON before leaving.');
      previous();
    }
    state();
  }
  function remember() {
    historyStack.push(data);
    if(historyStack.length>20) historyStack.shift();
  }
  function change(fn,target,message='') {
    try {
      const candidate=structuredClone(data);
      fn(candidate);
      const validated=Design.load(candidate);
      remember();
      data=validated;
      render();
      report(message);
      if(target) focus(target);
      return true;
    } catch(e) {
      const message=e.message+' Export the current valid draft as JSON and retry.';
      if(dialog.open) $('error').textContent=message;
      else warn(message);
      return false;
    }
  }
  function refresh() {
    const result=Design.inspect(data), n=result.errors.length;
    $('issues').replaceChildren();
    document.querySelectorAll('[aria-invalid]').forEach(el=>{
      el.removeAttribute('aria-invalid');
      el.removeAttribute('aria-describedby');
      $(el.id+'-error')?.remove();
    });
    for(const {field,message} of result.errors) {
      const el=$(field), link=node('a',message);
      link.href='#'+field;
      link.onclick=e=>{e.preventDefault();focus(field);};
      $('issues').append(link);
      if(!el || el.hasAttribute('aria-invalid')) continue;
      const note=node('p',message);
      note.id=field+'-error';
      note.className='invalid';
      el.setAttribute('aria-invalid','true');
      el.setAttribute('aria-describedby',note.id);
      el.after(note);
    }
    for(const warning of result.warnings) $('issues').append(node('p',warning));
    $('issues').append(node('p','Review prose and game behavior manually. Only structured conditions are checked.'));
    $('issue-count').textContent=n+' blocking · '+result.warnings.length+' open';
    $('ready').textContent=n?'Resolve blocking issues in Review to copy or download.':'Ready to share · Review the assumptions before implementation.';
    $('copy').disabled=$('download').disabled=!!n;
    $('prompt').value=Design.prompt(data,result);
    $('copy-status').textContent='';
    state();
  }
  function field(parent,key,label,options={}) {
    const row=options.row, id=options.id||(row?row.id+'-'+key:key);
    const wrap=node('label',label), list=options.list||Design.enums[key];
    const el=node(list?'select':options.lines?'textarea':'input');
    el.id=id;
    if(list) for(const v of list) el.add(typeof v==='string'?new Option(v,v):new Option(v.title,v.value));
    if(options.lines) el.rows=options.lines;
    if(options.hint) el.placeholder=options.hint;
    const get=d=>row?d[options.name].find(x=>x.id===row.id):options.note?d.notes:d;
    el.value=get(data.draft)[key]??'';
    el.onblur=()=>{editing=null;};
    el.oninput=()=>{
      const candidate=structuredClone(data);
      get(candidate.draft)[key]=el.value;
      try {
        Design.load(candidate);
        if(editing!==el) remember();
        editing=el;
        data=candidate;
        if(key==='guard') guards(row.id);
        refresh();
      } catch(e) {
        el.value=get(data.draft)[key]??'';
        warn(e.message+' Export the current valid draft as JSON and retry.');
      }
    };
    wrap.append(el);
    parent.append(wrap);
    return el;
  }
  function guards(id) {
    const mode=$(id+'-guard').value;
    for(const k of ['metric','min','max','unit','condition'])
      $(id+'-'+k).parentElement.hidden=mode!==(k==='condition'?'Free text':'Range');
  }
  function rows(name) {
    const rules=name==='rules', host=$(name);
    host.replaceChildren();
    for(const row of data.draft[name]) {
      const entry=group('entry',node('h3',(rules?'Transition ':'Check ')+row.id));
      const fields=group('grid');
      const add=(key,label,options)=>field(fields,key,label,{name,row,...options});
      if(rules) {
        for(const [key,label] of Object.entries({owner:'Owner',state:'State',trigger:'Trigger',guard:'Guard',
          metric:'Metric',unit:'Unit',min:'Minimum',max:'Maximum',condition:'Guard description',
          result:'Result',exit:'Exit state',priority:'Priority'})) add(key,label);
      } else {
        const source=data.items.find(item=>Handoff.key(item)===row.source);
        entry.append(node('p',source?'Source · '+source.id+' · '+Handoff.describe(source).title:'Independent check'));
        add('rule','Transition',{list:[{title:'Independent',value:''},...data.draft.rules.map(r=>r.id)]});
        for(const [key,label] of Object.entries({given:'Given',when:'When',then:'Then',conditions:'Test conditions'}))
          add(key,label,{lines:2});
        for(const [key,label] of Object.entries({comparator:'Comparator',threshold:'Threshold',unit:'Unit',confidence:'Threshold status'}))
          add(key,label);
      }
      entry.append(fields,button('Remove '+row.id,()=>change(({draft})=>{
        draft[name]=draft[name].filter(x=>x.id!==row.id);
        if(rules) for(const c of draft.checks) if(c.rule===row.id) c.rule='';
      },rules?'add-rule':'add-check','Removed '+row.id+'. Undo to restore.')));
      host.append(entry);
      if(rules) guards(row.id);
    }
  }
  function appendRow(name,template={}) {
    const rules=name==='rules', id=Design.next(data.draft[name],rules?'R':'C');
    change(({draft})=>draft[name].push({...template,id}),id+(rules?'-owner':'-given'),'Added '+id+'.');
  }
  function draftCheck(item) {
    const source=Handoff.key(item), {title,lines,labels}=Handoff.describe(item);
    if(item.kind==='lab') {
      const c=item.config, side=c.chosen;
      const metric=c.metrics.findIndex(pair=>pair[side==='A'?0:1]!==null);
      if(metric!==-1) {
        const threshold=String(c.metrics[metric][side==='A'?0:1]);
        appendRow('checks',{source,given:'Restore '+title+' with preset '+side+' and seed '+c.seed,
          when:'Seek to tick '+c.tick+' at 60 Hz',then:(labels?.[metric]?.label||'Reading '+(metric+1))+' matches the captured value',
          threshold,unit:labels?.[metric]?.unit??'reading '+(metric+1)+' units',conditions:c.grid.join(' × ')+' grid, '+c.sources[side].renderer+
            '. Confirm units and tolerance before implementation.'});
        return;
      }
    }
    if(item.kind==='sample') {
      const frame=item.config.frames.at(-1);
      const [name,m]=Object.entries(frame.measurements)[0];
      appendRow('checks',{source,given:'A matching region at the same exposure',
        when:'Sample '+(frame.seconds===null?'the still':'at '+frame.seconds+' s'),
        then:'Match '+name+' in the selected region',threshold:String(m.value),unit:m.unit,
        conditions:'Use the same normalized crop and '+item.config.grid.join(' × ')+' grid. Check for cuts and camera motion.'});
      return;
    }
    if(/coyote time|ledge grace/i.test(title)) {
      const first=Design.next(data.draft.checks,'C');
      change(({draft})=>{
        for(const c of Examples.ledge.checks) draft.checks.push({...c,rule:'',source,id:Design.next(draft.checks,'C')});
      },first+'-given','Added a proposed boundary pair.');
      return;
    }
    const observation=(item.kind==='term'?lines.at(-1):lines[0])||title;
    appendRow('checks',{source,given:'A repeatable setup for '+title,
      when:'Replay the same input from the same starting state',
      then:'Reproduce this cue — '+observation,
      conditions:'Run 10 trials with fixed timing. Compare against '+item.id+'.',
      comparator:'≥',threshold:'9',unit:'matching trials out of 10'});
  }
  function removeItem(item,index) {
    const key=Handoff.key(item), count=data.draft.checks.filter(c=>c.source===key).length;
    function remove(drop) {
      if(dialog.open) close();
      change(({items,draft})=>{
        items.splice(index,1);
        delete draft.notes[key];
        if(drop) draft.checks=draft.checks.filter(c=>c.source!==key);
        else for(const c of draft.checks) if(c.source===key) c.source='';
      },'query','Evidence removed. Undo to restore.');
    }
    if(!count) return remove(false);
    show('Remove evidence?',[node('p',count+' linked checks. The source note will also be removed.')],
      [button('Detach reference',()=>remove(false)),button('Remove dependent checks',()=>remove(true))]);
  }
  function evidence() {
    const host=$('items');
    host.replaceChildren();
    $('count').textContent=$('total').textContent=data.items.length;
    if(!data.items.length&&!data.draft.history.length) host.append(node('p','Include terms here or bring observations, samples and lab settings from the other tools.'));
    data.items.forEach((item,i)=>{
      const {title,lines,href}=Handoff.describe(item);
      const entry=group('entry',node('h3','E'+(i+1)+' · '+title),node('p',item.id));
      for(const line of lines) entry.append(node('p',line));
      if(href) {
        const link=node('a',item.kind==='lab'?'Replay lab ↗':'Open source ↗');
        link.href=href;
        link.target='_blank';
        link.rel='noopener noreferrer';
        entry.append(link);
      }
      field(entry,Handoff.key(item),'Private note or hypothesis',{id:'note-'+i,note:true,lines:2});
      const actions=group('actions',button('Draft check',()=>draftCheck(item)));
      for(const [offset,label] of [[-1,'Up'],[1,'Down']]) {
        const b=button(label,()=>change(({items})=>{
          items.splice(i+offset,0,...items.splice(i,1));
        },'note-'+(i+offset),'Moved to position '+(i+offset+1)+'.'),'Move '+title+' '+label.toLowerCase());
        b.disabled=!data.items[i+offset];
        actions.append(b);
      }
      actions.append(button('Remove',()=>removeItem(item,i),'Remove '+title));
      entry.append(actions);
      host.append(entry);
    });
    data.draft.history.forEach((record,i)=>{
      const details=node('details');
      details.append(node('summary','Historical comparison '+(i+1)+' · replay unavailable'),
        node('p',record.details),node('p',record.notes),
        button('Remove',()=>change(({draft})=>draft.history.splice(i,1),'query','Historical comparison removed.'),
          'Remove historical comparison '+(i+1)));
      host.append(details);
    });
  }
  function search() {
    const q=$('query').value.trim().toLowerCase(), host=$('results');
    host.replaceChildren();
    $('matches').textContent='';
    if(!q) return;
    const matches=terms.filter(t=>(t.title+' '+t.id).toLowerCase().includes(q));
    matches.sort((a,b)=>Number(b.title.toLowerCase()===q)-Number(a.title.toLowerCase()===q));
    $('matches').textContent=matches.length+' matches'+(matches.length>8?' · First 8 shown. Refine your search.':'');
    for(const {id,title} of matches.slice(0,8)) {
      const item={kind:'term',id,revision:1,config:{}};
      const included=data.items.some(i=>Handoff.key(i)===Handoff.key(item));
      const b=button(included?'Included':'Include',()=>change(({items,draft})=>{
        items.push(item);
        if(!draft.goal) draft.goal=goalFor(item);
      },
        'note-'+data.items.length,'Included '+title+'.'),'Include '+title);
      b.disabled=included;
      host.append(group('row',node('span',title),b));
    }
  }
  function render() {
    editing=null;
    function fields(host,keys) {
      $(host).replaceChildren();
      for(const key of keys) field($(host),key,Design.labels[key],{
        lines:['goal','preserve','states','assumptions'].includes(key)||data.draft[key].includes('\n')?2:0,
        hint:{goal:'Help late jumps clear narrow gaps',preserve:'Jump height and fall speed',states:'Grounded, Falling, Rising'}[key]
      });
    }
    fields('intent',['goal','preserve']);
    fields('scope',['exclusions','target','inputs','resources','tuning','tuneMin','tuneMax','tuneUnit','interactions','recovery','feedback','accessibility','assumptions']);
    fields('state-fields',['states']);
    fields('verification',['performance','rollback']);
    rows('rules');
    rows('checks');
    evidence();
    search();
    refresh();
  }
  function clearLink() {
    if(pendingLink && location.hash===pendingLink) history.replaceState(history.state,'',location.href.split('#')[0]);
    pendingLink='';
  }
  function stage(incoming,title='Preview merge',link=false,review=null,verifySource=null) {
    const {revision,ancestor,pending}=review||{revision:baseline,pending:()=>stage(incoming,title,link,null,verifySource)};
    const choices=Object.create(null), content=node('div');
    function draw() {
      const {added,duplicates,conflicts,removed,data:preview}=Design.merge(data,incoming,choices,ancestor);
      content.replaceChildren(node('p',added.length+' additions · '+duplicates.length+' duplicates · '+conflicts.length+' conflicts'));
      if(ancestor) {
        for(const [k,label] of Object.entries(Design.labels)) {
          if(preview.draft[k]!==data.draft[k]) content.append(node('p',label+' · '+(preview.draft[k]||'Cleared in another tab')));
        }
        for(const k of Object.keys(data.draft.notes)) if(data.draft.notes[k]&&!preview.draft.notes[k])
          content.append(node('p','A private note was cleared in another tab.'));
      }
      if(removed.length) content.append(node('p','Remove · '+removed.join(', ')));
      if(added.length) content.append(node('p','Add · '+added.join(', ')));
      if(duplicates.length) content.append(node('p','Already included · '+duplicates.join(', ')));
      for(const item of incoming.items) {
        const info=Handoff.describe(item);
        content.append(node('p',info.title+' — '+(info.lines[0]||item.id)));
        const note=incoming.draft.notes[Handoff.key(item)];
        if(note) content.append(node('p','Incoming note · '+note));
      }
      for(const row of [...incoming.draft.rules,...incoming.draft.checks]) {
        const details=node('details');
        details.append(node('summary',row.id+' · '+(row.result||row.then||'Incomplete row')),
          node('p',JSON.stringify(row,null,2)));
        content.append(details);
      }
      for(const [key,label] of Object.entries(Design.labels)) {
        if(incoming.draft[key] && !data.draft[key]) content.append(node('p',label+' · '+incoming.draft[key]));
      }
      const format=value=>value===undefined?'Deleted':typeof value==='string'?value:JSON.stringify(value,null,2);
      for(const record of incoming.draft.history) {
        const details=node('details');
        details.append(node('summary','Historical comparison · missing metadata unknown, replay unavailable'),
          node('p',record.details),node('p',record.notes));
        content.append(details);
      }
      for(const {path,a,b} of conflicts) {
        const label=node('label',path), select=node('select');
        for(const [key,text] of Object.entries({local:'Keep local',incoming:'Use incoming',both:'Keep both'}))
          if(key!=='both'||(path!=='Evidence order'&&a!==undefined&&b!==undefined)) select.add(new Option(text,key));
        select.value=choices[path]||'local';
        select.onchange=()=>{
          choices[path]=select.value;
          if(path.startsWith('rules.')) {
            draw();
            Array.from(content.querySelectorAll('select')).find(el=>el.dataset.path===path)?.focus();
          }
        };
        select.dataset.path=path;
        label.append(select);
        content.append(group('entry',node('p','Local · '+format(a)),node('p','Incoming · '+format(b)),label));
      }
      content.append(node('p','Keep both appends alternate text or assigns a fresh row ID. Save locally after review, or undo to restore the previous draft.'));
    }
    draw();
    show(title,[content],[button('Confirm merge',()=>{
      if(verifySource&&!verifySource()) {
        close();
        warn('Saved comparisons changed. Review the latest comparisons before importing.');
        return;
      }
      if(readStore()!==revision) {
        close();
        // Carry only the original import across revisions. A superseded save
        // must never become a standalone import or reset the saved baseline.
        if(!stale(pending)) pending?.();
        return;
      }
      const {data:candidate}=Design.merge(data,incoming,choices,ancestor);
      if(!change(x=>Object.assign(x,candidate),null,'Merged into your session. Save locally or export JSON.')) return;
      close();
      if(link) clearLink();
      if(data.draft.rules.length) $('transitions').open=true;
      if(data.draft.checks.length) $('acceptance').open=true;
      focus('goal');
      if(review) {
        baseline=revision;
        saved=revision?incoming:null;
        previous();
        state();
        pending?.();
      }
    })],link?clearLink:null);
  }
  function goalFor(item) {
    const {title}=Handoff.describe(item);
    if(item.kind==='lab') return 'Match side '+item.config.chosen+' in '+title+' under the captured conditions.';
    if(item.kind==='sample') return 'Reproduce the measured visual cue in '+title+' under matching conditions.';
    return 'Adapt '+title+' so the player can recognize and repeat the action consistently.';
  }
  function incoming(value,title,link=false,verifySource=null) {
    const candidate=Design.load(value);
    if(!data.draft.goal && !Object.hasOwn(value.draft||{},'goal') && candidate.items.length) {
      candidate.draft.goal=goalFor(candidate.items[0]);
    }
    stage(candidate,title,link,null,verifySource);
  }
  function receive() {
    if(dialog.open) return;
    try {
      const value=Handoff.readLink();
      if(!value) return;
      if(value.route.page!=='designer' || value.route.id) throw Error('Expected a designer destination.');
      pendingLink=location.hash;
      incoming(value,'Review linked evidence',true);
    } catch(e) {
      warn('Cannot import this link. Restore required files and retry. '+e.message);
      $('recovery').append(button('Retry link',receive));
    }
  }
  function legacy() {
    try {
      const old=JSON.parse(sessionStorage.getItem('gamedev.guide.v1'));
      if(!old?.keys?.length && !old?.goal && !old?.limits) return;
      $('recovery').append(button('Review existing guide brief',()=>{
        try {
          const value=Design.blank();
          value.items=(old.keys||[]).map(id=>({id,kind:'term',revision:1,config:{}}));
          value.draft.goal=old.goal??'';
          value.draft.preserve=old.limits??'';
          incoming(value,'Review guide brief');
        } catch(e) { warn('Guide brief unchanged. '+e.message); }
      }));
    } catch { /* Session storage may be isolated from the guide. */ }
  }
  function readComparisons() {
      const prefix='visual-labs.v1.handoff';
      const read=suffix=>JSON.parse(localStorage.getItem(prefix+suffix));
      const combined=read('');
      const byId=new Map();
      if(Array.isArray(combined)) for(const item of combined) if(item?.id) byId.set(item.id,item);
      for(let i=0;i<localStorage.length;i++) {
        const key=localStorage.key(i);
        if(!key?.startsWith(prefix+'.') || key.endsWith('.notes')) continue;
        const id=key.slice(prefix.length+1);
        const row=read('.'+id);
        if(row===false) byId.delete(id);
        else if(row?.id===id) byId.set(id,row);
      }
      return Array.from(byId,([id,row])=>({...row,notes:read('.'+id+'.notes')??row.notes??''}));
  }
  function labHistory() {
    if(blocked) return;
    try {
      if(!readComparisons().length) return;
      $('recovery').append(button('Review saved lab comparisons',()=>{
        try {
          const rows=readComparisons();
          if(!rows.length) { warn('No saved comparisons remain.'); return; }
          const revision=JSON.stringify(rows);
          const unchanged=()=>{
            try { return JSON.stringify(readComparisons())===revision; }
            catch { return false; }
          };
          if(!unchanged()) throw Error('Comparisons changed during review. Retry.');
          const [items,draft]=Handoff.captures(rows);
          const value={...Design.blank(),items,draft};
          incoming(value,'Review saved comparisons',false,unchanged);
        } catch(e) { warn('Saved comparisons unchanged. '+e.message); }
      }));
    } catch(e) {
      warn('Could not read saved comparisons. Open Visual Labs to recover them. '+e.message);
    }
  }
  $('save').onclick=async ()=>{
    if($('save').hasAttribute('aria-busy')) return;
    $('save').setAttribute('aria-busy','true');
    try {
      // Serialize the revision comparison, write and read-back across tabs.
      await navigator.locks.request(store,{mode:'exclusive'},save);
    } catch {
      blocked=true;
      warn('Could not lock this draft for saving. Export your session as JSON before leaving.');
      previous();
      state();
    } finally { $('save').removeAttribute('aria-busy'); }
  };
  $('export').onclick=()=>exportJSON();
  $('import').onclick=()=>$('file').click();
  $('file').onchange=async e=>{
    const file=e.target.files[0];
    e.target.value='';
    if(!file) return;
    try {
      const value=await Handoff.readFile(file);
      if(dialog.open) return warn('Finish the open preview and import the file again.');
      incoming(value,'Preview merge');
    } catch(err) { warn('Import rejected. Your draft is unchanged. '+err.message+' Check required packs and retry.'); }
  };
  $('undo').onclick=()=>{
    if(!historyStack.length) return;
    data=historyStack.pop();
    render();
    report('Previous draft restored.');
  };
  $('examples').onclick=()=>show('Choose an editable example',[
    node('p','Preview the proposed rules and tests before adding them to your brief.'),
    ...Object.entries(Examples).map(([name,draft])=>group('entry',node('p',draft.goal),
      button(name==='ledge'?'Late jump':'Drill vent',()=>incoming({...Design.blank(),draft},'Preview example'))))
  ],[]);
  $('add-rule').onclick=()=>appendRow('rules');
  $('add-check').onclick=()=>appendRow('checks');
  $('example-rule').onclick=()=>{
    const id=Design.next(data.draft.rules,'R');
    change(({draft})=>{
      const states=new Set(draft.states.split(/[,\n]/).map(s=>s.trim()).filter(Boolean));
      draft.states=[...states.add('Falling').add('Rising')].join(', ');
      draft.rules.push({...Examples.ledge.rules[0],id});
    },id+'-owner');
  };
  $('query').oninput=search;
  $('brief').onclick=()=>focus('query');
  $('jump').onclick=()=>{
    $('preview').open=true;
    $('preview').querySelector('summary').focus();
    $('preview').scrollIntoView();
  };
  $('edit').onclick=()=>{
    for(const key of ['details','transitions','acceptance']) $(key).open=true;
    focus('exclusions');
  };
  $('copy').onclick=async()=>{
    const value=$('prompt').value;
    try {
      await navigator.clipboard.writeText(value);
      $('copy-status').textContent='Copied prompt, including any evidence notes.';
    } catch {
      $('prompt').focus();
      $('prompt').select();
      $('copy-status').textContent='Text selected. Use your device’s Copy command.';
    }
  };
  $('download').onclick=()=>download($('prompt').value,'text/markdown;charset=utf-8','system-design.md');
  const wide=matchMedia('(min-width:1000px)');
  $('preview').open=wide.matches;
  wide.onchange=()=>{ $('preview').open=wide.matches; };
  $('preview').ontoggle=()=>{
    if(!$('preview').open && $('preview').contains(document.activeElement))
      $('preview').querySelector('summary').focus();
  };
  $('preview').onkeydown=e=>{
    if(e.key==='Escape' && !wide.matches) {
      $('preview').open=false;
      $('preview').querySelector('summary').focus();
    }
  };
  window.addEventListener('beforeunload',e=>{
    if(dirty) { e.preventDefault(); e.returnValue=true; }
  });
  document.addEventListener('click',e=>{
    const a=e.target.closest('a');
    if(!dirty || !a || a.target || a.getAttribute('href').startsWith('#') || e.ctrlKey || e.metaKey || e.shiftKey) return;
    e.preventDefault();
    show('Leave this draft?',[node('p','Your edits have not been saved locally. Recovery JSON includes all notes as plain text.')],
      [button('Export recovery JSON',()=>exportJSON()),button('Leave without saving',()=>{
        close();
        dirty=false;
        location.assign(a.href);
      })],null,'Stay');
  });
  window.addEventListener('hashchange',receive);
  dialog.addEventListener('close',()=>{
    if(location.hash.startsWith('#gdt1=') && location.hash!==pendingLink) receive();
  });
  restore();
  render();
  legacy();
  labHistory();
  receive();
  if(location.hash==='#import'){
    report('Select Import JSON to preview your recovery file.');
    $('import').focus();
  }
})();
