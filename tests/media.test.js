const {test}=require('node:test');
const assert=require('node:assert/strict');
const {pathToFileURL}=require('node:url');
const path=require('node:path');
const fs=require('node:fs');
const frames=require('../references/measure.js');

function gray(fn,w=120,h=90){
  const pixels=[];
  for(let y=0;y<h;y++)for(let x=0;x<w;x++){
    const v=fn(x,y);pixels.push(v,v,v,255);
  }
  return frames.analyze(pixels,w);
}

test('clipping, edge tangent, histogram and ambiguous fields',()=>{
  const split=gray(x=>x<60?0:255);
  assert.equal(split.angle,90);
  assert.equal(split.shadows,.5);
  assert.equal(split.highlights,.5);
  assert.deepEqual(split.histogram,[5400,0,0,0,0,0,0,0,0,5400]);
  assert.equal(gray((x,y)=>y>30?0:255).angle,0);
  assert.equal(gray(()=>130).angle,null);
  assert.equal(gray((x,y)=>x>=40&&y>=40?255:0,80,80).angle,null);
  assert.equal(gray((x,y)=>x>=40&&y>=42?255:0,80,80).angle,null);
});

test('camera translation, localized movement, brightness shift and possible cut',()=>{
  const noise=(x,y)=>Math.floor(Math.abs(Math.sin(x*7.31+y*43.225)*8752)%1*255);
  const a=gray(noise),b=gray((x,y)=>noise(x-4,y+2));
  const m=frames.motion(a,b);
  assert.equal(m.pan,true);
  assert.equal(m.cut,false);
  assert.equal(m.dx,4);
  assert.equal(m.dy,-2);
  assert.equal(frames.motion(b,a).dx,-4);
  const small=frames.motion(a,gray((x,y)=>x>40&&x<65&&y>20&&y<50?noise(x+3,y):noise(x,y)));
  assert.equal(small.local,true);
  assert.equal(small.pan,false);
  const light=frames.motion(gray(()=>30),gray(()=>100));
  assert.equal(light.exposure,true);
  assert.equal(light.cut,false);
  assert.equal(light.dx,null);
  const white=gray(()=>255),cut=frames.motion(gray(()=>0),white);
  assert.equal(cut.cut,true);
  assert.equal(frames.suggest(white,cut)[0][0],'Cut or flash');
  assert.equal(frames.suggest(gray(()=>100),light)[0][0],'Auto exposure');
  assert.equal(frames.motion(a,a).changed,0);
});

