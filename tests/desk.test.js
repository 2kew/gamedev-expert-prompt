// Optional file:// comparison tests. See docs/guide.md for offline Chrome setup.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const {pathToFileURL} = require('node:url');
const url = pathToFileURL(path.resolve(__dirname,'../labs/index.html')).href;
const options = {skip:!process.env.GUIDE_CHROME && 'Set GUIDE_CHROME and install playwright-core'};

async function desk(t,id,init) {
  const browser = await require('playwright-core').chromium.launch({
    executablePath:process.env.GUIDE_CHROME,args:['--enable-unsafe-swiftshader']
  });
  const errors = [];
  t.after(async () => {
    await browser.close();
    assert.deepEqual(errors,[]);
  });
  const page = await browser.newPage({offline:true,viewport:{width:1280,height:900}});
  page.setDefaultTimeout(8000);
  page.on('pageerror',e => errors.push(e.message));
  page.on('request',r => { if (/^https?:/.test(r.url())) errors.push(r.url()); });
  if (init) await page.addInitScript(init);
  await page.goto(url + '#' + id);
  await page.waitForSelector('#desk');
  return page;
}

test('agent comparison teaches one effect without replacing the saved setup',options,async t => {
  const p = await desk(t,'movement');
  const key = 'visual-labs.v1.movement';
  await p.evaluate(k => localStorage.setItem(k,JSON.stringify({A:{gravity:520},B:{gravity:520}})),key);
  await p.goto(url+'?focus=1#movement');
  assert.equal(await p.isVisible('#browse'),false);
  assert.equal(await p.isVisible('#watch'),true);
  assert.ok((await p.textContent('#watch p')).length>20);
  assert.equal(await p.locator('.views canvas:visible').count(),2);
  assert.match(await p.textContent('[data-profile=A]'),/Spring/);
  await p.click('#tryControls');
  assert.equal(await p.isVisible('#browse'),true);
  assert.equal(await p.isVisible('#watch p'),true);
  assert.equal(await p.isVisible('#controls'),true);
  assert.equal(await p.evaluate(()=>document.activeElement.id),'presetLabel');
  await p.click('#swap');
  await p.click('#moreTools');
  assert.match(await p.textContent('[data-profile=A]'),/Drift/);
  assert.equal(await p.evaluate(k => JSON.parse(localStorage.getItem(k)).A.gravity,key),520);
  await p.setViewportSize({width:375,height:800});
  await p.goto(url+'?focus=1#light-03');
  await p.waitForSelector('#fogChoices');
  assert.equal(await p.locator('.views canvas:visible').count(),2);
  assert.equal(await p.getAttribute('#fogChoices','href'),'fog.html');
  assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth <= innerWidth));
  assert.ok(await p.evaluate(()=>guideData.lessons.length===105 &&
    window.LabScenes.every(scene=>guideData.lessons.some(item=>item.id===scene.id))));
});

test('search, paging, keyboard focus, legacy anchors and paused starts',options,async t => {
  const p = await desk(t,'movement');
  assert.equal(await p.getAttribute('#play','aria-label'),'Play');
  await p.click('#browse');
  assert.ok(await p.evaluate(() => document.activeElement.id === 'search'));
  await p.click('[data-pack=light]');
  assert.equal(await p.locator('#results button').count(),12);
  await p.click('#nextPage');
  assert.equal(await p.locator('#results button').count(),4);
  await p.fill('#search','unknown term 99852');
  assert.match(await p.textContent('#matches'),/No matches/);
  await p.click('#clear');
  await p.fill('#search','god rays');
  await p.press('#search','Enter');
  assert.equal(new URL(p.url()).hash,'#light-01');
  assert.match(await p.textContent('#lock'),/webgl2/);
  await p.click('#browse');
  assert.equal(await p.inputValue('#search'),'god rays');
  await p.press('#search','Escape');
  assert.equal(await p.evaluate(() => document.activeElement.id),'browse');
  await p.click('#experiments a[href="#audio"]');
  await p.waitForSelector('#audioControls');
  assert.equal(await p.getAttribute('#sound','aria-pressed'),'false');
  await p.press('#experiments a[aria-current]','ArrowRight');
  await p.waitForSelector('#experiments a[href="#vfx"][aria-current]');
});

