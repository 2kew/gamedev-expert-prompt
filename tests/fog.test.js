// Optional offline Chrome tests, configured as in desk.test.js.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const {pathToFileURL} = require('node:url');
const url = pathToFileURL(path.resolve(__dirname,'../labs/fog.html')).href;
const options = {skip:!process.env.GUIDE_CHROME && 'Set GUIDE_CHROME and install playwright-core'};

async function openLab(t,width,height,hash='') {
  const browser = await require('playwright-core').chromium.launch({
    executablePath:process.env.GUIDE_CHROME
  });
  const errors = [];
  t.after(async () => {
    await browser.close();
    assert.deepEqual(errors,[]);
  });
  const p = await browser.newPage({offline:true,viewport:{width,height}});
  p.setDefaultTimeout(5000);
  p.on('pageerror',e => errors.push(e.message));
  p.on('request',r => { if (/^https?:/.test(r.url())) errors.push(r.url()); });
  await p.goto(url+hash);
  return p;
}

test('four distinct views share a pixel-identical clear scene, split and reset',options,async t => {
  const p=await openLab(t,1366,768);
  assert.equal(await p.isVisible('#plan'),false);
  const countImages = () => p.evaluate(() =>
    new Set([...document.querySelectorAll('canvas')].map(c=>c.toDataURL())).size);
  assert.equal(await countImages(),4);
  await p.press('#strength','Home');
  assert.equal(await countImages(),1);
  await p.evaluate(() => {
    const c=document.querySelector('canvas');
    window.clearPixels=c.getContext('2d').getImageData(0,0,c.width,c.height).data;
  });
  await p.press('#strength','End');
  await p.press('#split','PageUp');
  assert.equal(await p.inputValue('#split'),'10');
  assert.ok(await p.evaluate(() => [...document.querySelectorAll('canvas')].every(c=>{
    const data=c.getContext('2d').getImageData(0,0,c.width,c.height).data;
    return data.every((v,i)=>i/4%c.width>=90 || v===window.clearPixels[i]) &&
      data.some((v,i)=>i/4%c.width>120 && v!==window.clearPixels[i]);
  })));
  await p.press('#split','End');
  assert.equal(await countImages(),1);
  await p.click('#reset');
  assert.equal(await countImages(),4);
  for (const [width,height] of [[1366,768],[1200,800]]) {
    await p.setViewportSize({width,height});
    const boxes = await p.locator('canvas').evaluateAll(items=>items.map(c=>c.getBoundingClientRect()));
    assert.equal(boxes.length,4);
    assert.equal(boxes[0].top,boxes[1].top);
    assert.equal(boxes[0].left,boxes[2].left);
    assert.ok(boxes.every(b=>Math.abs(b.width/b.height-16/9)<.01 && b.width>=400));
    assert.ok(await p.evaluate(()=>document.documentElement.scrollHeight<=innerHeight));
  }
});

test('selection keeps keyboard focus, supplies relevant links and copies the goal and test',options,async t=>{
  const p=await openLab(t,1366,768,'#distance');
  assert.equal(await p.getAttribute('[aria-pressed=true]','data-view'),'distance');
  await p.evaluate(()=>Object.defineProperty(navigator,'clipboard',{
    value:{writeText:text=>{window.brief=text;}}
  }));
  await p.press('#strength','ArrowLeft');
  for (const [id,ids] of Object.entries({height:['03'],local:[],light:['01','04'],distance:['02']})) {
    const selector='[data-view='+id+']';
    await p.press(selector,'Enter');
    assert.equal(await p.evaluate(()=>document.activeElement.dataset.view),id);
    assert.equal(new URL(p.url()).hash,'#'+id);
    assert.equal(await p.locator('[aria-pressed=true]').count(),1);
    assert.ok(await p.evaluate(()=>document.querySelector('#copy').getBoundingClientRect().bottom<=innerHeight));
    assert.deepEqual(await p.locator('nav a').evaluateAll(links=>links.map(a=>a.getAttribute('href'))),
      ids.map(n=>'index.html?focus=1#light-'+n));
    await p.focus('[data-view=light]');
    await p.keyboard.press('Tab');
    assert.equal(await p.evaluate(()=>document.activeElement.id),'toPlan');
    await p.keyboard.press('Enter');
    assert.equal(await p.evaluate(()=>document.activeElement.id),'plan');
    await p.click('#copy');
    const brief=await p.evaluate(()=>window.brief);
    assert.match(brief,/99% of the illustration/);
    for (const item of [selector+' strong',selector+' span','#test']) assert.ok(brief.includes(await p.textContent(item)));
  }
});

test('phone plan follows the choice and manual copy works without clipboard access',options,async t=>{
  const p=await openLab(t,320,640,'#local');
  await p.evaluate(()=>Object.defineProperty(navigator,'clipboard',{value:undefined}));
  for (const id of ['local','light','height','distance']) {
    if (id!=='local') await p.click('[data-view='+id+']');
    assert.ok(await p.isVisible('[data-view='+id+'] + #plan'));
    assert.ok(await p.evaluate(()=>{
      const box=document.querySelector('#plan').getBoundingClientRect();
      return box.top>=0 && box.bottom<=innerHeight+1 && document.documentElement.scrollWidth<=innerWidth;
    }));
  }
  await p.press('#strength','Home');
  assert.ok(await p.locator('a:not([hidden]),button,input').evaluateAll(items=>items.every(el=>el.getBoundingClientRect().height>=44)));
  await p.click('#copy');
  assert.ok(await p.locator('textarea').evaluate(el=>el.selectionStart===0 && el.selectionEnd===el.value.length && el.value.includes('Test at full strength') && el.value.includes('0% of the illustration')));
});
