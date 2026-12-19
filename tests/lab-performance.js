// Optional offline benchmark. Emit one JSON record per lab per viewport.
'use strict';
const path = require('node:path');
const {pathToFileURL} = require('node:url');
const {chromium} = require('playwright-core');
const url = pathToFileURL(path.resolve(__dirname,'../labs/index.html')).href;
const requested = new Set(process.argv.slice(2));

async function benchmark(browser,viewport) {
  const page = await browser.newPage({offline:true,viewport});
  const errors = [];
  page.on('pageerror',error=>errors.push(error.message));
  await page.goto(url+'#movement');
  const info = await page.evaluate(()=>{
    const gl=document.createElement('canvas').getContext('webgl2');
    const ext=gl?.getExtension('WEBGL_debug_renderer_info');
    return {device:ext?gl.getParameter(ext.UNMASKED_RENDERER_WEBGL):null,
      ids:LabScenes.filter(s=>s.pack).map(s=>s.id)};
  });
  const ids=info.ids.filter(id=>!requested.size||requested.has(id));
  if(ids.length!==(requested.size||96))throw Error('Unknown or missing experiments');
  for(const id of ids){
    await page.evaluate(id=>{location.hash=id;},id);
    await page.waitForFunction(id=>document.title.startsWith(LabScenes.find(s=>s.id===id).title)
      && document.querySelector('.stage').ariaBusy==='false',id);
    const result=await page.evaluate(async id=>{
      const $=selector=>document.querySelector(selector);
      const stage=$('.stage'),time=$('#time'),play=$('#play');
      const delay=ms=>new Promise(resolve=>setTimeout(resolve,ms));
      const times=[];
      const observer=new MutationObserver(()=>{
        if(stage.ariaBusy==='false')times.push(performance.now());
      });
      observer.observe(stage,{attributes:true,attributeFilter:['aria-busy']});
      const until=async ratio=>{
        const start=performance.now();
        time.value=Number(time.max)*ratio;
        time.dispatchEvent(new Event('input'));
        while(stage.ariaBusy==='true'){
          if(performance.now()-start>20000)throw Error(id+' seek did not finish');
          await delay(4);
        }
        if($('#save').disabled)throw Error(id+' missing paired readings');
        return performance.now()-start;
      };
      LabStage.memory(true);
      $('#replay').click();
      await delay(2000);
      times.length=0;
      const start=performance.now();
      await delay(10000);
      const elapsed=performance.now()-start;
      observer.disconnect();
      const paused=play.getAttribute('aria-label')==='Play';
      if(!paused)play.click();
      const intervals=times.slice(1).map((x,i)=>x-times[i]);
      const perSecond=Array.from({length:10},(_,i)=>times.filter(t=>
        t>=start+i*1000 && t<start+(i+1)*1000).length).sort((a,b)=>a-b);
      const seek=[];
      let reference;
      for(let i=0;i<10;i++){
        await until(.9);
        seek.push(await until(.1));
        const readings=$('.readings tbody').textContent;
        if(i&&readings!==reference)throw Error(id+' replay readings changed');
        reference=readings;
      }
      $('#save').click();
      const capture=labEvidence().find(c=>c.id===id);
      $('dialog[open]').close();
      const percentile=(values,p)=>values.sort((a,b)=>a-b)[Math.ceil(p*values.length)-1]??null;
      return {grid:capture.grid,renderer:capture.sources.A.renderer,fallback:capture.sources.A.fallback,
        peakStageBytes:LabStage.memory().peak,medianFps:(perSecond[4]+perSecond[5])/2,
        paused,pairedFps:times.length*1000/elapsed,medianPairMs:percentile(intervals,.5),
        p95PairMs:percentile(intervals,.95),p95BackMs:percentile(seek,.95)};
    },id);
    console.log(JSON.stringify({id,viewport,browser:browser.version(),device:info.device,...result}));
    if(errors.length)throw Error(errors.join('\n'));
  }
  await page.close();
}

(async()=>{
  if(!process.env.GUIDE_CHROME)throw Error('Set GUIDE_CHROME to the local Chrome executable.');
  const browser=await chromium.launch({executablePath:process.env.GUIDE_CHROME});
  try {
    for(const viewport of [{width:1366,height:768},{width:390,height:844}])await benchmark(browser,viewport);
  } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