test('mobile view and editing are independent, locked pairs repeat across swaps and restore',options,async t => {
  const p = await desk(t,'light-15');
  const reading = () => p.textContent('.readings tbody');
  const start = await reading();
  const time = await p.inputValue('#time');
  await p.setViewportSize({width:320,height:640});
  assert.equal(await p.locator('#save').evaluate(b => b.getBoundingClientRect().height),44);
  await p.click('[data-profile=A]');
  await p.click('.compact [data-edit=B]');
  assert.match(await p.textContent('#viewStatus'),/Viewing A · Editing B/);
  await p.click('#less');
  assert.notEqual(await reading(),start);
  assert.equal(await p.inputValue('#time'),time);
  assert.ok(await p.isVisible('canvas[aria-label="Profile A"]'));
  await p.click('#viewEdit');
  assert.ok(await p.isVisible('canvas[aria-label="Profile B"]'));
  await p.check('#stack');
  assert.equal(await p.locator('canvas:visible').count(),2);
  assert.equal(await p.evaluate(() => document.documentElement.scrollWidth),320);
  const modified = await reading();
  await p.click('#swap');
  assert.notEqual(await reading(),modified);
  await p.click('#swap');
  assert.equal(await reading(),modified);
  await p.press('#time','ArrowRight');
  assert.notEqual(await p.inputValue('#time'),time);
  await p.click('#backStep');
  assert.equal(await reading(),modified);
  await p.selectOption('#chosen','A');
  await p.click('#save');
  const [snapshot] = await p.evaluate(() => window.labEvidence());
  assert.equal(snapshot.chosen,'A');
  assert.equal(snapshot.sources.B.renderer,'canvas');
  assert.equal(snapshot.step,1/60);
  assert.deepEqual(snapshot.grid,[384,216]);
  assert.equal(snapshot.metrics[0].provenance,'simulated');
  await p.click('#close');
  await p.click('#duplicate');
  assert.match(await p.textContent('#difference'),/equal/);
  await p.click('#saved');
  await p.getByText('Restore',{exact:true}).click();
  assert.equal(await reading(),modified);
  assert.match(await p.textContent('#feedback'),/B − A/);
});

test('loss replaces both sides, retry retains the lock and earlier saved evidence',options,async t => {
  const p = await desk(t,'light-01',() => {
    const original = HTMLCanvasElement.prototype.getContext;
    HTMLCanvasElement.prototype.getContext = function(type,...args) {
      const result = original.call(this,type,...args);
      if (type === 'webgl2') window.device = result;
      return result;
    };
  });
  await p.click('.readings summary');
  await p.selectOption('#grid','256');
  await p.selectOption('#lens','44');
  const before = await p.textContent('#lock');
  assert.match(before,/webgl2 256 × 144/);
  await p.evaluate(() => window.device.getExtension('WEBGL_lose_context').loseContext());
  await p.waitForSelector('#retry');
  assert.match(await p.textContent('#lock'),/A diagram.*B diagram/);
  await p.click('#save');
  await p.click('#close');
  await p.click('#retry');
  assert.equal(await p.textContent('#lock'),before);
  const [saved] = await p.evaluate(() => window.labEvidence());
  assert.deepEqual(saved.grid,[256,144]);
  assert.equal(saved.camera.fov,44);
  assert.ok(saved.sources.A.fallback && saved.sources.B.fallback);
  assert.equal(await p.getAttribute('#play','aria-label'),'Play');
});

test('a slow seek cannot publish a stale frame or permit an interim save',options,async t => {
  const p = await desk(t,'movement');
  // Delay one real side without changing its simulation or its reading.
  const observed = await p.evaluate(() => {
    const scene = LabScenes.find(row => row.id === 'light-15');
    const create = scene.createSide;
    scene.createSide = (...args) => {
      const side = create(...args);
      const seek = side.seek;
      side.seek = (tick,budget) => args[0] === 'B' && tick === 240 && Number.isFinite(budget) ?
        false : seek(tick,budget);
      return side;
    };
    window.restoreLab(scene.id);
    const time = document.querySelector('#time');
    const before = document.querySelector('#effects').textContent;
    time.value = 4;
    time.dispatchEvent(new Event('input'));
    return [document.querySelector('#save').disabled,document.querySelector('#seekStatus').hidden,
      before === document.querySelector('#effects').textContent];
  });
  assert.deepEqual(observed,[true,false,true]);
  await p.click('#cancel');
  assert.equal(await p.inputValue('#time'),'1.75');
  await p.click('#step');
  await p.click('#save');
  assert.equal(await p.evaluate(() => window.labEvidence()[0].tick),106);
});

