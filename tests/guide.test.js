// Optional browser integration suite. See docs/guide.md for setup.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const {pathToFileURL} = require('node:url');
const path = require('node:path');
const fs = require('node:fs');
const os = require('node:os');
const url = pathToFileURL(path.join(__dirname,'../index.html')).href;

test('every bundled glossary citation round-trips exactly',()=>{
  const vm=require('node:vm');
  const root=path.join(__dirname,'..');
  const bundled=vm.runInNewContext(fs.readFileSync(path.join(root,'web/catalog.js'),'utf8')+
    '\nguideData.names');
  const entries=new Map(bundled.map(row=>[row.term,row.examples||[]]));
  const folder=path.join(root,'vocabulary/evidence');
  const offsets=new Map();
  for(const file of fs.readdirSync(folder).filter(f=>f.endsWith('.json')).sort()){
    for(const {term,...note} of JSON.parse(fs.readFileSync(path.join(folder,file),'utf8'))){
      const index=offsets.get(term)||0;
      assert.deepEqual({...entries.get(term)?.[index]},note,term+' citation '+index);
      offsets.set(term,index+1);
    }
  }
  for(const [term,notes] of entries)assert.equal(notes.length,offsets.get(term)||0,term);
});

const options = {
  skip: !process.env.GUIDE_CHROME && 'Set GUIDE_CHROME and make playwright-core available to run this suite'
};
async function offlineGuide(t) {
  const browser = await require('playwright-core').chromium.launch({executablePath:process.env.GUIDE_CHROME});
  t.after(()=>browser.close());
  const page = await browser.newPage({offline:true,viewport:{width:1366,height:850}});
  const errors = [];
  page.on('pageerror',e=>errors.push(e.message));
  page.on('request',r=>{ if(/^https?:/.test(r.url())) errors.push('Requested '+r.url()); });
  page.setDefaultTimeout(4000);
  return {page,errors};
}

test('exact editions and promoted worked plans survive lookup and export',options,async t=>{
  const {page,errors}=await offlineGuide(t);
  await page.goto(url);
  for(const [title,sequel] of [['Portal','Portal 2'],['The Last of Us','The Last of Us Part II']]){
    await page.fill('input',title);
    assert.equal(await page.textContent('article h2'),title);
    assert.ok((await page.textContent('article')).includes('Glossary examples'));
    await page.fill('input',sequel);
    assert.equal(await page.textContent('article h2'),sequel);
  }
  await page.goto(url+'#mechanics/tick-throw');
  await page.reload();
  await page.locator('article [data-key="mechanics/shimmy"]').first().click();
  assert.equal(await page.textContent('article h2'),'Shimmy');
  await page.locator('article [data-key="mechanics/recovery"]').first().click();
  assert.ok(await page.locator('article details [data-key="mechanics/tick-throw"]').count());
  await page.goto(url+'#names/behavior-tree');
  await page.reload();
  await page.locator('article [data-key="mechanics/behavior-tree"]').first().click();
  const plan=await page.evaluate(()=>guideData.mechanics.find(r=>r.id==='behavior-tree').plan);
  const article=await page.textContent('article');
  await page.click('#pick');
  await page.click('#brief');
  const brief=await page.inputValue('#preview');
  for(const text of [plan.question,...plan.options,...plan.steps,...plan.tests,...plan.interrupts]){
    assert.ok(article.includes(text),text);
    assert.ok(brief.includes(text),text);
  }
  assert.deepEqual(errors,[]);
});

test('game links keep their observation on screen and in the saved brief',options,async t=>{
  const {page,errors}=await offlineGuide(t);
  await page.goto(url);
  await page.fill('input','Portal');
  assert.equal(await page.textContent('article h2'),'Portal');
  await page.click('article [data-key="names/surround-sound"]');
  assert.equal(await page.inputValue('input'),'');
  assert.deepEqual(await page.locator('article .example strong').allTextContents(),['Portal']);
  const text=await page.textContent('article .example p');
  const citation=await page.getAttribute('article .example a','href');
  const other=await page.evaluate(()=>guideData.names.find(r=>r.term==='Surround sound')
    .examples.find(e=>e.game!=='Portal').url);
  await page.click('#pick');
  await page.reload();
  await page.click('#brief');
  const brief=await page.inputValue('#preview');
  assert.ok(brief.includes(text) && brief.includes(citation));
  assert.ok(!brief.includes(other));
  assert.deepEqual(errors,[]);
});

