// Optional offline Chrome integration suite. Use the setup in docs/guide.md.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const {pathToFileURL} = require('node:url');
const fs = require('node:fs');
const path = require('node:path');
const url = pathToFileURL(path.join(__dirname,'../labs/index.html')).href;
const options = {
  skip: !process.env.GUIDE_CHROME && 'Set GUIDE_CHROME and make playwright-core available to run this suite'
};

async function offlineLabs(t) {
  const browser = await require('playwright-core').chromium.launch({executablePath:process.env.GUIDE_CHROME});
  const errors = [];
  t.after(async () => {
    await browser.close();
    assert.deepEqual(errors,[]);
  });
  const context = await browser.newContext({
    offline:true, acceptDownloads:true, reducedMotion:'reduce', viewport:{width:1366,height:850}
  });
  return async (id,init) => {
    const page = await context.newPage();
    page.setDefaultTimeout(5000);
    page.on('pageerror',error => errors.push(error.message));
    page.on('request',request => { if (/^https?:/.test(request.url())) errors.push(request.url()); });
    if (init) await page.addInitScript(init);
    await page.goto(url + '#' + id);
    await page.waitForSelector('#desk');
    return page;
  };
}
async function selectLab(page,id) {
  const tab = '#experiments a[href="#' + id + '"]';
  await page.click(tab);
  await page.waitForSelector(tab + '[aria-current]');
}
async function download(page,format) {
  await page.selectOption('#format',format);
  const [file] = await Promise.all([page.waitForEvent('download'),page.click('#download')]);
  assert.equal(file.suggestedFilename(),'visual-labs-handoff.' + format);
  const text = fs.readFileSync(await file.path(),'utf8');
  assert.equal(text,await page.inputValue('#preview'));
  return text;
}

