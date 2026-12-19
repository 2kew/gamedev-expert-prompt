const {test}=require('node:test');
const assert=require('node:assert/strict');
const path=require('node:path');
const {pathToFileURL}=require('node:url');
const file=name=>pathToFileURL(path.resolve(__dirname,'../labs',name)).href;
const options={skip:!process.env.GUIDE_CHROME&&'Chrome unavailable'};

async function offline(t,cpu=false) {
  const browser=await require('playwright-core').chromium.launch({
    executablePath:process.env.GUIDE_CHROME,args:[cpu?'--disable-webgl':'--enable-unsafe-swiftshader']
  });
  const errors=[];
  t.after(async()=>{await browser.close();assert.deepEqual(errors,[]);});
  const page=await browser.newPage({offline:true});
  page.on('pageerror',e=>errors.push(e.message));
  page.on('console',m=>{if(/GL_INVALID|WebGL: INVALID/.test(m.text())) errors.push(m.text());});
  page.on('request',r=>{if(/^https?:/.test(r.url())) errors.push(r.url());});
  await page.goto(file('stage.js'));
  for(const name of ['scenes.js','stage.js']) await page.addScriptTag({url:file(name)});
  await page.evaluate(()=>{
    const get=HTMLCanvasElement.prototype.getContext;
    HTMLCanvasElement.prototype.getContext=function(type,...args) {
      const result=get.call(this,type,...args);
      if(type==='webgl2') window.gl=result;
      return result;
    };
    // Inspect each actual depth read before it is linearized by the pack.
    const original=LabStage;
    window.LabStage={...original,register(meta,frame) {
      return original.register(meta,f=>{
        if(f.gpu) {
          const depth=f.s.depth;
          f.s.depth=()=>{
            const z=depth();
            let lo=1,hi=0;
            for(const d of z) {lo=Math.min(lo,d);hi=Math.max(hi,d);}
            window.range=[lo,hi,z[Math.floor(z.length/2)+Math.floor(f.w/2)]];
            return z;
          };
        }
        return frame(f);
      });
    }};
    window.output=document.createElement('canvas');
    output.width=384;output.height=216;
    window.render=(side,tick,overlay=false)=>{
      side.seek(tick);
      const reading=side.render(output,overlay);
      const bytes=output.getContext('2d').getImageData(0,0,384,216).data;
      return {reading,hash:bytes.reduce((n,b)=>Math.imul(n^b,16777619),1)};
    };
  });
  await page.addScriptTag({url:file('image.js')});
  await page.evaluate(()=>{window.rows=LabScenes.filter(s=>s.pack==='image');});
  return page;
}

for(const cpu of [false,true]) test('Image pack offline, controls and reversible comparisons '+(cpu?'CPU':'GPU'),options,async t=>{
  const page=await offline(t,cpu);
  const ids=await page.evaluate(()=>rows.map(s=>s.id));
  assert.deepEqual(ids,Array.from({length:16},(_,i)=>'image-'+String(i+1).padStart(2,'0')));
  for(const [index,id] of ids.entries()) {
    const result=await page.evaluate(i=>{
      const scene=rows[i],tick=scene.diagnosticTick,[a,b]=scene.presets.map(p=>p.values);
      const A=scene.createSide('A'),B=scene.createSide('B');
      A.reset(a,42);B.reset(a,42);
      const first=render(A,tick),range=window.range;
      const match=render(B,tick);
      B.reset(b,42);
      const other=render(B,tick),overlay=render(A,tick,true);
      const sides=[A,B];
      const swapped=sides.reverse().map(side=>render(side,tick));
      const restored=sides.reverse().map(side=>render(side,tick));
      const sweeps=scene.controls.map(({key,min,max})=>[min,max].map(value=>{
        B.reset({...a,[key]:value},42);
        return render(B,tick);
      }));
      const after=render(A,tick);
      render(A,tick+2);
      const back=render(A,tick);
      A.dispose();B.dispose();
      return {first,match,other,overlay,sweeps,after,back,swapped,restored,range};
    },index);
    const {first,match,other,overlay,sweeps,after,back,restored,range}=result;
    const values=x=>x.reading.metrics.map(m=>m.value);
    assert.equal(first.reading.renderer,index>=13?'canvas':cpu?'diagram':'webgl2',id);
    if(!cpu&&index<13) assert.ok(range[1]-range[0]>.0001,id+' depth');
    for(const x of [first,other,...sweeps.flat()]) {
      assert.equal(values(x).length,2,id);
      assert.ok(values(x).every(Number.isFinite),id);
    }
    for(const x of [match,after,back]) assert.deepEqual(first,x,id);
    assert.deepEqual(result.swapped,[other,first],id);
    assert.deepEqual(restored,[first,other],id);
    assert.deepEqual(overlay.reading,first.reading,id);
    assert.notEqual(overlay.hash,first.hash,id);
    for(const [a,b] of [[first,other],...sweeps]) {
      assert.notEqual(a.hash,b.hash,id+' pixels');
      assert.notDeepEqual(values(a),values(b),id+' readings');
    }
  }
});