test('non-looping playback stops at the last tick and storage denial keeps an export',options,async t => {
  const p = await desk(t,'movement',() => {
    const storage = window.localStorage;
    Object.defineProperty(window,'localStorage',{get() {
      if (window.allowStorage) return storage;
      throw Error('Access denied');
    }});
  });
  await p.uncheck('#loop');
  await p.selectOption('#speed','2');
  await p.press('#time','End');
  await p.click('#backStep');
  await p.click('#play');
  await p.waitForSelector('#play[aria-label=Play]');
  assert.equal(await p.inputValue('#time'),'3.2');
  await p.click('#save');
  assert.ok(await p.isVisible('#handoffDialog .warning'));
  assert.ok(await p.evaluate(() => window.labDirty()));
  await p.fill('#captures textarea','Keep 0.90 s');
  await p.selectOption('#format','json');
  const [saved] = JSON.parse(await p.inputValue('#preview')).experiments;
  assert.equal(saved.tick,192);
  assert.equal(saved.notes,'Keep 0.90 s');
  await p.click('#close');
  await p.click('#backStep');
  await p.click('#save');
  assert.ok(await p.isHidden('.note-conflict'));
  const [updated] = JSON.parse(await p.inputValue('#preview')).experiments;
  assert.equal(updated.tick,191);
  assert.equal(updated.notes,saved.notes);
  assert.equal(new URL(p.url()).hash,'#movement');
  assert.ok(await p.evaluate(() => {
    const copy = window.labEvidence();
    copy[0].A.speed = 0;
    return window.labEvidence()[0].A.speed > 0;
  }));
  await p.click('#close');
  await p.evaluate(() => { window.allowStorage = true; });
  await p.click('#save');
  assert.equal(await p.evaluate(() => window.labDirty()),false);
  assert.equal(await p.evaluate(() => JSON.parse(localStorage.getItem('visual-labs.v1.handoff.movement.notes'))),'Keep 0.90 s');
});

test('planar CPU outputs match Canvas after stepping, tuning and retry',options,async t => {
  const ids = ['light-15','light-16','image-14','image-15','image-16'];
  const p = await desk(t,ids[0],() => {
    window.originalContext = HTMLCanvasElement.prototype.getContext;
    HTMLCanvasElement.prototype.getContext = () => null;
  });
  await p.setViewportSize({width:320,height:640});
  const values = () => p.locator('.readings tbody td').allTextContents();
  for (const id of ids) {
    await p.evaluate(id => {
      HTMLCanvasElement.prototype.getContext = () => null;
      window.restoreLab(id);
    },id);
    assert.match(await p.textContent('#measurements'),/CPU output/);
    assert.equal(await p.locator('.readings tbody th').filter({hasText:'simulated'}).count(),2);
    assert.equal(await p.getByRole('meter').count(),4);
    assert.equal(await p.evaluate(() => document.documentElement.scrollWidth),320);
    const initial = await values();
    assert.equal(initial.length,6);
    assert.notEqual(initial[0],initial[1],id);
    await p.click('#step');
    const stepped = await values();
    if (id === 'image-14' || id === 'image-15') assert.deepEqual(stepped,initial);
    else assert.notDeepEqual(stepped,initial,id);
    await p.click('#less');
    const tuned = await values();
    assert.equal(tuned[0],stepped[0]);
    assert.notEqual(tuned[1],stepped[1],id);
    assert.deepEqual(await p.getByRole('meter').evaluateAll(ms => ms.map(m => m.getAttribute('aria-valuetext'))),
      [tuned[0],tuned[1],tuned[3],tuned[4]]);
    await p.click('#swap');
    assert.equal((await values())[0],tuned[1]);
    await p.click('#swap');
    assert.deepEqual(await values(),tuned);
    await p.evaluate(() => { HTMLCanvasElement.prototype.getContext = window.originalContext; });
    await p.click('#retry');
    assert.ok(await p.isHidden('#inputPlot'));
    assert.ok(await p.isEnabled('#save'));
    assert.deepEqual(await values(),tuned,id);
  }
});

test('missing Canvas 2D keeps accessible comparisons and stepping through retry',options,async t => {
  const p = await desk(t,'light-16',() => {
    window.originalContext = HTMLCanvasElement.prototype.getContext;
    HTMLCanvasElement.prototype.getContext = () => null;
  });
  assert.ok(await p.isVisible('#retry'));
  assert.match(await p.textContent('#recovery'),/Canvas 2D/);
  assert.ok(await p.isDisabled('#save'));
  assert.ok(await p.textContent('#limits'));
  await p.click('#retry');
  assert.ok(await p.isDisabled('#save'));
  assert.equal(await p.getByRole('meter').count(),4);
  assert.match(await p.textContent('#measurements'),/CPU output/);
  const before = await p.textContent('.readings tbody');
  const time = await p.inputValue('#time');
  await p.click('#step');
  assert.notEqual(await p.inputValue('#time'),time);
  await p.click('#duplicate');
  assert.notEqual(await p.textContent('.readings tbody'),before);
  assert.match(await p.textContent('#effects'),/equal/);
  await p.evaluate(() => window.restoreLab('light-01'));
  assert.equal(await p.getByRole('meter').count(),2);
  assert.match(await p.textContent('#measurements'),/CPU input/);
  assert.match(await p.textContent('#recovery'),/GPU effects.*unavailable/);
  await p.evaluate(() => { HTMLCanvasElement.prototype.getContext = window.originalContext; });
  await p.click('#retry');
  assert.ok(await p.isHidden('#inputPlot'));
  assert.ok(await p.isEnabled('#save'));
});

