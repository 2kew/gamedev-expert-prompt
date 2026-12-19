// Run with GUIDE_CHROME and playwright-core as in tests/stage.test.js.
const {test}=require('node:test');
const assert=require('node:assert/strict');
const path=require('node:path');
const {pathToFileURL}=require('node:url');
const file=name=>pathToFileURL(path.resolve(__dirname,'../labs',name)).href;
const options={skip:!process.env.GUIDE_CHROME && 'Chrome unavailable'};

async function offline(t,disable=false) {
  const browser=await require('playwright-core').chromium.launch({
    executablePath:process.env.GUIDE_CHROME,
    args:disable?['--disable-webgl']:['--enable-unsafe-swiftshader']
  });
  const errors=[];
  t.after(async()=>{await browser.close();assert.deepEqual(errors,[]);});
  const page=await browser.newPage({offline:true});
  page.on('pageerror',e=>errors.push(e.message));
  page.on('console',m=>{if(/GL_INVALID|WebGL: INVALID/.test(m.text()))errors.push(m.text());});
  page.on('request',r=>{if(/^https?:/.test(r.url()))errors.push(r.url());});
  await page.goto(file('stage.js'));
  for(const name of ['scenes.js','stage.js'])await page.addScriptTag({url:file(name)});
  await page.evaluate(()=>{
    const get=HTMLCanvasElement.prototype.getContext;
    HTMLCanvasElement.prototype.getContext=function(type,...args){
      const result=get.call(this,type,...args);
      if(type==='webgl2')window.gl=result;
      return result;
    };
    const stage=LabStage;
    window.LabStage={...stage,register(meta,frame){
      return stage.register(meta,f=>{
        const result=frame(f);
        if(f.gpu&&window.measure){
          const depth=f.s.depth();
          const occupied=depth.filter(d=>d<1);
          window.depth=[Math.min(...occupied),Math.max(...occupied),occupied.length];
        }
        return result;
      });
    }};
    const output=document.createElement('canvas');
    output.width=384;output.height=216;
    window.render=(side,tick,overlay=false)=>{
      side.seek(tick);
      const reading=side.render(output,overlay);
      const data=output.getContext('2d').getImageData(0,0,384,216).data;
      let hash=1;
      for(const b of data)hash=Math.imul(hash^b,16777619);
      return {hash,...reading};
    };
  });
  await page.addScriptTag({url:file('dynamics.js')});
  return page;
}

for(const cpu of [false,true])test('dynamics experiments, independent controls, matching and replay on '+
  (cpu?'CPU':'WebGL'),options,async t=>{
  const page=await offline(t,cpu);
  const rows=await page.evaluate(()=>{
    return LabScenes.filter(s=>s.pack==='dynamics').map(scene=>{
      const a=scene.createSide('A'),b=scene.createSide('B');
      const [{values:left},{values:right}]=scene.presets,tick=scene.diagnosticTick;
      const run=(side,v,camera)=>{side.reset(v,1729,camera);return render(side,tick);};
      window.measure=true;
      const first=run(a,left),depth=window.depth;
      const view=run(b,left,{eye:[-2,4.7,6.5]}),otherDepth=window.depth;
      window.measure=false;
      const second=run(b,right),overlay=render(a,tick,true);
      const pair=[a,b],swaps=[];
      for(let i=0;i<2;i++){
        pair.reverse();
        swaps.push(pair.map(side=>render(side,tick).hash));
      }
      const mid=render(a,tick/2),again=render(a,tick),matched=run(b,left);
      const fresh=scene.createSide('B');
      fresh.reset(left,1729);
      const replay=render(fresh,tick/2);
      fresh.dispose();
      const sweeps=[left,right].flatMap(base=>scene.controls.map(c=>
        [c.min,c.max].map(value=>run(b,{...base,[c.key]:value}))));
      const stable=render(a,tick);
      a.dispose();b.dispose();
      return {id:scene.id,swaps,replay,first,second,again,mid,matched,overlay,stable,sweeps,depth,otherDepth,view};
    });
  });
  assert.equal(rows.length,16);
  const failures=[];
  for(const [i,r] of rows.entries()){
    const {id,first,second,again,mid,matched,overlay,stable,sweeps,depth,otherDepth,view}=r;
    assert.equal(id,'dynamics-'+String(i+1).padStart(2,'0'));
    assert.equal(first.renderer,cpu?'diagram':'webgl2',id);
    assert.equal(first.metrics.length,2);
    assert.deepEqual(r.swaps,[[second.hash,first.hash],[first.hash,second.hash]],id);
    assert.deepEqual(mid,r.replay,id);
    assert.deepEqual(first,again,id);
    assert.deepEqual(first,matched,id);
    assert.deepEqual(first,stable,id);
    assert.deepEqual(first.metrics,overlay.metrics,id);
    assert.notEqual(first.hash,overlay.hash,id);
    assert.notEqual(first.hash,view.hash,id);
    if(!cpu){
      assert.ok(depth[0]>0&&depth[0]<depth[1]&&depth[1]<1&&depth[2]>1000,id+' '+depth);
      assert.notDeepEqual(depth,otherDepth,id);
    }
    const values=r=>r.metrics.map(m=>m.value?.toFixed(m.precision)??null);

    for(const sample of [first,second,mid,...sweeps.flat()]){
      assert.equal(sample.renderer,first.renderer,id);
      for(const metric of sample.metrics){
        assert.equal(metric.provenance,'simulated',id);
        assert.ok(Number.isFinite(metric.value),id);
      }
    }
    // Independent checks of the solver outputs at the comparison tick.
    const primary=first.metrics[0].value;
    if(i===0)assert.ok(Math.abs(primary-100*25/(45*2.85))<1e-6);
    if(i===1)assert.ok(primary>0&&primary>second.metrics[0].value);
    if(i===2)assert.ok(Math.abs(primary-.19*Math.hypot(.45,.89)/Math.hypot(.75,.15))<1e-6);
    if(i===3)assert.ok(Math.abs(primary-2.2*(1-Math.exp(-(1.1**2)*2)))<1e-6);
    if(i===4)assert.equal(primary,9);
    if(i===5)assert.equal(primary,1);
    if(i===6)assert.equal(primary,0);
    if(i===7)assert.ok(Math.abs(primary-(.35/.3+.5))<1e-6);
    if(i===8)assert.ok(Math.abs(primary-2*.35**4)<1e-6);
    if(i===9)assert.ok(Math.abs(primary-16/(2*.2*9.81))<1e-6);
    if(i===10)assert.ok(primary>.19&&primary<.24);
    if(i===12){
      const x=primary/2;
      assert.ok(Math.abs(Math.hypot(x+.5,.9)-Math.hypot(x-.5,.9)-.325)<.001);
    }
    if(i===11)assert.ok(primary>0&&primary<Math.sqrt(9.81*.05));
    if(i===13)assert.equal(primary,.175);
    if(i===14)assert.ok(Math.abs(primary-.6)<.005);
    if(i===15)assert.ok(Math.abs(primary-.95*.6)<=.95/30+.0001);
    const changes=(a,b,label)=>{
      if(a.hash===b.hash||JSON.stringify(values(a))===JSON.stringify(values(b)))
        failures.push([id,label,a.hash===b.hash,values(a),values(b)]);
    };
    changes(first,second,'presets');
    if(values(first).some((v,i)=>v===values(second)[i]))failures.push([id,'readings',values(first),values(second)]);
    if(first.hash===mid.hash)failures.push([id,'timeline']);
    assert.equal(sweeps.length,4);
    sweeps.forEach(([a,b],k)=>changes(a,b,'control '+k));
  }
  assert.deepEqual(failures,[]);
});