test('offline pair alignment, transactional replacement, snapshots and explicit media export',
  {skip:!process.env.GUIDE_CHROME},async t=>{
  const browser=await require('playwright-core').chromium.launch({executablePath:process.env.GUIDE_CHROME});
  t.after(()=>browser.close());
  const page=await browser.newPage({offline:true,acceptDownloads:true,viewport:{width:320,height:700},reducedMotion:'reduce'});
  page.setDefaultTimeout(6000);
  const errors=[],downloads=[];
  page.on('pageerror',e=>errors.push(e.message));
  page.on('request',r=>{if(/^https?:/.test(r.url()))errors.push(r.url());});
  page.on('download',d=>downloads.push(d.suggestedFilename()));
  await page.addInitScript(()=>{
    Object.defineProperty(window,'localStorage',{get(){throw Error('Disabled');}});
    window.urls=new Set();
    const create=URL.createObjectURL.bind(URL),release=URL.revokeObjectURL.bind(URL);
    URL.createObjectURL=value=>{const url=create(value);if(value instanceof File)urls.add(url);return url;};
    URL.revokeObjectURL=url=>{urls.delete(url);release(url);};
  });
  await page.goto(pathToFileURL(path.join(__dirname,'../references/index.html')).href+'#Portal');
  await page.waitForSelector('#sources article');
  await page.evaluate(()=>location.hash='gdt1=%7B%7D');
  await page.waitForFunction(()=>location.hash.startsWith('#gdt1='));
  assert.equal(await page.inputValue('#search'),'Portal');
  const click=s=>page.locator(s).first().click();
  const load=async(slot,w,h,color)=>{
    const data=await page.evaluate(({w,h,color})=>{
      const c=document.createElement('canvas');c.width=w;c.height=h;
      const ctx=c.getContext('2d');ctx.fillStyle=color;ctx.fillRect(0,0,w,h);
      return c.toDataURL().split(',')[1];
    },{w,h,color});
    const picker=page.waitForEvent('filechooser');
    await click(slot);
    await (await picker).setFiles({name:'private-a.png',mimeType:'image/png',buffer:Buffer.from(data,'base64')});
    await page.waitForFunction(()=>document.querySelector('#status').textContent.startsWith('Ready'));
  };
  await load('#choose',200,100,'black');
  await load('#add',100,100,'white');
  assert.equal(await page.locator('#views canvas').count(),2);
  assert.match(await page.textContent('#alignment'),/Different framing can look like a change/);
  assert.ok(await page.locator('#view option[value=diff]').evaluate(o=>o.disabled));
  assert.ok(await page.isHidden('#timeline'));
  assert.ok(await page.isHidden('#sequence'));
  await click('#align');
  assert.match(await page.textContent('#delta'),/\+100.0 pp/);
  await page.selectOption('#view','diff');
  assert.equal(await page.locator('#views canvas').count(),1);
  await click('#swap');
  assert.match(await page.textContent('#delta'),/-100.0 pp/);
  await click('#region summary');
  await page.fill('#w','50');await page.fill('#x','25');await page.press('#x','Enter');
  assert.ok(await page.isDisabled('#capture'));
  await click('#align');
  await click('#capture');
  const [item]=await page.evaluate(()=>window.referenceEvidence());
  assert.equal(item.config.temporal,false);
  assert.deepEqual(item.config.grid,[50,100]);
  assert.deepEqual(item.config.frames.map(s=>s.rect.w),[.5,.25]);
  assert.equal(item.config.comparison.measurements.shift.value,-1);
  assert.doesNotMatch(JSON.stringify(item),/private-a|blob:|data:image|luminance/);
  const before=await page.textContent('#delta');
  await page.setInputFiles('#file',{name:'bad.png',mimeType:'image/png',buffer:Buffer.from('bad')});
  await page.waitForFunction(()=>document.querySelector('#status').textContent.includes('Could not read'));
  assert.equal(await page.textContent('#delta'),before);
  assert.equal(await page.evaluate(()=>urls.size),2);
  await page.evaluate(()=>{
    const f=new File(['small'],'huge.png',{type:'image/png'});
    Object.defineProperty(f,'size',{value:251*1024*1024});
    const input=document.querySelector('#file');
    Object.defineProperty(input,'files',{value:[f],configurable:true});
    input.dispatchEvent(new Event('change'));
    delete input.files;
  });
  assert.match(await page.textContent('#status'),/250 MB/);
  assert.equal(await page.textContent('#delta'),before);
  assert.equal(await page.evaluate(()=>urls.size),2);
  await page.evaluate(()=>{
    const dt=new DataTransfer();dt.items.add(new File(['bad'],'bad.png',{type:'image/png'}));
    document.querySelector('#stage').dispatchEvent(new DragEvent('drop',{dataTransfer:dt}));
  });
  await page.waitForSelector('dialog[open]');await page.keyboard.press('Escape');
  assert.equal(await page.textContent('#delta'),before);
  await load('#choose',200,100,'black');
  assert.match(await page.textContent('#delta'),/0.0% of samples/);
  await load('#add',200,100,'white');
  assert.match(await page.textContent('#delta'),/\+100.0 pp/);
  assert.ok(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
  assert.deepEqual(downloads,[]);
  const save=async selector=>{
    const download=page.waitForEvent('download');await click(selector);
    return fs.readFileSync(await (await download).path());
  };
  const prompt=(await save('#prompt')).toString();
  assert.match(prompt,/camera travel/);
  assert.doesNotMatch(prompt,/private-a|blob:|data:image/);
  await click('#handoff summary');
  const sheet=await save('#sheet');
  assert.equal(sheet.toString('ascii',1,4),'PNG');
  // Start a valid decode and clear in the same task. Late load events must stay inert.
  await page.evaluate(async()=>{
    const c=document.createElement('canvas');
    const png=await new Promise(resolve=>c.toBlob(resolve));
    const dt=new DataTransfer();dt.items.add(new File([png],'late.png',{type:'image/png'}));
    const input=document.querySelector('#file');input.files=dt.files;
    input.dispatchEvent(new Event('change'));
    document.querySelector('#clear').click();
    await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
  });
  assert.equal(await page.evaluate(()=>urls.size),0);
  assert.deepEqual(await page.evaluate(()=>window.referenceEvidence()),[item]);
  assert.equal(await page.locator('#views canvas').count(),0);
  await click('#snapshots button');
  assert.deepEqual(await page.evaluate(()=>window.referenceEvidence()),[]);
  assert.deepEqual(errors,[]);
});

test('matching rejects repeated textures and requires 65 percent agreement from six patches',()=>{
  const stripes=x=>x%4<2?255:0;
  const repeated=frames.motion(gray(stripes),gray(x=>stripes(x+1)));
  assert.equal(repeated.support,0);
  assert.equal(repeated.dx,null);
  // Texture only at twenty patch centers. Translate individual patches
  // two pixels in either direction without crossing the next sample.
  const moved=(left,count=20)=>{
    const pixels=(x,y,after)=>{
      const col=Math.round((x-13)/12),row=Math.round((y-13)/12),i=row*5+col;
      if(col<0||col>=5||row<0||i>=count)return 128;
      const u=x-13-col*12-(after?(i<left?-2:2):0),v=y-13-row*12;
      if(Math.abs(u)>3||Math.abs(v)>3)return 128;
      return Math.floor(Math.abs(Math.sin(i*97+u*13+v*7)*8752)%1*255);
    };
    return frames.motion(gray((x,y)=>pixels(x,y,false)),gray((x,y)=>pixels(x,y,true)));
  };
  assert.equal(moved(13).agreement,.65);
  assert.equal(moved(13).dx,-2);
  assert.equal(moved(12).dx,null);
  assert.equal(moved(5,5).pan,false);
  assert.equal(moved(6,6).pan,true);
});