test('Image measurements follow projection, filter and pose mathematics',options,async t=>{
  const page=await offline(t);
  const result=await page.evaluate(()=>{
    function pair(index) {
      const scene=rows[index-1],side=scene.createSide('A');
      try {
        return scene.presets.map(p=>{
          side.reset(p.values);
          while(!side.seek(scene.diagnosticTick,3)) { /* bounded replay */ }
          const r=side.render(output);
          return {v:r.metrics.map(m=>m.value),samples:r.samples,source:r.source};
        });
      } finally {side.dispose();}
    }
    return rows.map((_,i)=>pair(i+1));
  });
  const F=108/Math.tan(19*Math.PI/180);
  function close(a,b) {assert.ok(Math.abs(a-b)<1e-5,a+' != '+b);}
  const [[light,heavy],[single,multi],[under,match],[reject,keep],[loose,tight],
    [small,native],[fine,coarse],[one,eight],[short,long],[near,far],[a,b],
    [seams,silhouette],[sparse,dense],[four,sixteen],[plain,dithered],[smooth,held]]=result;
  assert.ok(heavy.v[0]>light.v[0]&&multi.v[0]<single.v[0]);
  assert.equal(multi.samples,8);
  close(under.v[0],.9*2.4*F/240);close(match.v[0],0);
  assert.equal(reject.v[0],0);assert.ok(keep.v[0]>0);
  assert.ok(tight.v[0]>loose.v[0]&&tight.v[1]<loose.v[1]);
  assert.deepEqual(small.source,[96,54]);assert.deepEqual(native.source,[384,216]);
  assert.ok(small.v[0]<native.v[0]);assert.equal(native.v[0],61);
  assert.ok(coarse.v[1]<fine.v[1]&&eight.v[0]>one.v[0]);assert.equal(eight.samples,8);
  close(short.v[0],.9*Math.sin(2.8*.005/.9)*F/4);
  close(long.v[0],.9*Math.sin(2.8*.1/.9)*F/4);
  assert.ok(near.v[0]<far.v[0]&&near.v[1]>far.v[1]);
  assert.deepEqual([a.v[0],b.v[0]],[3,10]);
  assert.ok(seams.v[0]>silhouette.v[0]&&sparse.v[0]<dense.v[0]);
  assert.deepEqual([four.v[1],sixteen.v[1]],[4,16]);
  assert.ok(four.v[0]>sixteen.v[0]&&dithered.v[0]>plain.v[0]);
  assert.deepEqual(smooth.v,[3.25,0]);assert.deepEqual(held.v,[26,22.75]);
});

test('A passing slat occludes the plate. Device retry reconstructs the history of both sides',options,async t=>{
  const page=await offline(t);
  const data=await page.evaluate(async()=>{
    const s=rows[0],sides=['A','B'].map(key=>s.createSide(key));
    function reset() {sides.forEach((side,i)=>side.reset(s.presets[i].values,19));}
    reset();
    render(sides[0],18);
    const foreground=range[2];
    render(sides[0],20);
    const plate=range[2];
    const pair=()=>sides.map(side=>render(side,s.diagnosticTick));
    const before=pair();
    const lost=new Promise(resolve=>addEventListener('labstagecontextlost',()=>resolve(),{once:true}));
    gl.getExtension('WEBGL_lose_context').loseContext();
    await lost;
    const diagrams=pair();
    const retry=LabStage.retry();
    reset();
    const after=pair();
    sides.forEach(side=>side.dispose());
    return {foreground,plate,before,diagrams,retry,after};
  });
  assert.ok(data.foreground<data.plate);
  assert.ok(data.diagrams.every(d=>d.reading.fallback&&d.reading.renderer==='diagram'));
  assert.notEqual(data.diagrams[0].hash,data.diagrams[1].hash);
  assert.ok(data.retry);
  assert.deepEqual(data.after,data.before);
});

for(const cpu of [false,true])test('locked lens and shutter turnaround '+(cpu?'CPU':'GPU'),options,async t=>{
  const page=await offline(t,cpu);
  const values=await page.evaluate(()=>{
    function sample(n,v,tick,fov){
      const side=rows[n-1].createSide('A');
      try{
        side.reset(v,19,{fov});
        return render(side,tick).reading.metrics.map(m=>m.value);
      } finally {side.dispose();}
    }
    return [32,44].map(fov=>({
      error:sample(3,{speed:2.4,scale:0},12,fov)[0],
      turn:sample(9,{speed:2.8,shutter:100},63,fov)
    }));
  });
  for(const [i,{error,turn}] of values.entries()){
    const F=108/Math.tan([16,22][i]*Math.PI/180);
    assert.ok(Math.abs(error-F*.01)<1e-5);
    // The carriage reaches its turning point between 0.95 s and 1.05 s.
    const span=.9*(1-Math.sin(.45*2.8/.9))*F/4;
    assert.ok(Math.abs(turn[0]-span)<.01);
    assert.ok(turn[1]>0);
  }
});