test('desk breakpoints and per-lab playback and view preferences survive reload',options,async t => {
  const p = await desk(t,'movement');
  for (const width of [1001,1000,680,679]) {
    await p.setViewportSize({width,height:900});
    assert.equal(await p.isVisible('.compact'),width <= 1000);
    assert.equal(await p.locator('canvas:visible').count(),width < 680 ? 1 : 2);
    assert.equal(await p.evaluate(() => document.documentElement.scrollWidth),width);
  }
  await p.check('#stack');
  await p.uncheck('#loop');
  await p.selectOption('#speed','.5');
  await p.reload();
  assert.ok(await p.isChecked('#stack'));
  assert.equal(await p.locator('canvas:visible').count(),2);
  assert.ok(!await p.isChecked('#loop'));
  assert.equal(await p.inputValue('#speed'),'.5');
  assert.equal(await p.evaluate(() => window.labDirty()),false);
});

test('persistent overruns reduce presentation, then pause for an explicit new grid',options,async t => {
  const p = await desk(t,'movement');
  await p.click('#save');
  await p.click('#close');
  const widths = await p.evaluate(() => {
    const raf = window.requestAnimationFrame;
    let next;
    window.requestAnimationFrame = callback => { next = callback; return 0; };
    document.querySelector('#play').click();
    const start = performance.now();
    const widths = [];
    for (let i=1;i<=8;i++) {
      next(start+i*1010);
      widths.push([...document.querySelectorAll('.views canvas')].map(c => c.width));
    }
    window.requestAnimationFrame = raf;
    return widths;
  });
  assert.deepEqual(widths[0],[384,384]);
  assert.deepEqual(widths[2],[256,256]);
  assert.equal(await p.getAttribute('#play','aria-label'),'Play');
  assert.match(await p.textContent('#cadence'),/paused.*actual/);
  assert.match(await p.textContent('#lock'),/384 × 216/);
  await p.getByRole('button',{name:/Start fresh/}).click();
  assert.match(await p.textContent('#lock'),/256 × 144/);
  assert.deepEqual(await p.evaluate(() => window.labEvidence()[0].grid),[384,216]);
});

test('swapping the terrain survey twice restores the measured pair',options,async t=>{
  const p=await desk(t,'terrain-07');
  await p.press('#time','End');
  const read=()=>p.textContent('.readings tbody');
  await p.waitForFunction(()=>document.querySelector('.readings tbody').textContent.includes('Flooded area'));
  const original=await read();
  await p.click('#swap');
  assert.notEqual(await read(),original);
  await p.click('#swap');
  assert.equal(await read(),original);
});

for(const id of ['dynamics-12','motion-10'])test('swap moves settings and readings together for '+id,options,async t=>{
  const p=await desk(t,id);
  await p.press('#time','End');
  const save=async()=>{
    await p.click('#save');
    await p.keyboard.press('Escape');
    return p.evaluate(()=>labEvidence().find(r=>r.id===location.hash.slice(1)));
  };
  const before=await save();
  await p.click('#swap');
  const after=await save();
  assert.notDeepEqual(before.A,before.B);
  assert.deepEqual(before.A,after.B);
  assert.deepEqual(before.B,after.A);
  assert.equal(before.metrics[0].A,after.metrics[0].B);
  assert.equal(before.metrics[0].B,after.metrics[0].A);
});

test('all six experiment packs are available in the offline desk',options,async t => {
  const page = await desk(t,'movement');
  const scenes = await page.evaluate(() => LabScenes.map(s => ({
    id:s.id,pack:s.pack,renderer:s.renderer,
    usable:typeof s.createSide==='function' && s.durationTicks>0 && s.presets.length>=2
  })));
  const packed = scenes.filter(s => s.pack);
  assert.equal(scenes.length,105);
  assert.equal(new Set(scenes.map(s => s.id)).size,105);
  assert.equal(packed.filter(s => s.renderer==='G').length,91);
  assert.equal(packed.filter(s => s.renderer==='P').length,5);
  for (const pack of ['light','surface','terrain','dynamics','motion','image']) {
    for (let i=1;i<=16;i++) {
      const id=pack+'-'+String(i).padStart(2,'0');
      const scene=packed.find(s => s.id===id);
      assert.equal(scene?.pack,pack,id);
      assert.ok(scene.usable,id);
    }
  }
});
