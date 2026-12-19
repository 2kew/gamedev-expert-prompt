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
          window.depth=[Math.min(...depth),depth[108*384+192],Math.max(...depth)];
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
  await page.addScriptTag({url:file('terrain.js')});
  return page;
}

for(const cpu of [false,true])test('terrain experiments, independent controls, matching and replay on '+
  (cpu?'CPU':'WebGL'),options,async t=>{
  const page=await offline(t,cpu);
  const rows=await page.evaluate(()=>{
    return LabScenes.filter(s=>s.pack==='terrain').map(scene=>{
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
      const sweeps=scene.controls.map(c=>[c.min,c.max].map(value=>run(b,{...left,[c.key]:value})));
      const stable=render(a,tick);
      a.dispose();b.dispose();
      return {id:scene.id,swaps,replay,first,second,again,mid,matched,overlay,stable,sweeps,depth,otherDepth,view};
    });
  });
  assert.equal(rows.length,16);
  const failures=[];
  for(const [i,r] of rows.entries()){
    const {id,first,second,again,mid,matched,overlay,stable,sweeps,depth,otherDepth,view}=r;
    assert.equal(id,'terrain-'+String(i+1).padStart(2,'0'));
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
      assert.ok(depth[0]>0&&depth[0]<depth[1]&&depth[1]<depth[2],id+' '+depth);
      assert.notDeepEqual(depth,otherDepth,id);
    }
    const values=r=>r.metrics.map(m=>m.value?.toFixed(m.precision)??null);
    if(cpu&&i===14)assert.equal(first.metrics[0].value,null);
    else assert.ok(Number.isFinite(first.metrics[0].value),id);
    const changes=(a,b,label)=>{
      if(a.hash===b.hash||JSON.stringify(values(a))===JSON.stringify(values(b)))
        failures.push([id,label,a.hash===b.hash,values(a),values(b)]);
    };
    changes(first,second,'presets');
    if(!(cpu&&i===14)&&values(first)[0]===values(second)[0])failures.push([id,'primary',values(first),values(second)]);
    changes(first,mid,'timeline');
    assert.equal(sweeps.length,2);
    sweeps.forEach(([a,b],k)=>changes(a,b,'control '+k));
    if(i===12){
      assert.equal(first.metrics[1].value,0,'closed cave');
      assert.ok(second.metrics[1].value>0,'open tunnel');
    }
    if(i===13)assert.equal(sweeps[0][0].metrics[0].value,0,'full mesh matches reference');
    if(i===14&&!cpu){
      assert.ok(first.metrics[0].value>0,'open seam');
      assert.equal(second.metrics[0].value,0,'covered seam');
    }
    if(i===15)assert.ok(first.metrics[0].value<second.metrics[0].value,'detour lowers grade');
  }
  assert.deepEqual(failures,[]);
});

test('terrain context loss, unavailable GPU pixels and retry',options,async t=>{
  const page=await offline(t);
  const data=await page.evaluate(async()=>{
    const scene=LabScenes.find(s=>s.id==='terrain-15');
    const pair=['A','B'].map(label=>scene.createSide(label));
    const run=()=>pair.map((side,i)=>{
      side.reset(scene.presets[i].values,1729);
      return render(side,scene.diagnosticTick);
    });
    const before=run();
    const event=new Promise(resolve=>addEventListener('labstagecontextlost',()=>resolve(),{once:true}));
    gl.getExtension('WEBGL_lose_context').loseContext();
    await event;
    const lost=pair.map(s=>render(s,scene.diagnosticTick));
    const retry=LabStage.retry(),after=run();
    pair.forEach(s=>s.dispose());
    return {before,lost,retry,after};
  });
  assert.ok(data.retry);
  for(const [i,r] of data.lost.entries()){
    assert.equal(r.renderer,'diagram');
    assert.equal(r.metrics[0].value,null);
    assert.deepEqual(r.metrics[1],data.before[i].metrics[1]);
  }
  assert.deepEqual(data.before,data.after);
});
test('shoreline uses the measured wet cells, empty plots have no roots, and departure has no bend charge',()=>{
  const vm=require('node:vm'), fs=require('node:fs'), rows=[],context={window:{LabStage:{
    register:(meta,frame)=>rows.push({meta,frame})
  }}};
  const src=fs.readFileSync(path.resolve(__dirname,'../labs/terrain.js'),'utf8');
  vm.runInNewContext(src.replace('  function route(h,v)', '  globalThis.route=route; function route(h,v)'),context);
  const run=(number,t,v={})=>{
    const {meta,frame}=rows[number-1], skip=()=>{};
    let ground;
    const plot={lineTo:(x,y)=>assert.ok(Number.isFinite(x+y)),beginPath:skip,stroke:skip,translate:skip,fillRect:skip,fillText:skip};
    const s={camera:skip,light:skip,clear:skip,scaleBar:skip,mesh:g=>{ground??=g;},rod:skip,sphere:skip,project:p=>p};
    const {metrics}=frame({s,t,w:384,h:216,gpu:false,seed:1729,annotate:fn=>fn(plot),
      v:{...meta.presets[0].values,...v},metric:(label,n,unit,precision)=>({label,value:Number.isFinite(n)?n:null,unit,precision})});
    return {ground,metrics:metrics.map(m=>m.value)};
  };
  for(const minutes of [6,52]){
    const {ground,metrics:[area,level]}=run(7,4,{minutes});
    let wet=0;
    for(let i=0;i<49*33;i++){
      const water=ground.colors[3*i]===.08;
      assert.equal(water,ground.positions[3*i+1]===level);
      if(water)wet+=.01*([0,48].includes(i%49)?.5:1)*(i<49||i>=49*32?.5:1);
    }
    assert.ok(wet>0&&Math.abs(wet-area)<1e-8);
  }
  const {metrics:[area,highest]}=run(10,0,{limit:5});
  assert.equal(area,0);assert.equal(highest,null);
  assert.equal(run(16,0).metrics[0],null);
  // A one-row obstruction directly up from the start favors a diagonal
  // over climbing it twice if only actual changes of heading incur costs.
  const h=new Float64Array(49*33);h[31*49+24]=.7;
  const trail=context.route(h,{penalty:1,bend:4});
  assert.notEqual(trail[1],31*49+24);
});
