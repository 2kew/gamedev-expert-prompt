const {test}=require('node:test');
const assert=require('node:assert/strict');
const {pathToFileURL}=require('node:url');
const path=require('node:path');
const fs=require('node:fs');
const frames=require('../references/measure.js');

test('known reference measurements and temporal comparisons',()=>{
  const black=frames.analyze([0,0,0,255,0,0,0,255],2);
  const mixed=frames.analyze([0,0,0,255,255,255,255,255],2);
  assert.equal(black.contrast,0);
  assert.equal(mixed.mean,.5);
  assert.equal(mixed.white,.5);
  assert.equal(mixed.contrast,.5);
  assert.deepEqual(frames.compare(black,mixed),{changed:.5,shift:.5});
  assert.deepEqual(frames.compare(black,black),{changed:0,shift:0});
  assert.ok(frames.suggest(mixed,null,'beam').some(r=>r[0]==='Light shafts'));
});

test('offline image, game and local recording handoff', {skip:!process.env.GUIDE_CHROME}, async t=>{
  const browser=await require('playwright-core').chromium.launch({executablePath:process.env.GUIDE_CHROME});
  t.after(()=>browser.close());
  const page=await browser.newPage({offline:true,acceptDownloads:true});
  const errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  page.on('request',r=>{if(/^https?:/.test(r.url()))errors.push('Network access')});
  page.setDefaultTimeout(6000);
  await page.goto(pathToFileURL(path.join(__dirname,'../references/index.html')).href);
  await page.waitForSelector('#matches article');
  const click=sel=>page.locator(sel).first().click();
  for(const q of ['hit pause','SSBU','Fallout 4']){
    await page.fill('#search',q);
    await page.waitForSelector('#sources article');
  }
  await click('#sources button');
  const only=page.waitForEvent('download');
  await click('#save');
  const note=fs.readFileSync(await (await only).path(),'utf-8');
  assert.match(note,/Fallout 4/);
  assert.doesNotMatch(note,/Lab sample|Sampled facts/);
  await click('#sources button');
  const file=async(name,mimeType,buffer)=>page.setInputFiles('#file',{name,mimeType,buffer});
  const bytes=await page.evaluate(()=>{
    const c=document.createElement('canvas'); c.width=c.height=100;
    const ctx=c.getContext('2d');ctx.fillStyle='red';ctx.fillRect(0,0,100,100);
    return c.toDataURL().split(',')[1];
  });
  await file('secret-player.png','image/png',Buffer.from(bytes,'base64'));
  await page.waitForFunction(()=>document.querySelector('#frameLabel').textContent.includes('100 × 100'));
  await page.selectOption('#focus','beam');
  await click('#matches button');
  await page.fill('#search','Portal');
  await page.waitForSelector('#sources article');
  assert.ok((await page.locator('#sources h3').allTextContents()).every(s=>s.startsWith('Portal · ')));
  await click('#sources button');
  const download=page.waitForEvent('download');
  await click('#save');
  const md=fs.readFileSync(await (await download).path(),'utf-8');
  assert.match(md,/Light shafts/);assert.match(md,/https:\/\//);
  assert.doesNotMatch(md,/secret-player|data:image|blob:/);
  // One second of lossless solid test colors. Four black and four white
  // frames encoded with ffmpeg's libvpx at 8 Hz, each a seekable keyframe.
  const video=Buffer.from('GkXfo59ChoEBQveBAULygQRC84EIQoKEd2VibUKHgQJChYECGFOAZwEAAAAAAAPGEU2bdLpNu4tTq4QVSalmU6yBoU27i1OrhBZUrmtTrIHGTbuMU6uEElTDZ1OsggEiTbuMU6uEHFO7a1OsggMw7AEAAAAAAABZAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAVSalmoCrXsYMPQkBNgIRMYXZmV0GETGF2ZkSJiECPQAAAAAAAFlSua9euAQAAAAAAAE7XgQFzxYgAAAAAAAAAAZyBACK1nIN1bmSIgQCGhVZfVlA4g4EBI+ODhAdzWUDgkLCBgLqBSJqBAlWwhFW5gQFV7oEA7AEAAAAAAAACAAASVMNn0HNzzWPAi2PFiAAAAAAAAAABZ8iYRaOHRU5DT0RFUkSHi0xhdmMgbGlidnB4Z8ihRaOIRFVSQVRJT05Eh5MwMDowMDowMS4wMDAwMDAwMDAAH0O2dUGz54EAo7SBAACAMAQAnQEqgABIAABHCIWFiIWEiAICAAY0GRrqb3EXlgGupvcReWAa6m9tAP7/q1CAo7SBAH2AMAQAnQEqgABIAABHCIWFiIWEiAICAAY0GRrqb3EXlgGupvcReWAa6m9tAP7/q1CAo7SBAPqAMAQAnQEqgABIAABHCIWFiIWEiAICAAY0GRrqb3EXlgGupvcReWAa6m9tAP7/q1CAo7SBAXeAMAQAnQEqgABIAABHCIWFiIWEiAICAAY0GRrqb3EXlgGupvcReWAa6m9tAP7/q1CAo7SBAfSAMAQAnQEqgABIAABHCIWFiIWEiAICAAY0GRrqb3EXlgGupvcReWAa6m9tAP7/o94Ao7SBAnGAMAQAnQEqgABIAABHCIWFiIWEiAICAAY0GRrqb3EXlgGupvcReWAa6m9tAP7/o94Ao7SBAu6AMAQAnQEqgABIAABHCIWFiIWEiAICAAY0GRrqb3EXlgGupvcReWAa6m9tAP7/o94Ao7SBA2uAMAQAnQEqgABIAABHCIWFiIWEiAICAAY0GRrqb3EXlgGupvcReWAa6m9tAP7/o94AHFO7a0CQu4+zgQC3iveBAfGCAXfwgQO7j7OBfbeK94EB8YIBd/CBObuPs4H6t4r3gQHxggF38IFvu5CzggF3t4r3gQHxggF38IGlu5CzggH0t4r3gQHxggF38IHbu5GzggJxt4v3gQHxggF38IIBEbuRs4IC7reL94EB8YIBd/CCAUe7kbOCA2u3i/eBAfGCAXfwggF9','base64');
  await file('clip.webm','video/webm',Buffer.from(video));
  await page.waitForSelector('#timeline');
  await click('#pin');
  await page.locator('#scrub').evaluate(s=>{s.value='0.60';s.dispatchEvent(new Event('input'))});
  await page.waitForFunction(()=>document.querySelector('#delta').textContent.includes('100.0% of samples'));
  await click('#scan');
  await page.waitForFunction(()=>document.querySelectorAll('#strip button').length===12);
  assert.match(await page.textContent('tbody'),/Possible cut/);
  assert.equal(await page.locator('tbody tr').count(),12);
  await page.setViewportSize({width:320,height:700});
  assert.ok(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
  await page.setViewportSize({width:1280,height:720});
  assert.ok(await page.evaluate(()=>[...document.querySelectorAll('#strip canvas')].every(c=>c.width<=160)));
  await click('#capture');
  const [snapshot]=await page.evaluate(()=>window.referenceEvidence());
  assert.equal(snapshot.config.samples.length,12);
  assert.equal(snapshot.config.temporal,true);
  assert.equal(snapshot.config.frames[0].source,snapshot.config.frames[1].source);
  assert.ok(snapshot.config.samples.some(s=>s.change?.flags.includes('cut')));
  await click('#next');
  await page.waitForFunction(()=>document.querySelector('#seconds').valueAsNumber>.6);
  await click('#prev');
  await page.waitForFunction(()=>document.querySelector('#seconds').valueAsNumber<.6);
  await click('#markOut');
  assert.match(await page.textContent('#revision'),/Previous/);
  await page.evaluate(()=>{
    document.querySelector('#scan').click();
    document.querySelector('#cancel').click();
  });
  assert.match(await page.textContent('#sampling'),/canceled/);
  await page.evaluate(()=>{
    const progress=document.querySelector('#progress');
    new MutationObserver((_,observer)=>{
      if(progress.value>=2){
        observer.disconnect();
        document.querySelector('#full').click();
      }
    }).observe(progress,{attributes:true});
    document.querySelector('#scan').click();
  });
  await page.waitForFunction(()=>document.querySelector('#progress').hidden);
  assert.match(await page.textContent('#revision'),/Previous/);
  assert.deepEqual(await page.evaluate(()=>window.referenceEvidence()),[snapshot]);
  await click('#matches button');
  assert.match(await page.textContent('#kept'),/Cut or flash/);
  await click('#pin');
  assert.doesNotMatch(await page.textContent('#kept'),/Cut or flash/);
  // Keep the live clip when replacing the pin with an unrelated still.
  await file('another-still.png','image/png',Buffer.from(bytes,'base64'));
  await page.waitForFunction(()=>document.querySelector('#frameLabel').textContent.includes('100 × 100'));
  assert.ok(await page.isVisible('#timeline'));
  assert.ok(await page.isHidden('#sequence'));
  await click('#align');
  assert.doesNotMatch(await page.textContent('#delta'),/Time B|pan|subject motion/);
  await page.fill('#seconds','0.8');
  await page.press('#seconds','Enter');
  await page.waitForFunction(()=>document.querySelector('#time').textContent==='0.800 s');
  await click('#swap');
  assert.ok(await page.isVisible('#timeline'));
  assert.equal(await page.textContent('#clipLabel'),'Clip A');
  await click('#clear');
  assert.equal(await page.locator('#strip canvas').count(),0);
  assert.equal(await page.textContent('#hex'),'');
  assert.ok(await page.isHidden('#observed'));
  await file('broken.png','image/png',Buffer.from('not an image'));
  await page.waitForFunction(()=>document.querySelector('#status').textContent.includes('Could not read'));
  await page.setViewportSize({width:320,height:700});
  assert.ok(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
  assert.deepEqual(errors,[]);
});
