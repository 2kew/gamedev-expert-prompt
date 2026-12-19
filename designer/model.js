// Data-only draft operations. Invalid designs remain editable and recoverable.
const Design = (() => {
  'use strict';
  const labels = {
    goal:'Goal', preserve:'Keep unchanged', exclusions:'Out of scope', target:'Engine & platform',
    inputs:'Inputs', resources:'Resources', tuning:'Tuning parameter or notes', interactions:'Interactions',
    tuneMin:'Tuning minimum', tuneMax:'Tuning maximum', tuneUnit:'Tuning unit',
    recovery:'Failure & recovery', feedback:'Feedback', accessibility:'Accessibility',
    assumptions:'Assumptions & uncertainty', states:'States (one per line or comma-separated)',
    performance:'Performance target', rollback:'Rollback'
  };
  const rule = {
    id:'', owner:'', state:'', trigger:'', guard:'Always', metric:'', unit:'', min:'', max:'',
    condition:'', result:'', exit:'', priority:''
  };
  const check = {
    id:'', source:'', rule:'', given:'', when:'', then:'', conditions:'', comparator:'=',
    threshold:'', unit:'', confidence:'Proposed'
  };
  const enums = {
    guard:['Always','Range','Free text'], comparator:['=','<','≤','≥','>'],
    confidence:['Proposed','Confirmed']
  };
  const text = Object.fromEntries(Object.keys(labels).map(k=>[k,'']));
  const blank = () => ({v:1,route:{page:'designer',id:''},items:[],draft:{...text,notes:{},history:[],rules:[],checks:[]}});
  const plain = o => o && typeof o==='object' && !Array.isArray(o);
  const bytes = new TextEncoder();
  function requireThat(ok, path, reason) {
    if(!ok) throw Error(path+' — '+reason);
  }
  function validateText(value,path) {
    requireThat(typeof value==='string' && bytes.encode(value).length<=16384,path,'expected text up to 16 KiB');
  }
  function validateKeys(o,allowed,path) {
    requireThat(plain(o),path,'expected an object');
    for(const k of Object.keys(o)) requireThat(Object.hasOwn(allowed,k),path+'.'+k,'unsupported field');
  }
  function load(envelope) {
    Handoff.validate(envelope);
    const data=blank(), d=data.draft, raw=envelope.draft??{};
    validateKeys(raw,{...d,order:[]},'draft');
    data.items=envelope.items.slice();
    const items=new Map(data.items.map(i=>[Handoff.key(i),i]));
    if(raw.order!==undefined) {
      requireThat(Array.isArray(raw.order) && new Set(raw.order).size===items.size &&
        raw.order.length===items.size && raw.order.every(k=>items.has(k)),'draft.order','expected all evidence keys once');
      data.items=raw.order.map(k=>items.get(k));
    }
    for(const key of Object.keys(labels)) if(Object.hasOwn(raw,key)) {
      validateText(raw[key],'draft.'+key);
      d[key]=raw[key];
    }
    if(raw.notes!==undefined) {
      requireThat(plain(raw.notes),'draft.notes','expected an object');
      for(const [key,note] of Object.entries(raw.notes)) {
        requireThat(items.has(key),'draft.notes','unknown evidence key');
        validateText(note,'draft.notes.'+items.get(key).id);
        d.notes[key]=note;
      }
    }
    if(raw.history!==undefined) {
      requireThat(Array.isArray(raw.history)&&raw.history.length<=2048,'draft.history','expected up to 2048 comparisons');
      d.history=raw.history.map((record,i)=>{
        const path='draft.history['+i+']';
        validateKeys(record,{details:'',notes:''},path);
        validateText(record.details,path+'.details');
        validateText(record.notes,path+'.notes');
        return {details:record.details,notes:record.notes};
      });
    }
    const ids=new Set();
    for(const [name,schema] of Object.entries({rules:rule,checks:check})) {
      if(!Object.hasOwn(raw,name)) continue;
      const path='draft.'+name;
      requireThat(Array.isArray(raw[name]) && raw[name].length<=2048,path,'expected up to 2048 rows');
      d[name]=raw[name].map((row,i)=>{
        const p=path+'['+i+']';
        validateKeys(row,schema,p);
        for(const [k,v] of Object.entries(row)) {
          validateText(v,p+'.'+k);
          if(enums[k]) requireThat(enums[k].includes(v),p+'.'+k,'unknown option');
        }
        requireThat(/^[a-zA-Z][\w-]{0,63}$/.test(row.id||'') && !ids.has(row.id),p+'.id','missing, invalid or duplicate ID');
        ids.add(row.id);
        if(row.source) requireThat(items.has(row.source),p+'.source','unknown evidence key');
        if(row.rule) requireThat(d.rules.some(r=>r.id===row.rule),p+'.rule','unknown transition');
        return {...schema,...row};
      });
    }
    Handoff.validate(data);
    return data;
  }
  function next(rows,prefix,other=[]) {
    const used=new Set([...rows,...other].map(r=>r.id));
    let n=1;
    while(used.has(prefix+n)) n++;
    return prefix+n;
  }
  const norm = s=>s.trim().toLowerCase();
  const number = s=>/^[+-]?(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?$/i.test(s.trim()) && Number.isFinite(Number(s));
  function inspect({draft:d}) {
    const errors=[],warnings=[];
    const error=(field,message)=>errors.push({field,message});
    if(!d.goal.trim()) error('goal','Describe the change and player outcome.');
    if(d.tuneMin || d.tuneMax || d.tuneUnit) {
      if(!number(d.tuneMin)) error('tuneMin','Enter a finite tuning minimum.');
      if(!number(d.tuneMax)) error('tuneMax','Enter a finite tuning maximum.');
      if(+d.tuneMin>+d.tuneMax) error('tuneMax','Tuning maximum must be at least the minimum.');
      if(!d.tuneUnit.trim()) error('tuneUnit','Specify the tuning unit.');
    }
    for(const [k,message] of Object.entries({
      target:'Confirm the engine and platform.', performance:'Set a performance budget.',
      recovery:'Specify recovery from failure.',rollback:'Agree on a rollback plan.'
    })) if(!d[k].trim()) warnings.push(message);
    if(!d.checks.length) warnings.push('Add a boundary or failure check.');
    const states=new Set(d.states.split(/[,\n]/).map(norm).filter(Boolean));
    const groups=new Map();
    for(const r of d.rules) {
      const issue=(field,message)=>error(r.id+'-'+field,r.id+' · '+message);
      for(const field of ['owner','state','trigger','result','exit']) {
        if(!r[field].trim()) issue(field,'Enter '+field+'.');
        else if(['state','exit'].includes(field) && !states.has(norm(r[field]))) issue(field,'Unknown '+field+' “'+r[field]+'”. Add it to States.');
      }
      if(r.priority && (!number(r.priority)||!Number.isSafeInteger(+r.priority))) issue('priority','Use a whole priority.');
      if(r.guard==='Free text' && !r.condition.trim()) issue('condition','Describe the guard.');
      if(r.guard==='Range') {
        for(const k of ['metric','unit']) if(!r[k].trim()) issue(k,'Enter '+k+'.');
        for(const k of ['min','max']) if(!number(r[k])) issue(k,'Enter a finite '+k+'.');
        if(+r.min>+r.max) issue('max','Maximum must be at least the minimum.');
      }
      const key=JSON.stringify([norm(r.owner),norm(r.state),norm(r.trigger),+r.priority]);
      const group=groups.get(key)||[];
      for(const a of group) {
        if(norm(a.result)===norm(r.result) && norm(a.exit)===norm(r.exit)) continue;
        const pair=a.id+' and '+r.id;
        if([a.guard,r.guard].includes('Free text') || (a.guard==='Range' && r.guard==='Range' &&
          (norm(a.metric)!==norm(r.metric)||norm(a.unit)!==norm(r.unit)))) {
          warnings.push(pair+' may overlap. Review guards manually.');
          continue;
        }
        const ranges=[a,r].filter(x=>x.guard==='Range');
        const lo=Math.max(...ranges.map(x=>+x.min)), hi=Math.min(...ranges.map(x=>+x.max));
        if(lo<=hi) {
          const where=ranges.length?ranges[0].metric+' '+lo+'…'+hi+' '+ranges[0].unit:'all values';
          error(r.id+'-priority',pair+' give different outcomes at '+where+'. Narrow a guard or set different priorities.');
          break;
        }
      }
      group.push(r);
      groups.set(key,group);
    }
    for(const c of d.checks) {
      for(const k of ['given','when','then','unit']) if(!c[k].trim()) error(c.id+'-'+k,c.id+' · Enter '+k+'.');
      if(!number(c.threshold)) error(c.id+'-threshold',c.id+' · Enter a finite threshold.');
      if(c.confidence==='Proposed') warnings.push(c.id+' threshold needs confirmation.');
    }
    return {errors,warnings};
  }
  function prompt(data,{warnings,errors}) {
    const d=data.draft, lines=['# '+(d.goal||'Describe the change and player outcome')];
    const fields=(...keys)=>keys.forEach(k=>lines.push('- '+labels[k]+' — '+(d[k]||'Open')));
    fields('preserve','exclusions');
    lines.push('','## Evidence');
    if(!data.items.length) lines.push('No sources included.');
    data.items.forEach((item,i)=>{
      const {title,lines:details,href}=Handoff.describe(item);
      lines.push('### E'+(i+1)+' · '+title+' ['+item.id+', rev '+item.revision+']',...details);
      if(href) lines.push('Source — '+href);
      const note=d.notes[Handoff.key(item)];
      if(note) lines.push('Designer note / hypothesis — '+note);
    });
    for(const record of d.history) lines.push('### Historical comparison (missing metadata unknown, replay unavailable)',record.details,record.notes);
    lines.push('','## Proposed rules');
    fields('target','inputs','states','resources','tuning','interactions','recovery','feedback','accessibility');
    if(d.tuneMin || d.tuneMax || d.tuneUnit) lines.push('- Tuning range — '+d.tuneMin+'…'+d.tuneMax+' '+d.tuneUnit);
    for(const r of d.rules) {
      const guard=r.guard==='Range'?r.metric+' in ['+r.min+', '+r.max+'] '+r.unit:
        r.guard==='Always'?'always':r.condition+' (review manually)';
      lines.push('- '+r.id+' · '+r.owner+' / '+r.state+' → '+r.exit+' on '+r.trigger+
        ' if '+guard+' — '+r.result+' (priority '+(r.priority||'0')+')');
    }
    if(d.rules.length) lines.push('Resolve higher priority first. Range boundaries are inclusive.');
    lines.push('','## Acceptance checks');
    for(const c of d.checks) {
      const i=data.items.findIndex(item=>Handoff.key(item)===c.source);
      lines.push('### '+c.id+(c.rule?' · '+c.rule:'')+(i>=0?' · E'+(i+1)+' ['+data.items[i].id+']':''),
        'Given '+c.given, 'When '+c.when, 'Then '+c.then,
        c.confidence+' threshold '+c.comparator+' '+c.threshold+' '+c.unit,
        'Test conditions — '+(c.conditions||'Open'));
    }
    fields('performance','rollback');
    lines.push('','## Assumptions',d.assumptions,...warnings.map(w=>'- '+w));
    if(errors.length) lines.push('','## Unresolved issues',...errors.map(e=>'- '+e.message));
    lines.push('','Make the smallest change that meets the goal. Test boundaries and failures. Report checks run, results and remaining uncertainty.');
    return lines.join('\n');
  }
  // A preview is pure. Recompute with the user's choices on confirmation.
  function merge(local,incoming,choices={},baseline=null) {
    const data=structuredClone(local), d=data.draft, other=incoming.draft;
    const conflicts=[],added=[],duplicates=[],remap=new Map();
    function resolve(path,a,b) {
      conflicts.push({path,a,b});
      return choices[path]||'local';
    }
    function combine(target,k,path) {
      const note=target===d.notes;
      const a=target[k]||'', b=(note?other.notes[k]:other[k])||'';
      if(a===b) return;
      // A blank field in a standalone import has no effect. In another tab's
      // save, compare it to the previous value before deciding it was omitted.
      const prior=(note?baseline?.draft.notes[k]:baseline?.draft[k])||'';
      if(baseline ? b===prior : !b) return;
      const choice=baseline ? (a===prior?'incoming':resolve(path,a,b)) :
        (a?resolve(path,a,b):'incoming');
      if(choice==='incoming') {
        if(note&&!Object.hasOwn(other.notes,k)) delete target[k];
        else target[k]=b;
      }
      if(choice==='both') target[k]=a+(k==='states'?'\n':'\nAlternative — ')+b;
    }
    const removed=[], equal=(a,b)=>Handoff.key(a)===Handoff.key(b);
    // A row missing from one side is a deletion only if it was in the
    // common save. Concurrent edits to a deleted row need an explicit choice.
    const deleted=(path,a,b,prior)=>{
      if(a===undefined && b===undefined) return true;
      if(equal(a??b,prior)) return true;
      const choice=resolve(path,a,b);
      return choice===(a===undefined?'local':'incoming');
    };
    const priorItems=new Map(baseline?.items.map(i=>[Handoff.key(i),i]));
    const from=new Set(incoming.items.map(Handoff.key));
    if(baseline) data.items=data.items.filter((item,i)=>{
      const k=Handoff.key(item);
      if(!priorItems.has(k)||from.has(k)) return true;
      if(!deleted('evidence '+(i+1)+' · '+item.id,d.notes[k]||'',undefined,baseline.draft.notes[k]||'')) return true;
      removed.push(item.id);
      delete d.notes[k];
      return false;
    });
    const keys=new Set(data.items.map(i=>Handoff.key(i)));
    incoming.items.forEach((item,i)=>{
      const k=Handoff.key(item);
      if(!keys.has(k)&&priorItems.has(k)&&deleted('restored '+(i+1)+' · '+item.id,
          undefined,other.notes[k]||'',baseline.draft.notes[k]||'')) return;
      (keys.has(k)?duplicates:added).push(item.id);
      if(!keys.has(k)) {
        data.items.push(item);
        if(Object.hasOwn(other.notes,k)) d.notes[k]=other.notes[k];
      } else combine(d.notes,k,'note '+(i+1)+' · '+item.id);
    });
    if(baseline) {
      // Compare the relative order of surviving evidence only. Insertions
      // and deletions alone aren't competing reorder operations.
      const shared=k=>priorItems.has(k)&&keys.has(k)&&from.has(k);
      const order=value=>value.items.map(Handoff.key).filter(shared);
      const a=order(local), b=order(incoming), prior=order(baseline);
      const names=seq=>seq.map(k=>priorItems.get(k).id+' (#'+(prior.indexOf(k)+1)+')').join(' → ');
      // Merge insertions and permutations separately. Reserve incoming
      // insertion positions, then fill shared slots in the chosen order.
      const useIncoming=equal(a,prior)||(!equal(a,b)&&!equal(b,prior)&&
          resolve('Evidence order',names(a),names(b))==='incoming');
      const kept=new Set(data.items.map(Handoff.key));
      const localOrder=data.items.filter(item=>shared(Handoff.key(item)));
      let i=0, j=0;
      const ordered=incoming.items.filter(item=>kept.has(Handoff.key(item)))
        .map(item=>!useIncoming&&shared(Handoff.key(item))?localOrder[i++]:item);
      data.items=data.items.map(item=>from.has(Handoff.key(item))?ordered[j++]:item);
    }
    const priorHistory=new Set(baseline?.draft.history.map(Handoff.key));
    const incomingHistory=new Set(other.history.map(Handoff.key));
    d.history=d.history.filter(r=>!priorHistory.has(Handoff.key(r))||incomingHistory.has(Handoff.key(r)));
    const seenHistory=new Set(d.history.map(Handoff.key));
    for(const record of other.history) {
      const k=Handoff.key(record);
      if(seenHistory.has(k)) duplicates.push('Historical comparison');
      else if(!priorHistory.has(k)) {
        d.history.push(record);
        added.push('Historical comparison');
        seenHistory.add(k);
      }
    }
    if(baseline) for(const name of ['rules','checks']) {
      const incomingIds=new Set(other[name].map(r=>r.id));
      const prior=new Map(baseline.draft[name].map(r=>[r.id,r]));
      d[name]=d[name].filter(r=>{
        if(incomingIds.has(r.id)||!prior.has(r.id)||
            !deleted(name+'.'+r.id,r,undefined,prior.get(r.id))) return true;
        removed.push(r.id);
        return false;
      });
    }
    for(const k of Object.keys(labels)) combine(d,k,k);
    for(const name of ['rules','checks']) for(const row of other[name]) {
      const b={...row};
      if(remap.has(b.rule)) b.rule=remap.get(b.rule);
      const a=d[name].find(r=>r.id===b.id);
      const prior=baseline?.draft[name].find(r=>r.id===b.id);
      if(!a) {
        if(prior&&deleted(name+'.'+b.id,undefined,b,prior)) continue;
        d[name].push(b); added.push(b.id); continue;
      }
      if(equal(a,b)) { duplicates.push(b.id); continue; }
      if(prior&&equal(prior,b)) continue;
      if(prior&&equal(prior,a)) { Object.assign(a,b); continue; }
      const choice=resolve(name+'.'+b.id,a,b);
      if(choice==='incoming') Object.assign(a,b);
      if(choice==='both') {
        const id=next(d[name],name==='rules'?'R':'C',other[name]);
        if(name==='rules') remap.set(b.id,id);
        d[name].push({...b,id});
      }
    }
    if(baseline){
      const kept=new Set(data.items.map(Handoff.key)), rules=new Set(d.rules.map(r=>r.id));
      for(const c of d.checks){
        if(c.source&&!kept.has(c.source)) c.source='';
        if(c.rule&&!rules.has(c.rule)) c.rule='';
      }
    }
    return {data,conflicts,added,duplicates,removed};
  }
  return {labels,rule,check,enums,blank,load,next,inspect,prompt,merge};
})();
