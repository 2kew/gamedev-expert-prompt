const {test}=require('node:test');
const assert=require('node:assert/strict');
const {pathToFileURL}=require('node:url');
const path=require('node:path');
const fs=require('node:fs');
const url=file=>pathToFileURL(path.resolve(__dirname,'..',file)).href;
const offline={skip:!process.env.GUIDE_CHROME && 'Provide Chrome and playwright-core.'};
const byName=(p,name)=>p.getByRole('button',{name,exact:true});
async function start(t,file){
  const browser=await require('playwright-core').chromium.launch({executablePath:process.env.GUIDE_CHROME});
  const p=await browser.newPage({offline:true,acceptDownloads:true,reducedMotion:'reduce'});
  p.setDefaultTimeout(7500);
  const errors=[];
  p.on('pageerror',e=>errors.push(e.message));
  p.on('request',r=>{if(/^https?:/i.test(r.url()))errors.push(r.url());});
  t.after(async()=>{await browser.close();assert.deepEqual(errors,[]);});
  await p.addInitScript(()=>{
    for(const k of ['sessionStorage','localStorage'])Object.defineProperty(window,k,{get(){throw Error('blocked');}});
  });
  await p.goto(new URL(file,url('index.html')).href);
  return p;
}
async function recover(p){
  const [file]=await Promise.all([p.waitForEvent('download'),p.locator('dialog[aria-label="Design handoff"]').getByText('Export recovery JSON',{exact:true}).click()]);
  const bytes=fs.readFileSync(await file.path());
  await byName(p,'Stay').click();
  p.once('dialog',d=>d.accept());
  await p.goto(url('designer/index.html'));
  await p.setInputFiles('#file',{name:'evidence.json',mimeType:'application/json',buffer:bytes});
  await byName(p,'Confirm merge').click();
  return JSON.parse(bytes);
}

