// Same optional offline Chrome setup as guide.test.js. Each case uses an isolated context.
const {test}=require('node:test');
const assert=require('node:assert/strict');
const {pathToFileURL}=require('node:url');
const path=require('node:path');
const fs=require('node:fs');
const url=pathToFileURL(path.resolve(__dirname,'../designer/index.html')).href;
const options={skip:!process.env.GUIDE_CHROME && 'Set GUIDE_CHROME and provide playwright-core.'};
const term={kind:'term',id:'mechanics/coyote-time',revision:1,config:{}};
const brief=(draft,items=[])=>({v:1,route:{page:'designer',id:''},items,draft});
async function click(p,name) {
  await p.getByRole('button',{name,exact:true}).click();
  if(name==='Save locally') await p.waitForSelector('#save:not([aria-busy])');
}
const upload=(p,data)=>p.setInputFiles('#file',{name:'draft.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(data))});
async function open(t,{blocked=false,width=1280,hash=''}={}) {
  const browser=await require('playwright-core').chromium.launch({executablePath:process.env.GUIDE_CHROME});
  const context=await browser.newContext({offline:true,viewport:{width,height:840},reducedMotion:'reduce'});
  const p=await context.newPage();
  const errors=[];
  p.on('pageerror',e=>errors.push(e.message));
  p.on('request',r=>{if(/^https?:/.test(r.url())) errors.push(r.url());});
  t.after(async()=>{await browser.close(); assert.deepEqual(errors,[]);});
  p.setDefaultTimeout(3500);
  if(blocked) await p.addInitScript(()=>{
    Object.defineProperty(window,'localStorage',{get(){throw Error('blocked');}});
    Object.defineProperty(navigator,'clipboard',{value:null});
  });
  await p.goto(url+hash);
  return p;
}
test('example, inclusive overlap, precedence, dangling exit, prose and range validation',options,async t=>{
  const p=await open(t);
  await click(p,'Try an example');
  await click(p,'Late jump');
  await click(p,'Confirm merge');
  assert.equal(await p.isEnabled('#copy'),true);
  await p.fill('#R2-min','5');
  assert.match(await p.textContent('#issues'),/R1 and R2.*5…5 ticks/);
  assert.equal(await p.isDisabled('#download'),true);
  await p.fill('#R2-priority','1');
  assert.equal(await p.isEnabled('#copy'),true);
  await p.fill('#R2-exit','Space');
  await p.click('#issues a');
  assert.equal(await p.evaluate(()=>document.activeElement.id),'R2-exit');
  await p.fill('#R2-exit','Falling');
  await p.fill('#R2-max','4');
  assert.match(await p.textContent('#issues'),/Maximum/);
  await p.selectOption('#R2-guard','Free text');
  await p.fill('#R2-condition','If falling fast');
  await p.fill('#R2-priority','');
  assert.match(await p.inputValue('#prompt'),/may overlap/);
  await p.fill('#R1-result','');
  assert.equal(await p.isDisabled('#copy'),true);
  assert.equal(await p.isEnabled('#export'),true);
});
test('session only, search, detach, undo, keyboard preview, plain copy fallback and dirty departure',options,async t=>{
  const p=await open(t,{blocked:true,width:320});
  assert.match(await p.textContent('#state'),/Session only/);
  await p.fill('#goal','A late jump still works');
  await p.fill('#query','coyote time');
  await click(p,'Include Coyote time');
  await p.fill('#note-0','private <img src=x onerror=alert(1)>');
  await click(p,'Draft check');
  assert.match(await p.inputValue('#C2-when'),/tick 6/);
  await p.fill('#C1-given','Modified condition');
  assert.match(await p.inputValue('#note-0'),/private/);
  await click(p,'Remove Coyote time');
  await click(p,'Detach reference');
  assert.equal(await p.textContent('#count'),'0');
  await click(p,'Undo');
  assert.equal(await p.textContent('#count'),'1');
  assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
  assert.equal(await p.locator('#preview').evaluate(el=>el.open),false);
  await p.focus('#preview summary');
  await p.keyboard.press('Enter');
  await click(p,'Copy prompt');
  assert.equal(await p.locator('#prompt').evaluate(el=>el.selectionEnd===el.value.length),true);
  await p.keyboard.press('Escape');
  assert.equal(await p.evaluate(()=>document.activeElement===document.querySelector('#preview summary')),true);
  await p.click('nav a');
  assert.equal(await p.evaluate(()=>document.activeElement.textContent),'Stay');
  await p.keyboard.press('Escape');
  assert.equal(await p.inputValue('#goal'),'A late jump still works');
  assert.equal(await p.locator('img').count(),0);
});
test('link staging, save, recovery download, duplicate and conflicting notes, reject malformed draft',options,async t=>{
  const p=await open(t,{hash:'#gdt1='+encodeURIComponent(JSON.stringify(brief(null,[term])))});
  assert.equal(await p.textContent('#count'),'0');
  await click(p,'Confirm merge');
  assert.equal(p.url(),url);
  await p.fill('#goal','Local goal');
  await p.fill('#note-0','Local note');
  await click(p,'Save locally');
  await p.reload();
  assert.equal(await p.textContent('#state'),'Saved');
  const event=p.waitForEvent('download');
  await click(p,'Export JSON');
  const value=JSON.parse(fs.readFileSync(await (await event).path(),'utf8'));
  value.draft.goal='Incoming goal';
  value.draft.notes[Object.keys(value.draft.notes)[0]]='Other';
  await upload(p,value);
  await p.waitForSelector('dialog[open]');
  assert.match(await p.textContent('#body'),/1 duplicates · 2 conflicts/);
  await click(p,'Cancel');
  assert.equal(await p.inputValue('#goal'),'Local goal');
  await upload(p,value);
  await p.locator('dialog select').first().selectOption('both');
  await p.locator('dialog select').last().selectOption('incoming');
  await click(p,'Confirm merge');
  assert.equal(await p.inputValue('#goal'),'Incoming goal');
  assert.match(await p.inputValue('#note-0'),/Local note.*\n.*Other/);
  await click(p,'Undo');
  assert.equal(await p.inputValue('#note-0'),'Local note');
  await upload(p,brief({rules:[{id:'R1',guard:'hack'}]}));
  await p.waitForFunction(()=>document.getElementById('warning').textContent.includes('rules[0].guard'));
  await p.fill('#goal','é'.repeat(8193));
  assert.equal(await p.inputValue('#goal'),'Local goal');
});
test('stale local save re-preview, duplicate transition remaps checks, write failure leaves both exports',options,async t=>{
  const p=await open(t);
  await click(p,'Try an example');
  await click(p,'Drill vent');
  await click(p,'Confirm merge');
  await click(p,'Save locally');
  await upload(p,brief({goal:'New',rules:[{id:'R1',owner:'Pilot'}],checks:[{id:'C2',rule:'R1'}]}));
  await p.waitForSelector('dialog[open]');
  await p.evaluate(()=>{const key='gamedev.designer.v1', value=JSON.parse(localStorage.getItem(key));
    value.draft.goal='Other tab';localStorage.setItem(key,JSON.stringify(value));});
  await click(p,'Confirm merge');
  assert.match(await p.textContent('#title'),/Another tab/);
  await click(p,'Confirm merge');
  await p.locator('dialog select').last().selectOption('both');
  await click(p,'Confirm merge');
  assert.equal(await p.inputValue('#C2-rule'),'R2');
  await p.evaluate(()=>{Storage.prototype.setItem=()=>{throw Error('quota');};});
  await click(p,'Save locally');
  assert.match(await p.textContent('#state'),/Session only/);
  assert.equal(await p.getByText('Export previous local save').isVisible(),true);
  assert.equal(await p.isEnabled('#export'),true);
});

test('offline lab handoff keeps zero, distinct configurations, chosen side and replay link',options,async t=>{
  const source={renderer:'canvas',fallback:false,source:[384,216],samples:1};
  const item={kind:'lab',id:'movement',revision:1,config:{
    A:{speed:280,gravity:690,accel:525},B:{speed:325,gravity:430,accel:125},tick:0,chosen:'B',seed:1729,
    grid:[384,216],sources:{A:source,B:source},metrics:[[0,1,1],[0,0,0],[0,0,0],[0,0,0]],overlay:false,camera:{},calibration:false
  }};
  const p=await open(t);
  await upload(p,brief(null,[item,{...item,config:{...item.config,tick:1}}]));
  await click(p,'Confirm merge');
  assert.equal(await p.textContent('#count'),'2');
  assert.match(await p.inputValue('#prompt'),/tick 0.*seed 1729/);
  const replay=await p.locator('#items a').first().getAttribute('href');
  assert.match(replay,/labs\/index.html#gdt1=/);
  assert.deepEqual(JSON.parse(decodeURIComponent(replay.split('=')[1])).items[0],item);
  await p.locator('#items button').filter({hasText:'Draft check'}).first().click();
  assert.equal(await p.inputValue('#C1-threshold'),'1');
  assert.match(await p.inputValue('#C1-given'),/preset B/);
  assert.equal(await p.inputValue('#C1-unit'),'px');
  await p.getByRole('button',{name:'Move Movement down'}).first().click();
  assert.match(await p.inputValue('#prompt'),/C1 · E2/);
  await click(p,'Undo');
  assert.match(await p.inputValue('#prompt'),/C1 · E1/);
});
test('legacy guide draft is opt-in, hash cancellation leaves no changes and broken save remains recoverable',options,async t=>{
  const p=await open(t);
  const key='gamedev.designer.v1';
  await p.evaluate(key=>{
    sessionStorage.setItem('gamedev.guide.v1',JSON.stringify({keys:['mechanics/coyote-time'],goal:'Old guide',limits:'Keep gravity'}));
    localStorage.setItem(key,'broken');
  },key);
  await p.reload();
  assert.equal(await p.isDisabled('#save'),true);
  await click(p,'Review existing guide brief');
  await click(p,'Confirm merge');
  assert.equal(await p.inputValue('#preserve'),'Keep gravity');
  await p.evaluate(value=>location.hash='#gdt1='+encodeURIComponent(JSON.stringify(value)),brief(null,[term]));
  await click(p,'Cancel');
  assert.equal(await p.inputValue('#goal'),'Old guide');
  assert.equal(await p.evaluate(key=>localStorage.getItem(key),key),'broken');
  assert.equal(await p.isVisible('#recovery button'),true);
});


test('lab history honors per-scene deletion and explicit empty notes without fabricating missing settings',options,async t=>{
  const p=await open(t);
  await p.evaluate(()=>{
    const key='visual-labs.v1.handoff';
    localStorage.setItem(key,JSON.stringify([{id:'movement',timeSeconds:2,notes:'old'},{id:'combat',notes:'deleted'}]));
    localStorage.setItem(key+'.combat','false');
    localStorage.setItem(key+'.movement',JSON.stringify({id:'movement',timeSeconds:0,notes:'stale'}));
    localStorage.setItem(key+'.movement.notes','""');
  });
  await p.reload();
  await click(p,'Review saved lab comparisons');
  await click(p,'Confirm merge');
  const value=(await p.inputValue('#prompt')).split('### Historical comparison').pop().split('## Proposed rules')[0];
  assert.match(value,/missing metadata unknown/);
  assert.match(value,/"timeSeconds":0/);
  assert.doesNotMatch(value,/stale|deleted|old/);
  assert.equal(await p.evaluate(()=>localStorage.getItem('visual-labs.v1.handoff.combat')),'false');
});

test('a scoped profile observation and sampled frame produce independent editable checks',options,async t=>{
  const p=await open(t);
  const game=JSON.parse(fs.readFileSync(path.join(__dirname,'../profiles/games.json'),'utf8'))[0];
  const observation={kind:'observation',id:'profile/'+game.appid,revision:1,config:{index:0}};
  const sample={kind:'sample',id:'99999999-3333-4444-8888-222222222222',revision:1,config:{
    grid:[32,32],cueIds:['beam'],comparison:null,temporal:false,
    frames:[{source:'11111111-3333-4444-8888-222222222222',kind:'video',width:320,height:240,seconds:0,
      rect:{x:0,y:0,w:1,h:1},measurements:{mean:{value:0.42,unit:'fraction'}},histogram:Array(10).fill(0),palette:[]}]
  }};
  await upload(p,brief(null,[observation,sample]));
  await click(p,'Confirm merge');
  const prompt=await p.inputValue('#prompt');
  assert.ok(prompt.includes(game.facts[0].locator));
  assert.match(prompt,/at 0 s/);
  await p.getByText('Draft check',{exact:true}).first().click();
  await p.getByText('Draft check',{exact:true}).last().click();
  assert.ok((await p.inputValue('#C1-then')).includes(game.facts[0].observation));
  assert.equal(await p.inputValue('#C2-threshold'),'0.42');
  assert.equal(await p.inputValue('#C2-unit'),'fraction');
  await click(p,'Edit details');
  await p.fill('#tuneMin','9');
  await p.fill('#tuneMax','2');
  await p.fill('#tuneUnit','ms');
  assert.equal(await p.isDisabled('#copy'),true);
  await p.fill('#tuneMax','12');
  assert.equal(await p.isEnabled('#copy'),true);
});
test('uncertain guards cannot hide a later typed conflict and field IDs stay unique',options,async t=>{
  const p=await open(t);
  const common={owner:'Pilot',state:'Land',trigger:'Jump',exit:'Air',guard:'Range',metric:'delay',unit:'ticks'};
  const rules=[{...common,id:'R1',guard:'Free text',condition:'during storm',result:'gust'},
    {...common,id:'R2',min:'1',max:'4',result:'leap'},
    {...common,id:'R3',min:'4',max:'7',result:'stay'}];
  await upload(p,brief({goal:'Jump',states:'Land, Air',rules}));
  await click(p,'Confirm merge');
  assert.match(await p.textContent('#issues'),/R2 and R3.*4…4/);
  assert.equal(await p.isDisabled('#copy'),true);
  assert.equal(await p.locator('[id=states]').count(),1);
});
test('cleared private notes and goals stay cleared during stale-tab recovery',options,async t=>{
  const p=await open(t);
  const k=await p.evaluate(item=>Handoff.key(item),term);
  await upload(p,brief({goal:'Private experiment',notes:{[k]:'Private note'}},[term]));
  await click(p,'Confirm merge');
  await click(p,'Save locally');
  await p.evaluate(()=>{
    const key='gamedev.designer.v1', data=JSON.parse(localStorage.getItem(key));
    data.draft.notes={};data.draft.goal='';
    localStorage.setItem(key,JSON.stringify(data));
  });
  await click(p,'Save locally');
  assert.match(await p.textContent('#body'),/cleared in another tab/i);
  await click(p,'Confirm merge');
  assert.equal(await p.inputValue('#goal'),'');
  assert.equal(await p.inputValue('#note-0'),'');
  await click(p,'Save locally');
  assert.doesNotMatch(await p.evaluate(()=>localStorage.getItem('gamedev.designer.v1')),/Private/);
});
test('stale saves respect deleted rows on either side and flag simultaneous changes',options,async t=>{
  const p=await open(t);
  const results=await p.evaluate(item=>{
    const base=Design.blank(), k=Handoff.key(item);
    base.items.push(item);
    base.draft.notes[k]='private';
    base.draft.rules.push({...Design.rule,id:'R1'});
    base.draft.checks.push({...Design.check,id:'C1',rule:'R1',source:k});
    const cleared=Design.blank(), edited=structuredClone(base);
    edited.draft.notes[k]='concurrent note';
    edited.draft.rules[0].result='concurrent result';
    edited.draft.checks[0].then='concurrent observation';
    const saved=(a,b)=>Design.load(Design.merge(a,b,{},base).data);
    const preview=Design.merge(edited,cleared,{},base);
    const choices=Object.fromEntries(preview.conflicts.map(c=>[c.path,'incoming']));
    return [saved(base,cleared),saved(cleared,base),preview.conflicts.length,
      Design.load(Design.merge(edited,cleared,choices,base).data),cleared];
  },term);
  assert.equal(results[2],3);
  for(const i of [0,1,3])assert.deepEqual(results[i],results[4]);
});

test('successive stale previews discard obsolete private data and resume only the original import',options,async t=>{
  const p=await open(t);
  const revise=goal=>p.evaluate(({item,goal})=>{
    const data=Design.blank();
    if(goal) {
      data.draft.goal=goal;
      data.items=[item];
      data.draft.notes[Handoff.key(item)]='Private note';
    }
    localStorage.setItem('gamedev.designer.v1',JSON.stringify(data));
  },{item:term,goal});
  for(const importing of [false,true]) {
    await p.fill('#goal','Base');
    await click(p,'Save locally');
    if(importing) await upload(p,brief({target:'Pending import'}));
    await revise('Private goal');
    await click(p,importing?'Confirm merge':'Save locally');
    assert.match(await p.textContent('#body'),/Private note/);
    await revise('');
    await click(p,'Confirm merge');
    assert.doesNotMatch(await p.textContent('#body'),/Private/);
    await click(p,'Confirm merge');
    if(importing) {
      assert.equal(await p.textContent('#title'),'Preview merge');
      await click(p,'Confirm merge');
      assert.equal(await p.inputValue('#target'),'Pending import');
    }
    assert.equal(await p.isVisible('dialog'),false);
    assert.equal(await p.textContent('#count'),'0');
    assert.equal(await p.inputValue('#goal'),'');
    assert.doesNotMatch(await p.inputValue('#prompt'),/Private/);
    assert.equal(await p.textContent('#state'),importing?'Edited':'Saved');
    assert.doesNotMatch(await p.evaluate(()=>localStorage.getItem('gamedev.designer.v1')),/Private|Pending/);
  }
});

test('other-tab order applies automatically and concurrent orders require a choice',options,async t=>{
  const p=await open(t);
  const items=await p.evaluate(()=>Handoff.catalog().slice(0,3).map(({id})=>({kind:'term',id,revision:1,config:{}})));
  await upload(p,brief({},items));
  await click(p,'Confirm merge');
  await click(p,'Save locally');
  const rotate=()=>p.evaluate(()=>{
    const key='gamedev.designer.v1', data=JSON.parse(localStorage.getItem(key));
    data.items.push(data.items.shift());
    localStorage.setItem(key,JSON.stringify(data));
  });
  const order=()=>p.locator('#items h3 + p').allTextContents();
  await rotate();
  await click(p,'Save locally');
  await click(p,'Confirm merge');
  const [a,b,c]=items.map(i=>i.id);
  assert.deepEqual(await order(),[b,c,a]);
  await p.locator('#items button[aria-label$=" down"]').first().click();
  await rotate();
  await click(p,'Save locally');
  const choice=p.locator('dialog select[data-path="Evidence order"]');
  assert.deepEqual(await choice.locator('option').allTextContents(),['Keep local','Use incoming']);
  await choice.selectOption('incoming');
  await click(p,'Confirm merge');
  assert.deepEqual(await order(),[c,a,b]);
});

test('lab history is refreshed at preview and invalidated before confirmation',options,async t=>{
  const p=await open(t), key='visual-labs.v1.handoff.movement';
  const put=(seconds,note)=>p.evaluate(([key,timeSeconds,notes])=>{
    localStorage.setItem(key,JSON.stringify({id:'movement',timeSeconds}));
    localStorage.setItem(key+'.notes',JSON.stringify(notes));
  },[key,seconds,note]);
  await put(123,'stale-private');
  await p.reload();
  await click(p,'Save locally');
  await put(456,'fresh-note');
  await click(p,'Review saved lab comparisons');
  assert.match(await p.textContent('dialog'),/456/);
  assert.doesNotMatch(await p.textContent('dialog'),/123|stale-private/);
  await p.evaluate(key=>localStorage.setItem(key,'false'),key);
  await click(p,'Confirm merge');
  assert.match(await p.textContent('#warning'),/changed/);
  assert.doesNotMatch(await p.inputValue('#prompt'),/fresh-note|stale-private/);
});

test('other-tab insertions retain their positions',options,async t=>{
  const p=await open(t);
  assert.equal(await p.evaluate(()=>{
    const base=Design.blank();
    const [a,b,c]=Handoff.catalog().slice(0,3).map(({id})=>({kind:'term',id,revision:1,config:{}}));
    base.items=[a,b];
    const incoming={...base,items:[c,a,b]};
    const concurrent=Design.merge({...base,items:[b,a]},incoming,{},base).data;
    return JSON.stringify(Design.merge(base,incoming,{},base).data.items)===JSON.stringify(incoming.items)&&
           JSON.stringify(concurrent.items)===JSON.stringify([c,b,a]);
  }),true);
});

test('two saves from the same baseline serialize and require reconciliation',options,async t=>{
  const first=await open(t),second=await first.context().newPage();
  await second.goto(url);
  const pair=[first,second];
  await Promise.all(pair.map((p,i)=>p.fill('#goal','Local choice '+i)));
  await Promise.all(pair.map(p=>p.evaluate(()=>document.querySelector('#save').onclick())));
  const titles=await Promise.all(pair.map(p=>p.isVisible('dialog')));
  assert.equal(titles.filter(Boolean).length,1);
  const dialog=pair[titles.indexOf(true)].locator('dialog');
  assert.match(await dialog.textContent(),/Another tab/);
  assert.match(await dialog.textContent(),/Local choice 0/);
  assert.match(await dialog.textContent(),/Local choice 1/);
});