test('deep links are bounded and a selected machine stays in the brief',options,async t => {
  const {page,errors}=await offlineGuide(t);
  await page.goto(url+'#names/linguistic-testing');
  assert.equal(await page.textContent('article h2'),'Linguistic testing');
  assert.ok(await page.locator('button.result').count()<=40);
  await page.fill('input','Indoor Soccer (set 1)');
  await page.click('[data-tab="names"]');
  await page.locator('button.result').first().click();
  await page.click('#pick');
  await page.fill('input','2020 Super Baseball (set 1)');
  for (let i=0;i<2;i++) {
    await page.click('#brief');
    const brief=await page.inputValue('#preview');
    assert.match(brief,/Game examples[\s\S]+Indoor Soccer \(set 1\)/);
    assert.doesNotMatch(brief,/2020 Super Baseball/);
    await page.reload();
  }
  assert.deepEqual(errors,[]);
});

test('offline field guide, Motion Lab and brief handoff', options, async t => {
  const {page,errors}=await offlineGuide(t);
  await page.goto(url);
  const search = async (query,expected) => {
    await page.fill('input',query);
    assert.equal(await page.textContent('article h2'),expected);
  };
  await search('Foot IK','Foot IK');
  assert.match(await page.textContent('.eyebrow'),/Glossary/);
  assert.match(await page.textContent('article'),/inspect both soles/);
  const [total,covered]=await page.evaluate(()=>{
    const terms=guideData.names.filter(row=>row.definition);
    return [terms.length,terms.filter(row=>row.examples?.length).length];
  });
  assert.equal(await page.textContent('#covered'),
    covered.toLocaleString('en-US')+' of '+total.toLocaleString('en-US')+' glossary terms covered');
  assert.match(await page.textContent('#totals'),new RegExp('^'+(total-covered).toLocaleString('en-US')+' missing'));
  await page.click('#pick');
  await page.click('#brief');
  assert.match(await page.inputValue('#preview'),/Compare — Foot locking/);
  await page.click('#items button');
  await page.fill('#goal','');
  await page.click('#close');
  await page.click('article [data-key="names/foot-locking"]');
  assert.equal(await page.textContent('article h2'),'Foot locking');
  await page.click('#samples button:text("God rays")');
  assert.equal(await page.textContent('article h2'),'Light shafts');
  await page.click('article [data-key="names/volumetric-lighting"]');
  assert.equal(await page.textContent('article h2'),'Volumetric lighting');
  assert.match(await page.textContent('article'),/How to check/);
  assert.match(await page.getAttribute('article a:text("Engine reference")','href'),/^https:\/\/dev\.epicgames\.com\//);
  await page.click('#pick');
  await page.click('#brief');
  assert.equal(await page.inputValue('#goal'),'God rays');
  await page.fill('#limits','No bloom. Keep volumetric lighting.');
  assert.doesNotMatch(await page.inputValue('#preview'),/Conflict/);
  await page.fill('#limits','');
  assert.match(await page.inputValue('#preview'),/Glossary — Volumetric lighting/);
  assert.match(await page.inputValue('#preview'),/Check — Look across the beam/);
  assert.match(await page.inputValue('#preview'),/Compare — Volumetric fog, Light shafts, Bloom/);
  await page.click('#items button');
  await page.fill('#goal','');
  await page.click('#close');
  await search('visible flashlight beam','Volumetric lighting');
  await search('light beams in fog','Volumetric lighting');
  await search('volumetriclighting','Volumetric lighting');
  await search('godrays','Light shafts');
  await page.click('#pick');
  await page.click('#brief');
  await page.fill('#limits','no godrays');
  assert.match(await page.inputValue('#preview'),/Conflict — Light shafts/);
  await page.click('#items button');
  await page.fill('#goal','');
  await page.fill('#limits','');
  await page.click('#close');
  await search('DOF','Depth of field');
  await search('the bulb itself should glow','Emissive material');
  await search('soft halo around headlights','Bloom');
  await page.click('#pick');
  await page.click('#brief');
  for(const constraint of ['no bloom','avoid bloom effect','show the beam without a halo']) {
    await page.fill('#limits',constraint);
    assert.match(await page.inputValue('#preview'),/Conflict — Bloom/);
    assert.doesNotMatch(await page.inputValue('#preview'),/raise bloom/i);
  }
  await page.fill('#limits','');
  assert.match(await page.inputValue('#preview'),/raise bloom/i);
  await page.click('#items button');
  await page.fill('#goal','');
  await page.click('#close');
  await search('actor dormancy','Network dormancy');
  await search('Celeste','Celeste');
  assert.match(await page.getAttribute('article a','href'),/^https:\/\//);
  await search('Land heavily without losing speed','Landing recovery');
  await page.click('#pick');
  await page.click('article a.btn');
  assert.equal(await page.textContent('#tabs [aria-pressed=true]'),'Land');
  await page.click('.product');
  await page.click('#brief');
  assert.match(await page.inputValue('#preview'),/no braking/);
  await page.fill('#goal','Never slow on landing unless fast or high');
  assert.equal(await page.inputValue('#mode'),'ask');
  await page.fill('#goal','Short hops should keep momentum but big jumps should slow me down');
  assert.equal(await page.inputValue('#mode'),'only-high');
  assert.match(await page.inputValue('#preview'),/## Deceleration/);
  await page.selectOption('#mode','only-high');
  await page.fill('#limits','no braking');
  assert.match(await page.inputValue('#preview'),/Conflict/);
  await page.selectOption('#mode','pose');
  await page.fill('#limits','no animation blending');
  assert.match(await page.inputValue('#preview'),/Conflict/);
  await page.selectOption('#mode','slow-low');
  await page.fill('#goal','Slow down on landing unless fast or high');
  await page.fill('#limits','Skip wall jumps');
  assert.equal(await page.inputValue('#mode'),'slow-low');
  const [download] = await Promise.all([page.waitForEvent('download'),page.click('#download')]);
  assert.equal(fs.readFileSync(await download.path(),'utf8'),await page.inputValue('#preview'));
  await page.click('#items button');
  await page.fill('#limits','');
  await page.fill('#goal','');
  await page.click('#close');
  assert.match(await page.textContent('#pick'),/Add/);
  await search('jump-buffering','Jump buffering');
  await page.click('#pick');
  await page.click('#brief');
  await page.fill('#limits','no input buffering');
  assert.match(await page.inputValue('#preview'),/conflict/i);
  assert.doesNotMatch(await page.inputValue('#preview'),/## Input buffering/);
  await page.click('#close');
  await page.fill('input','xyzzyplugh');
  assert.equal(await page.locator('.result').count(),0);
  await page.click('#clear');
  await page.setViewportSize({width:320,height:740});
  await page.click('.result');
  await page.click('article [data-key="mechanics/wall-jump"]');
  assert.equal(await page.textContent('article h2'),'Wall jump');
  await page.click('#back');
  assert.equal(await page.evaluate(()=>document.activeElement.dataset.key),'mechanics/wall-jump');
  assert.equal(await page.evaluate(()=>document.body.scrollWidth),320);
  assert.deepEqual(errors,[]);
});

test('glossary coverage, game search, sources and brief stay specific to each term', options, async t => {
  const first={game:'Café & Snow',kind:'implementation',observation:'Fixture step < 3 frames & stable.',
    url:'https://example.org/demo?a=1&b=2#steps',locator:'Steps & timing, "Contact"',reviewed:'2026-05-12'};
  const second={game:'Celeste',kind:'behavior',observation:'Second fixture observation.',
    url:'https://example.org/demo#contact',locator:'Contact',reviewed:'2026-05-11'};
  const third={...second,kind:'production',observation:'Separate fixture for lighting.',locator:'Lighting'};
  const dir=fs.mkdtempSync(path.join(os.tmpdir(),'guide-fixture-'));
  t.after(()=>fs.rmSync(dir,{recursive:true,force:true}));
  for(const sub of ['web','playground']) fs.mkdirSync(path.join(dir,sub));
  for(const file of ['index.html','web/guide.css','web/guide.js','playground/scene.js','playground/physics.js'])
    fs.copyFileSync(path.join(__dirname,'..',file),path.join(dir,file));
  // Use real entries and replace only the temporary glossary, regardless of published coverage.
  const catalog=fs.readFileSync(path.join(__dirname,'../web/catalog.js'),'utf8');
  const examples={'Foot IK':[first,second],'Foot locking':[],'Volumetric lighting':[third],'Bloom':undefined};
  fs.writeFileSync(path.join(dir,'web/catalog.js'),catalog+`
    guideData.names=guideData.names.filter(r=>${JSON.stringify(Object.keys(examples))}.includes(r.term));
    for(const r of guideData.names) r.examples=${JSON.stringify(examples)}[r.term];
    guideData.names.push({term:'Candidate fixture',request:'Try it',topic:'Test'});
  `);
  const {page,errors}=await offlineGuide(t);
  await page.goto(pathToFileURL(path.join(dir,'index.html')).href);
  await page.click('[data-tab="names"]');
  assert.ok(await page.isVisible('#coverage'));
  assert.equal(await page.textContent('#covered'),'2 of 4 glossary terms covered');
  assert.equal(await page.textContent('#totals'),'2 missing · 3 examples · 2 games');
  await page.selectOption('#evidence','with');
  assert.deepEqual(await page.locator('.result strong').allTextContents(),['Foot IK','Volumetric lighting']);
  await page.fill('input','cafe snow');
  assert.equal(await page.locator('.result').count(),1);
  assert.equal(await page.textContent('.result .titles'),'Café & Snow · Celeste');
  assert.equal(await page.textContent('#covered'),'2 of 4 glossary terms covered');
  assert.equal(await page.locator('.example').count(),2);
  for(const [i,e] of [first,second].entries()) {
    const block=page.locator('.example').nth(i);
    assert.equal(await block.locator('a').getAttribute('href'),e.url);
    for(const field of [e.game,e.kind,e.observation,e.locator,e.reviewed])
      assert.ok((await block.textContent()).includes(field),field);
  }
  await page.click('#pick');
  await page.click('#brief');
  const brief=await page.inputValue('#preview');
  for(const field of [...Object.values(first),...Object.values(second)]) assert.ok(brief.includes(field),field);
  assert.ok(!brief.includes(third.observation));
  await page.fill('#limits','No foot IK');
  assert.ok(!(await page.inputValue('#preview')).includes(first.url));
  await page.click('#close');
  await page.click('article [data-key="names/foot-locking"]');
  assert.equal(await page.inputValue('#evidence'),'all');
  assert.match(await page.textContent('article'),/No verified game example/);
  await page.fill('input','Celeste');
  assert.equal(await page.textContent('article h2'),'Celeste');
  await page.click('article [data-key="names/volumetric-lighting"]');
  assert.match(await page.textContent('.example'),/production/);
  assert.match(await page.textContent('article'),/Engine reference/);
  await page.setViewportSize({width:320,height:740});
  await page.click('#back');
  await page.selectOption('#evidence','missing');
  assert.deepEqual(await page.locator('.result strong').allTextContents(),['Bloom','Foot locking']);
  assert.equal(await page.textContent('[data-tab="names"] b'),'2');
  assert.equal(await page.evaluate(()=>document.body.scrollWidth),320);
  await page.fill('input','xyzzyplugh');
  await page.click('#reset');
  assert.equal(await page.inputValue('#evidence'),'all');
  assert.equal(await page.locator('.result').count(),5);
  await page.fill('input','cafesnow');
  await page.click('.result');
  assert.ok(!(await page.isVisible('#coverage')));
  assert.equal(await page.textContent('article h2'),'Foot IK');
  assert.equal(await page.evaluate(()=>document.body.scrollWidth),320);
  assert.deepEqual(errors,[]);
});