test('dynamics context loss, simulated readings and retry',options,async t=>{
  const page=await offline(t);
  const data=await page.evaluate(async()=>{
    const scenes=LabScenes.filter(s=>s.pack==='dynamics');
    const pair=scenes.flatMap(scene=>['A','B'].map(label=>scene.createSide(label)));
    const run=()=>pair.map((side,i)=>{
      const scene=scenes[Math.floor(i/2)];
      side.reset(scene.presets[i%2].values,1729);
      return render(side,scene.diagnosticTick);
    });
    const before=run();
    const event=new Promise(resolve=>addEventListener('labstagecontextlost',()=>resolve(),{once:true}));
    gl.getExtension('WEBGL_lose_context').loseContext();
    await event;
    const lost=pair.map((s,i)=>render(s,scenes[Math.floor(i/2)].diagnosticTick));
    const retry=LabStage.retry(),after=run();
    pair.forEach(s=>s.dispose());
    return {before,lost,retry,after};
  });
  assert.ok(data.retry);
  assert.equal(data.lost.length,32);
  for(const [i,r] of data.lost.entries()){
    assert.equal(r.renderer,'diagram');
    assert.deepEqual(r.metrics[0],data.before[i].metrics[0]);
    assert.deepEqual(r.metrics[1],data.before[i].metrics[1]);
  }
  assert.deepEqual(data.before,data.after);
});
test('crest handoff keeps the surface continuous and the plume stays inside the tank',()=>{
  const rows=[],noop=()=>{};
  require('node:vm').runInNewContext(require('node:fs').readFileSync(path.resolve(__dirname,'../labs/dynamics.js'),'utf8'),
    {window:{LabStage:{register:(metadata,frame)=>rows.push(frame)}}});
  const run=(n,v,t)=>{
    const meshes=[],s={camera:noop,light:noop,clear:noop,scaleBar:noop,box:noop,rod:noop,mesh:m=>meshes.push(m.positions)};
    rows[n-1]({s,v,t,annotate:noop,metric:(label,value,unit,precision)=>({label,value,unit,precision})});
    return meshes;
  };
  const lambda=2.6,k=2*Math.PI/lambda,depth=1.2,time=5/Math.sqrt(9.81*Math.tanh(k*depth)/k);
  const [a]=run(12,{lambda,depth},time-.0001),[b]=run(12,{lambda,depth},time+.0001);
  assert.ok(a.length>1000&&a.every((v,i)=>Math.abs(v-b[i])<.0002));
  for(const speed of [.15,.95])for(const shear of [0,.6]){
    const [,beads]=run(15,{speed,shear},4);
    assert.equal(beads.length,180*6*3);
    assert.ok(beads.every((v,i)=>i%3!==0||Math.abs(v)<2.8));
  }
});