test('public guide link roundtrip, private goal recovery, malformed and oversized fragments',offline,async t=>{
  const p=await start(t,'index.html#mechanics/coyote-time');
  await p.click('#pick');
  await p.click('#brief');
  await p.fill('#goal','A private jump');
  await p.click('#send-design');
  assert.doesNotMatch(p.url(),/private/);
  const json=await recover(p);
  assert.equal(json.items[0].id,'mechanics/coyote-time');
  assert.equal(await p.inputValue('#goal'),'A private jump');
  assert.match(await p.inputValue('#prompt'),/Coyote time/);
  const checks=await p.evaluate(data=>{
    const bad=fn=>{try{fn();return false;}catch{return true;}};
    return [bad(()=>Handoff.validate(data,true)),
      bad(()=>Handoff.validate({...data,items:[...data.items,...data.items]})),
      bad(()=>Handoff.validate({...data,draft:JSON.parse('{"__proto__":{"bad":1}}')})),
      bad(()=>Handoff.validate({...data,items:Array(2049).fill(data.items[0])})),
      bad(()=>Handoff.validate({...data,draft:{goal:'🦋'.repeat(4097)}})),
      bad(()=>Handoff.validate({...data,route:{page:'labs',id:'../no'}}))];
  },json);
  assert.deepEqual(checks,Array(6).fill(true));
});
test('reference sample, cue note and publisher citation survive an offline JSON transfer',offline,async t=>{
  const p=await start(t,'references/index.html#Portal');
  await p.selectOption('#focus','beam');
  await p.locator('#matches button').first().click();
  await p.locator('#sources button').first().click();
  await p.click('#capture');
  await p.fill('#notes','My private scene');
  await p.click('#send-design');
  assert.doesNotMatch(p.url(),/private|frames/);
  const data=await recover(p);
  assert.deepEqual(data.items.map(i=>i.kind).sort(),['observation','sample','term']);
  assert.equal(await p.inputValue('#goal'),'My private scene');
  const prompt=await p.inputValue('#prompt');
  assert.match(prompt,/Light shafts/);
  assert.match(prompt,/Possible technique/);
  assert.match(prompt,/Portal/);
  assert.match(prompt,/Local measurement/);
  assert.doesNotMatch(JSON.stringify(data),/blob:|data:image|file:\/\//);
});
test('a saved experiment opens in designer and replays on the same tick',offline,async t=>{
  const p=await start(t,'labs/index.html#movement');
  await p.click('#step');
  await p.click('#save');
  const [saved]=await p.evaluate(()=>labEvidence());
  await p.click('#send-design');
  await p.waitForURL(/designer\/index\.html#gdt1=/);
  await byName(p,'Confirm merge').click();
  const text=await p.inputValue('#prompt');
  assert.ok(text.includes('tick '+saved.tick));
  assert.match(text,/Height · px · illustrative/);
  const replay=await p.locator('a[href*="labs/index.html#gdt1="]').first().getAttribute('href');
  p.once('dialog',d=>d.accept());
  await p.goto(new URL(replay,p.url()).href);
  await p.click('#save');
  assert.equal(await p.isVisible('#quality'),false);
  assert.equal(JSON.parse(decodeURIComponent(replay.split('=')[1])).items[0].config.step,1/60);
  const [copy]=await p.evaluate(()=>labEvidence());
  assert.equal(copy.tick,saved.tick);
  assert.deepEqual(copy.A,saved.A);
  assert.deepEqual(copy.B,saved.B);
  assert.deepEqual(copy.metrics,saved.metrics);
});
test('legacy comparisons and changed revisions keep their notes without blocking replayable evidence',offline,async t=>{
  const p=await start(t,'labs/index.html#movement');
  await p.click('#save');
  const [items,draft]=await p.evaluate(()=>{
    const [current]=labEvidence();
    return Handoff.captures([{id:'old',notes:'old notes',timeSeconds:0},
      {...current,revision:999,notes:'prior revision'}, {...current,notes:'recent notes'}]);
  });
  assert.equal(items.length,1);
  assert.ok(items[0].config.display);
  assert.ok(items[0].config.provenance.length);
  assert.deepEqual(Object.values(draft.notes),['recent notes']);
  assert.deepEqual(draft.history.map(r=>r.notes),['old notes','prior revision']);
  assert.match(draft.history[0].details,/timeSeconds":0/);
});
test('nine historical notes remain separate from the current replay and survive recovery',offline,async t=>{
  const p=await start(t,'labs/index.html#movement');
  await p.click('#save');
  await p.evaluate(()=>{
    const [current]=labEvidence();
    window.labEvidence=()=>[...Array.from({length:9},(_,i)=>({id:'old-'+i,notes:String(i).repeat(2000)})),current];
  });
  await p.click('#send-design');
  const data=await recover(p);
  assert.equal(data.items.length,1);
  assert.equal(data.draft.history.length,9);
  const prompt=await p.inputValue('#prompt');
  for(let i=0;i<9;i++) assert.ok(prompt.includes(String(i).repeat(2000)));
  assert.match(prompt,/Keep .* at tick/);
});
test('reject contradictory lab sources, step, provenance, count and deltas independently',offline,async t=>{
  const p=await start(t,'labs/index.html#movement');
  await p.click('#save');
  const results=await p.evaluate(()=>{
    const [items]=Handoff.captures();
    return [
      c=>c.step=1/30,c=>c.sources.A.fallback=true,c=>c.sources.B.renderer='webgl2',
      c=>c.sources.A.source=[256,144],c=>c.sources.A.samples=2,c=>c.provenance[0]='measured',
      c=>{c.metrics.pop();c.provenance.pop();},c=>c.metrics[0]=[1,2,777],c=>c.metrics[0]=[null,2,1]
    ].map(edit=>{
      const data={v:1,route:{page:'designer',id:''},items:structuredClone(items),draft:null};
      edit(data.items[0].config);
      try{Handoff.validate(data,true);return 'accepted';}catch(e){return e.message;}
    });
  });
  for(const result of results)assert.match(result,/items\[0\]/);
});
test('Games previews public items and protects session selections on departure',offline,async t=>{
  const data={v:1,route:{page:'games',id:'814380',returnTo:{page:'games',id:'814380',focus:'results'}},
    items:[{kind:'observation',id:'profile/814380',revision:1,config:{index:0}}],draft:null};
  const p=await start(t,'profiles/index.html#gdt1='+encodeURIComponent(JSON.stringify(data)));
  assert.ok(await byName(p,'Review in designer').isVisible());
  await byName(p,'Stay').click();
  await p.locator('#profile [data-key]').first().click();
  await byName(p,'Import in designer').click();
  assert.ok(await byName(p,'Leave without saving').isVisible());
  await byName(p,'Stay').click();
  assert.deepEqual(await p.evaluate(()=>gameEvidence()),data.items);
  data.route.returnTo.focus='../outside';
  await assert.rejects(p.evaluate(d=>Handoff.validate(d,true),data),/return destination/);
});

test('missing step, broken provenance and oversized history preserve valid comparisons',offline,async t=>{
  const p=await start(t,'labs/index.html#movement');
  await p.click('#save');
  const result=await p.evaluate(()=>{
    const [current]=labEvidence(), old=structuredClone(current), bad=structuredClone(current);
    delete old.step;
    bad.metrics[0].provenance='';
    bad.metrics[1].provenance='unknown';
    const large={id:'retired',notes:'🎵'.repeat(5000),payload:'x'.repeat(16384)};
    const [items,draft]=Handoff.captures([old,bad,large,current]);
    Handoff.validate({v:1,route:{page:'designer',id:''},items,draft});
    return [items.length,items[0].config.step,JSON.stringify(large)===draft.history.slice(2).map(h=>h.details).join('')];
  });
  assert.deepEqual(result,[1,1/60,true]);
});