test('all nine offline comparisons render, tune, resize and export both formats',options,async t => {
  const open = await offlineLabs(t);
  const page = await open('movement');
  const ids = ['movement','combat','light','camera','materials','animation','ai','audio','vfx'];
  assert.equal(await page.locator('#experiments a').count(),ids.length);
  for (const id of ids) {
    await selectLab(page,id);
    assert.equal(await page.getAttribute('#play','aria-label'),'Play');
    assert.ok(await page.locator('#terms a').count() >= 3);
    assert.ok(await page.locator('tbody tr').count() >= 2);
    assert.equal(await page.locator('canvas:visible').count(),2);
    assert.equal(await page.evaluate(() => {
      const [a,b] = document.querySelectorAll('canvas');
      return a.toDataURL() !== b.toDataURL();
    }),true,id);
    await page.click('#markers button');
    const time = await page.inputValue('#time');
    await page.click('#duplicate');
    assert.equal(await page.getAttribute('#desk','data-side'),'B');
    assert.deepEqual(await page.evaluate(() => Array.from(document.querySelectorAll('tbody tr'),
      row => parseFloat(row.cells[3].textContent))),Array(await page.locator('tbody tr').count()).fill(0));
    await page.click('#reset');
    await page.press('#controls input','Home');
    assert.equal(await page.inputValue('#time'),time);
    await page.click('#save');
    await page.click('#close');
  }
  await page.reload();
  assert.equal(await page.textContent('#count'),'9');
  await page.setViewportSize({width:320,height:740});
  for (const id of ids) {
    await selectLab(page,id);
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth),320,id);
    assert.equal(await page.locator('canvas:visible').count(),1);
    assert.ok(await page.isVisible('canvas[aria-label="Profile B"]'));
    await page.click('[data-profile="A"]');
    assert.ok(await page.isVisible('canvas[aria-label="Profile A"]'));
  }
  await page.click('#saved');
  assert.equal(await page.evaluate(() => {
    const dialog = document.querySelector('dialog');
    return dialog.scrollWidth <= dialog.clientWidth;
  }),true);
  await page.fill('#captures textarea','Keep the jump speed.');
  const md = await download(page,'md');
  assert.match(md,/Keep the jump speed\./);
  assert.equal((md.match(/^### Measurements$/gm) || []).length,9);
  const {experiments} = JSON.parse(await download(page,'json'));
  assert.deepEqual(experiments.map(item => item.id),ids);
  assert.equal(experiments[0].notes,'Keep the jump speed.');
  for (const item of experiments) {
    assert.ok(item.controls.length && item.metrics.length);
    for (const {A,B,delta} of item.metrics) assert.ok(Math.abs(B-A-delta)<1e-6);
  }
});

test('two open tabs retain unrelated saves, active edits, updates and removals',options,async t => {
  const open = await offlineLabs(t);
  const first = await open('movement'), second = await open('combat');
  await first.click('#save');
  await first.fill('#captures textarea','Jump');
  await first.evaluate(() => document.querySelector('#captures textarea').setSelectionRange(1,3));
  await second.click('#save');
  await first.waitForSelector('#captures section:nth-child(2)');
  assert.deepEqual(await first.evaluate(() => {
    const field = document.activeElement;
    return [field.value,field.selectionStart,field.selectionEnd];
  }),['Jump',1,3]);
  await second.fill('section[data-id="combat"] textarea','Hitstop');
  await first.waitForFunction(() => document.querySelector('#preview').value.includes('Hitstop'));
  await second.click('#close');
  await selectLab(second,'movement');
  await second.click('#markers button');
  await second.click('#save');
  await first.waitForFunction(() => document.querySelector('#captures h3').textContent.includes('0.40 s'));
  await first.fill('section[data-id="movement"] textarea','Keep jump speed');
  await second.waitForFunction(() => document.querySelector('#preview').value.includes('Keep jump speed'));
  await second.reload();
  await second.click('#saved');
  await second.selectOption('#format','json');
  const items = JSON.parse(await second.inputValue('#preview')).experiments;
  assert.deepEqual(items.map(i => [i.id,i.notes]),[['movement','Keep jump speed'],['combat','Hitstop']]);
  assert.equal(items[0].timeSeconds,.4);
  await first.click('[aria-label="Remove Movement"]');
  await second.waitForSelector('[aria-label="Remove Movement"]',{state:'detached'});
  await second.fill('#captures textarea','Longer hitstop');
  await first.reload();
  assert.equal(await first.textContent('#count'),'1');
  await first.click('#saved');
  assert.equal(await first.inputValue('#captures textarea'),'Longer hitstop');
});

test('a failed storage write keeps session notes and downloads through refreshes from another tab',options,async t => {
  const open = await offlineLabs(t);
  const first = await open('movement',() => {
    Storage.prototype.setItem = () => { throw new Error('quota'); };
  });
  const other = await open('combat');
  await first.click('#save');
  await first.fill('#captures textarea','Unsaved note');
  assert.ok(await first.isVisible('dialog .warning'));
  await first.click('#close');
  await other.click('#save');
  await other.fill('section[data-id="combat"] textarea','Durable note');
  await first.waitForFunction(() => document.querySelector('#count').textContent === '2');
  await first.click('#saved');
  assert.match(await download(first,'md'),/Unsaved note/);
  await first.click('[aria-label="Remove Combat"]');
  await first.click('#close');
  await first.click('#saved');
  assert.equal(await first.locator('#captures textarea').count(),1);
  assert.equal(await first.inputValue('#captures textarea'),'Unsaved note');
  await other.reload();
  await other.click('#saved');
  assert.equal(await other.inputValue('#captures textarea'),'Durable note');
});

test('retry after another tab edits or recreates a comparison preserves both notes',options,async t => {
  const open = await offlineLabs(t);
  const a = await open('movement');
  const b = await open('movement');
  for (const recreate of [false,true]) {
    await a.click('#save');
    await a.fill('#captures textarea','Original');
    await a.evaluate(() => {
      const save = Storage.prototype.setItem;
      Storage.prototype.setItem = function(k,v) {
        if (k.endsWith('.notes')) {
          Storage.prototype.setItem = save;
          throw Error('one failed write');
        }
        return save.call(this,k,v);
      };
    });
    await a.fill('#captures textarea','Local draft');
    await a.click('#close');
    await b.click('#saved');
    if (recreate) {
      await b.click('[aria-label="Remove Movement"]');
      await b.click('#close');
      await b.click('#save');
    }
    await b.fill('#captures textarea','Other tab');
    await b.click('#close');
    await a.click('#save');
    assert.equal(await a.inputValue('#captures textarea'),'Local draft');
    assert.match(await a.innerText('.note-conflict'),/Other tab/);
    await b.reload();
    await b.click('#saved');
    assert.equal(await b.inputValue('#captures textarea'),'Other tab');
    await b.click('#close');
    await a.getByText('Use saved version').click();
    assert.equal(await a.inputValue('#captures textarea'),'Other tab');
    await a.click('#close');
  }
});

test('a pending first note cannot undo a deletion with no previous note',options,async t => {
  const open = await offlineLabs(t);
  const a = await open('movement');
  const b = await open('movement');
  await a.click('#save');
  await a.evaluate(() => {
    const save = Storage.prototype.setItem;
    Storage.prototype.setItem = function(k,v) {
      if (k.endsWith('.notes')) {
        Storage.prototype.setItem = save;
        throw Error('quota');
      }
      return save.call(this,k,v);
    };
  });
  await a.fill('#captures textarea','My first note');
  await b.click('#saved');
  await b.click('[aria-label="Remove Movement"]');
  await a.waitForSelector('.note-conflict');
  await a.fill('#captures textarea','Still editing');
  await a.click('#close');
  await a.click('#save');
  assert.equal(await a.inputValue('#captures textarea'),'Still editing');
  await b.reload();
  assert.equal(await b.textContent('#count'),'0');
  await a.getByText('Use saved version').click();
  assert.equal(await a.textContent('#count'),'0');
});

test('legacy handoffs retain notes on update and removed comparisons stay removed',options,async t => {
  const open = await offlineLabs(t);
  const page = await open('movement');
  await page.click('#save');
  await page.fill('#captures textarea','Legacy note');
  await page.selectOption('#format','json');
  await page.evaluate(() => {
    const items = JSON.parse(document.querySelector('#preview').value).experiments;
    localStorage.clear();
    localStorage.setItem('visual-labs.v1.handoff',JSON.stringify(items));
  });
  await page.reload();
  await page.click('#save');
  assert.equal(await page.inputValue('#captures textarea'),'Legacy note');
  await page.reload();
  await page.click('#saved');
  assert.equal(await page.inputValue('#captures textarea'),'Legacy note');
  await page.click('[aria-label="Remove Movement"]');
  await page.reload();
  assert.equal(await page.textContent('#count'),'0');
  await page.click('#save');
  assert.equal(await page.inputValue('#captures textarea'),'');
});

test('an audio deep link stays at the top and device failures restore the enable button',options,async t => {
  const open = await offlineLabs(t);
  const page = await open('audio',() => {
    window.closes = 0;
    window.AudioContext = class {
      state = 'suspended';
      sampleRate = 8000;
      createGain() {
        if (!window.closes) throw new Error('initialization failed');
        return {gain:{setTargetAtTime(){}},connect(target){return target;}};
      }
      createBiquadFilter() { return {...this.createGain(),frequency:{setTargetAtTime(){}}}; }
      createConvolver() { return this.createGain(); }
      createBuffer() { return {getChannelData:() => new Float32Array(1)}; }
      createOscillator() { return {...this.createGain(),frequency:{},start(){}}; }
      async resume() { throw new Error('device unavailable'); }
      async close() { window.closes++; }
    };
  });
  await page.setViewportSize({width:320,height:600});
  await page.reload();
  assert.equal(await page.evaluate(() => window.scrollY),0);
  assert.equal(await page.evaluate(() => window.closes),0);
  for (const expected of [1,2]) {
    await page.click('#sound');
    await page.waitForSelector('#audioStatus:not(:empty)');
    assert.equal(await page.evaluate(() => window.closes),expected);
    assert.equal(await page.getAttribute('#sound','aria-pressed'),'false');
    assert.equal(await page.textContent('#sound span'),'Enable sound');
    assert.equal(await page.getAttribute('#play','aria-label'),'Pause');
  }
});
