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
    args:disable?['--disable-webgl','--disable-accelerated-2d-canvas']:['--enable-unsafe-swiftshader']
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
        // Isolate helmet, pelvis and limb joints so the platform cannot pass the depth check.
        if(f.gpu&&window.jointsOnly){
          const s=f.s,skip=()=>{};
          f={...f,s:{...s,box:skip,rod:skip,mesh:skip,shadow:skip,
            sphere(p,r,mat,rotation){
              if(['chalk','slate','copper'].includes(mat))s.sphere(p,r,mat,rotation);
            }}};
        }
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
  await page.addScriptTag({url:file('motion.js')});
  return page;
}

for(const cpu of [false,true])test('motion experiments, independent controls, matching and replay on '+
  (cpu?'CPU':'WebGL'),options,async t=>{
  const page=await offline(t,cpu);
  const rows=await page.evaluate(()=>{
    return LabScenes.filter(s=>s.pack==='motion').map(scene=>{
      const a=scene.createSide('A'),b=scene.createSide('B');
      const [{values:left},{values:right}]=scene.presets,tick=scene.diagnosticTick;
      const run=(side,v,camera)=>{side.reset(v,1729,camera);return render(side,tick);};
      window.measure=window.jointsOnly=true;
      run(a,left);
      const depth=window.depth;
      run(b,left,{eye:[-2,4.7,6.5]});
      const otherDepth=window.depth;
      window.measure=window.jointsOnly=false;
      const first=run(a,left),view=run(b,left,{eye:[-2,4.7,6.5]});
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
    assert.equal(id,'motion-'+String(i+1).padStart(2,'0'));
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
      assert.ok(depth[0]>0&&depth[0]<depth[1]&&depth[1]<1&&depth[2]>150,id+' '+depth);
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
    const expected=[
      2*Math.sin(75*Math.PI/360),.48,.6,10,0,
      1.34-.059-1.16-Math.cos(Math.PI/9)*Math.sqrt(.31**2-((.4**2+.31**2-.29**2)/.8)**2),
      null,55,-.17,-.14,.89*.35,null,76.5,65*Math.sin(.35*Math.PI),.168-.28*36/91,null
    ][i];
    if(expected!==null)assert.ok(Math.abs(primary-expected)<1e-6,id+' '+primary);
    if(i===6)assert.ok(primary>second.metrics[0].value&&second.metrics[0].value<.02);
    if(i===11)assert.ok(primary>second.metrics[0].value&&primary>2);
    if(i===15)assert.ok(primary>.5*.27&&primary<second.metrics[0].value&&second.metrics[0].value<Math.PI*(.675**2+.25**2));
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

test('motion context loss, simulated readings and retry',options,async t=>{
  const page=await offline(t);
  const data=await page.evaluate(async()=>{
    const scenes=LabScenes.filter(s=>s.pack==='motion');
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

// Check the actual rig links independently of projection and rasterization.
test('motion joints stay connected, feet plant and footprint starts at crate area',()=>{
  const rows=[],noop=()=>{};
  require('node:vm').runInNewContext(require('node:fs').readFileSync(path.resolve(__dirname,'../labs/motion.js'),'utf8'),
    {window:{LabStage:{register:(meta,frame)=>rows.push({meta,frame})}}});
  function sample(n,t,preset=0){
    const mm=x=>Math.round(x*1000);
    const {meta,frame}=rows[n-1],arms=[],legs=[],boots=[],spine=[];
    const s={camera:noop,light:noop,clear:noop,scaleBar:noop,mesh:noop,sphere:noop,shadow:noop,
      group:(p,r,draw)=>draw(),
      box:(p,size)=>{if(size[2]===.256)boots.push([...p].map(mm));},
      rod:(a,b,r,mat)=>{
        const d=Math.hypot(...a.map((x,i)=>x-b[i]));
        if(mat==='copper'&&r===.076)spine.push(d);
        if(mat!=='slate')return;
        if(r===.055*.66||r===.048*.66)arms.push(d);
        if(r===.076*.66||r===.064*.66)legs.push(d);
      }};
    const {metrics}=frame({s,t,v:meta.presets[preset].values,annotate:noop,metric:(label,value)=>({label,value})});

    assert.deepEqual(arms.map(mm),[310,290,310,290]);
    assert.deepEqual(legs.map(mm),[435,435,435,435]);
    if(n===7)assert.deepEqual(spine.map(mm),[110,110,110,110]);
    return {boots,metrics:metrics.map(m=>m.value)};
  }
  for(let n=1;n<=16;n++)for(const p of [0,1]){
    const start=sample(n,0,p);
    if(n===16)assert.equal(start.metrics[0],.5*.27);
    if(n===2){
      assert.deepEqual(sample(2,1,p).boots[0],sample(2,1.2,p).boots[0]);
      assert.deepEqual(sample(2,.7,p).boots[1],sample(2,.95,p).boots[1]);
    }
    if(n===12){
      const end=start.metrics[0];
      assert.ok(end<=rows[11].meta.duration);
      assert.ok(Math.abs(sample(12,end,p).metrics[1])<=.01);
      assert.ok(Math.abs(sample(12,end-1/60,p).metrics[1])>.01);
    }
    for(const t of [.25,.5,.75,1,1.25,1.5,1.75,2]){
      const {boots,metrics}=sample(n,t,p);
      if([9,12,15,16].includes(n))assert.deepEqual(boots,start.boots);
      if(n===10)assert.equal(metrics[0],start.metrics[0]);
      if(n===11&&p===1)assert.ok(metrics[0]<1e-9);
      if(n===14&&p===1)assert.ok(metrics[0]<1e-9);
    }
  }
});
