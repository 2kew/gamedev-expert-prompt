// Run with GUIDE_CHROME and playwright-core as in docs/guide.md.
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
  page.on('console',m=>{if(/GL_INVALID|WebGL: INVALID/.test(m.text())) errors.push(m.text());});
  page.on('request',r=>{if(/^https?:/.test(r.url())) errors.push(r.url());});
  await page.goto(file('stage.js'));
  await page.addScriptTag({url:file('scenes.js')});
  await page.addScriptTag({url:file('stage.js')});
  await page.evaluate(()=>{
    window.output=document.createElement('canvas');
    output.width=384;output.height=216;
    window.meta={id:'demo',duration:4,renderer:'G',markers:[{t:1,label:'check'}]};
    window.center=()=>Array.from(output.getContext('2d').getImageData(192,108,1,1).data);
  });
  return page;
}

test('offline depth occlusion, texture and chained post passes at locked dimensions',options,async t=>{
  const page=await offline(t);
  const data=await page.evaluate(()=>{
    let depth,projected,spatial;
    const scene=LabStage.register(meta,({s,metric,v,annotate})=>{
      s.camera({eye:[0,0,4],target:[0,0,0]});
      s.sourceSize(192,108);
      s.box([v.x,0,1],[1,1,.2],{color:'#ffffff',shader:'color=texture(pattern,uv).rgb;',
        uniforms:{pattern:s.texture(1,1,new Uint8Array([255,0,0,255]))}});
      s.box([0,0,-1],[2,2,.1],{color:'#0000ff',unlit:true});
      s.box([0,.68,1],[.32,.24,.2],{color:'#ffff00',unlit:true},undefined,0);
      projected=s.project([0,0,v.x?-.95:1.1]);
      depth=s.depth()[54*192+96];
      s.post('color.g=amount;', {amount:.5});
      s.post('color.g*=.5;');
      const map=s.depth();
      const [x,y,z]=s.project([0,.68,1.1]);
      const column=Math.floor(x/2),row=Math.floor(y/2);
      spatial={top:map[(107-row)*192+column],bottom:map[row*192+column],z};
      const bytes=s.pixels();
      annotate(c=>{c.fillStyle='lime'; c.fillRect(180,100,25,20);});
      return {metrics:[metric('depth',depth,'',6,'measured'),metric('red',bytes[4*(108*384+192)])],
        description:'Moving foreground'};
    });
    const side=scene.createSide('A');
    return [0,2,0].map((x,i)=>{
      side.reset({x}); side.seek(60);
      const reading=side.render(output,i===2);
      return {reading,projected,depth,spatial,center:center()};
    });
  });
  for(const {reading,projected,depth,spatial} of data) {
    assert.equal(reading.renderer,'webgl2');
    assert.deepEqual(reading.source,[192,108]);
    assert.ok(Math.abs(spatial.top-spatial.z)<.00001 && spatial.bottom>spatial.top+.001);
    assert.deepEqual(reading.grid,[384,216]);
    assert.ok(Math.abs(depth-projected[2])<.00001,JSON.stringify({depth,projected}));
  }
  // Consecutive RGBA8 passes can round either way at half a code point.
  for(const d of data.slice(0,2)) assert.ok(Math.abs(d.center[1]-63.75)<=1);
  assert.deepEqual(data.map(d=>[d.center[0],d.center[2]]),[[255,0],[0,255],[0,0]]);
  assert.equal(data[2].center[1],255);
  assert.deepEqual(data[0].reading,data[2].reading);
  assert.ok(data[0].depth<data[1].depth);
});

test('station articulation, instancing, side isolation, repeatability and CPU diagram',options,async t=>{
  const page=await offline(t);
  const data=await page.evaluate(()=>{
    const scene=LabStage.register(meta,f=>{
      const {s,t,v,metric}=f;
      s.coast();
      const grip=s.gauge([.25,0,.04],Math.sin(t)*v.travel);
      const j=s.mannequin([-.12,0,0],t,{stride:.2,grip});
      s.vane([-.98,0,-.5],t);
      const dist=(a,b)=>Math.hypot(...a.map((x,i)=>x-b[i]));
      return {description:'Gauge',metrics:[metric('Grip X',grip[0]),metric('Elbow Z',j.rightElbow[2])],
        lengths:[dist(j.rightShoulder,j.rightElbow),dist(j.rightElbow,j.rightHand)],gap:dist(j.rightHand,grip)};
    });
    const a=scene.createSide('A'),b=scene.createSide('B'),cpu=scene.createSide('A',{},{cpu:true});
    for(const s of [a,b,cpu]) s.reset({travel:.5},77);
    function render(side,tick) {
      side.seek(tick);side.render(output);
      const pixels=output.getContext('2d').getImageData(0,0,384,216).data;
      return {...side.read(),hash:pixels.reduce((n,b)=>Math.imul(n^b,16777619),1),
        shades:new Set(pixels).size};
    }
    const first=render(a,56),other=render(b,56),moving=render(a,123);
    b.reset({travel:1},77);
    const changed=render(b,56),again=render(a,56),diagram=render(cpu,56);
    for(const s of [a,b,cpu]) s.dispose();
    return {first,other,moving,changed,again,diagram};
  });
  assert.equal(data.first.renderer,'webgl2');
  assert.ok(data.first.shades>80);
  assert.deepEqual(data.first,data.other);
  assert.deepEqual(data.first,data.again);
  assert.notEqual(data.first.hash,data.moving.hash);
  assert.notEqual(data.first.hash,data.changed.hash);
  assert.notDeepEqual(data.first.metrics,data.changed.metrics);
  assert.ok(data.first.gap<1e-6);
  assert.deepEqual(data.first.lengths.map(x=>Math.round(x*100)),[30,26]);
  assert.equal(data.diagram.renderer,'diagram');
  assert.equal(data.diagram.fallback,true);
  assert.deepEqual(data.first.metrics,data.diagram.metrics);
  assert.ok(data.diagram.shades>40);
});

test('bounded replay includes every temporal frame, survives redraws and backwards seeks',options,async t=>{
  const page=await offline(t);
  const r=await page.evaluate(()=>{
    const scene=LabStage.register({...meta,temporal:true,
      step({state,random}) {state.x=(state.x||0)+random();}},f=>{
      const {s,state,metric}=f;
      s.box([0,.8,0],[1,1,1],'brass');
      if(f.first) state.total=(state.total||0)+f.tick;
      return {description:'Replay',metrics:[metric('sum',state.total),metric('rng',state.x)]};
    });
    const side=scene.createSide('A');
    side.reset({},123);
    const bounded=side.seek(15,5);
    side.seek(15);
    const a=side.render(output),again=side.render(output);
    side.seek(4);side.render(output);side.seek(15);
    return {a,again,bounded,replay:side.render(output)};
  });
  assert.equal(r.bounded,false);
  assert.equal(r.a.metrics[0].value,120);
  assert.deepEqual(r.a,r.again);
  assert.deepEqual(r.a,r.replay);
});

test('WebGL disabled preserves interactive diagram, planar signals and legacy scenes',options,async t=>{
  const page=await offline(t,true);
  const r=await page.evaluate(()=>{
    const g=LabStage.register(meta,({s,gpu,v,metric})=>{
      s.sphere([0,.85,0],v.r,'copper');
      return {description:'Radius',metrics:[metric('radius',v.r),metric('pixels',gpu?s.pixels().length:null)]};
    });
    const side=g.createSide('B');side.reset({r:.42});side.seek(12);
    const diagram=side.render(output);
    const p=LabStage.register({...meta,renderer:'P'},({paint,metric})=>{
      paint(c=>{c.fillStyle='red';c.fillRect(0,0,384,216);});
      return {description:'Red',metrics:[metric('red',1),metric('blue',0)]};
    });
    const signal=p.createSide('A').render(output),color=center();
    const old=LabScenes.slice(0,9).map(scene=>{
      const s=LabStage.adapt(scene).createSide('A');
      s.reset(scene.presets[0].values,123);s.seek(60);
      const {description,metrics}=s.render(output);
      s.dispose();
      return description.includes(metrics[0].label+' '+metrics[0].value) && description!==scene.question;
    });
    return {diagram,signal,color,old,retry:LabStage.retry()};
  });
  assert.ok(r.diagram.fallback);
  assert.equal(r.diagram.metrics[1].value,null);
  assert.equal(r.retry,false);
  assert.equal(r.signal.renderer,'canvas');
  assert.deepEqual(r.color,[255,0,0,255]);
  assert.ok(r.old.every(Boolean));
});

test('light-space occlusion darkens receivers and survives device loss and retry',options,async t=>{
  const page=await offline(t);
  const r=await page.evaluate(async()=>{
    const get=HTMLCanvasElement.prototype.getContext;
    let gl,devices=0;
    HTMLCanvasElement.prototype.getContext=function(type,...args) {
      const result=get.call(this,type,...args);
      if(type==='webgl2') {gl=result;devices++;}
      return result;
    };
    const scene=LabStage.register(meta,({s,v,gpu,metric})=>{
      s.light({position:[-1,3,1],shadows:v.shadow});
      s.box([0,-.05,0],[5,.1,4],'chalk');
      s.box([0,.6,0],[.5,1.2,.5],'copper');
      const luma=gpu?s.pixels().reduce((a,b)=>a+b,0):null;
      return {description:'Shadow',metrics:[metric('light',luma),metric('height',1.2)]};
    });
    const side=scene.createSide('A'),b=scene.createSide('B');
    side.reset({shadow:true});b.reset({shadow:false});
    side.seek(31);b.seek(31);
    const before=side.render(output),bright=b.render(output);
    let steps=0;
    const replay=LabStage.register({...meta,step(){steps++;}},()=>({metrics:[]})).createSide('A');
    replay.seek(100);
    steps=0;
    const lost=new Promise(resolve=>addEventListener('labstagecontextlost',()=>resolve(),{once:true}));
    gl.getExtension('WEBGL_lose_context').loseContext();
    await lost;
    const budget=[replay.seek(102,3),steps,replay.seek(102,100),steps,replay.render(output).tick];
    replay.dispose();
    const diagram=side.render(output),other=b.render(output);
    const retry=LabStage.retry();
    side.reset({shadow:true});side.seek(31);
    return {budget,before,bright,diagram,other,retry,after:side.render(output),devices};
  });
  assert.ok(r.before.metrics[0].value<r.bright.metrics[0].value);
  assert.deepEqual(r.budget,[false,3,true,103,102]);
  assert.equal(r.devices,2);
  assert.equal(r.diagram.renderer,'diagram');
  assert.equal(r.other.renderer,'diagram');
  assert.equal(r.diagram.tick,31);
  assert.equal(r.diagram.metrics[0].value,null);
  assert.ok(r.retry);
  assert.deepEqual(r.before,r.after);
});

test('calibration, camera overrides and presentation annotations preserve the raw grid',options,async t=>{
  const page=await offline(t);
  const r=await page.evaluate(()=>{
    const scene=LabStage.register({...meta,id:'light-09'},f=>{
      const {s,metric}=f;
      s.camera({eye:[0,.85,4]});
      s.box([0,.85,0],[1,1,1],{color:'#ff0000',unlit:true});
      s.scaleBar([-.5,.2,0],[.5,.2,0]);
      s.inset(182,98,20,20,12,8);
      const p=s.project([.5,.85,0]);
      return {metrics:[metric('Red',s.pixels()[4*(108*384+192)]),metric('Screen X',p[0])],
        description:'Calibration sphere grid'};
    });
    const side=scene.createSide('A');
    const raw=side.render(output);
    const overlay=side.render(output,true);
    const c=output.getContext('2d'),pixel=(x,y)=>Array.from(c.getImageData(x,y,1,1).data);
    const patches=[pixel(10,205),pixel(20,205),pixel(40,40)];
    side.reset({},1,{eye:[0,.85,6]});
    output.width=320;output.height=180;
    return {raw,overlay,patches,far:side.render(output)};
  });
  assert.deepEqual(r.raw,r.overlay);
  assert.deepEqual(r.patches,[[118,118,118,255],[255,255,255,255],[255,0,0,255]]);
  assert.ok(r.far.metrics[1].value<r.raw.metrics[1].value);
  assert.deepEqual(r.far.grid,[384,216]);
});

test('side canvases, retained views and GL scratch share a recoverable 48 MiB limit',options,async t=>{
  const page=await offline(t);
  const r=await page.evaluate(()=>{
    const rejected=fn=>{
      try { fn(); return false; }
      catch(e) { if(e instanceof RangeError && /48 MiB/.test(e.message)) return true; throw e; }
    };
    const scene=LabStage.register(meta,({s,v,state})=>{
      if(v.keep) {
        const data=new Uint8Array(v.keep*1024*1024);
        state.views=[data,data.subarray(1)];
      }
      if(v.large) { s.sourceSize(2048,2048); s.depth(); }
      return {metrics:[]};
    });
    const big=()=>scene.createSide('B',{},{width:2048,height:2048,cpu:true});
    const a=big(),b=big(),c=big();
    const full=rejected(()=>scene.createSide('A'));
    c.dispose(); c.dispose();
    a.reset({keep:12}); a.render(output);
    b.reset({keep:5});
    const retained=rejected(()=>b.render(output));
    a.dispose(); b.dispose();
    const gpu=scene.createSide('A');
    gpu.reset({large:true});
    const scratch=rejected(()=>gpu.render(output));
    gpu.reset();
    const recovered=gpu.render(output).renderer;
    gpu.dispose();
    const again=[big(),big(),big()];
    again.forEach(side=>side.dispose());
    return {full,retained,scratch,recovered};
  });
  assert.deepEqual(r,{full:true,retained:true,scratch:true,recovered:'webgl2'});
});

test('diagram calibration removes fill, near-vertical views keep yaw and inset ruler tracks source',options,async t=>{
  const page=await offline(t);
  const r=await page.evaluate(()=>{
    let axis;
    const scene=LabStage.register(meta,({s})=>{
      s.camera({eye:[.001,4,0],target:[0,0,0]});
      axis=s.project([0,0,-1]);
      s.light({power:0,fill:1});
      s.box([0,0,0],[2,1,2],'#ffffff');
      s.sourceSize(192,108);
      s.inset(180,100,16,16,12,8);
      return {metrics:[]};
    });
    const render=calibration=>{
      const side=scene.createSide('A',{},{cpu:true,calibration});
      side.render(output,true);
      side.dispose();
      return center()[0];
    };
    const lit=render(false),dark=render(true);
    const ruler=output.getContext('2d').getImageData(12,75,10,1).data;
    return {lit,dark,axis,white:Array.from(ruler).filter((x,i)=>i%4===0&&x===255).length};
  });
  assert.ok(r.lit>200 && r.dark===0);
  assert.ok(r.axis[0]>240 && Math.abs(r.axis[1]-108)<.01);
  assert.equal(r.white,8);
});
test('a half-size source keeps sharp binary steps inside the pixel inspector',options,async t=>{
  const page=await offline(t);
  const pixels=await page.evaluate(()=>{
    const scene=LabStage.register(meta,({s})=>{
      s.sourceSize(192,108);
      s.camera({eye:[0,0,3],target:[0,0,0]});
      s.box([0,0,0],[6,4,.1],{shader:'color=vec3(mod(floor(gl_FragCoord.x),2.));'});
      s.inset(180,100,16,16,12,8);
      return {metrics:[]};
    });
    const side=scene.createSide('A');
    try{
      side.seek(0);side.render(output,true);
      const reds=(x,y,w)=>Array.from(output.getContext('2d').getImageData(x,y,w,1).data).filter((_,i)=>i%4===0);
      return {raw:reds(16,32,48),display:reds(185,105,12)};
    }finally{side.dispose();}
  });
  assert.ok(pixels.display.some(n=>n>0&&n<255));
  assert.deepEqual([...new Set(pixels.raw)].sort((a,b)=>a-b),[0,255]);
  assert.deepEqual(pixels.raw.slice(8),pixels.raw.slice(0,-8).map(n=>255-n));
});
test('a supersampled inspector preserves alternating native columns and retained reads count once',options,async t=>{
  const page=await offline(t);
  const result=await page.evaluate(()=>{
    const scene=LabStage.register(meta,({s,state,v})=>{
      if(v.large){
        // 24 MiB of color and depth + 12 MiB readback + small locked grids.
        // A second charge for the retained view would exceed the 48 MiB limit.
        s.sourceSize(2048,1536);
        state.pixels=s.pixels();
        s.texture(2048,1536,state.pixels);
        return {metrics:[]};
      }
      s.sourceSize(v.size,216);
      s.camera({eye:[0,0,3],target:[0,0,0]});
      s.box([0,0,0],[15,4,.1],{shader:'color=vec3(mod(floor(gl_FragCoord.x),2.));'});
      s.inset(176,100,20,16,12,8);
      return {metrics:[]};
    });
    const side=scene.createSide('A');
    try{
      const widths=[768,576].map(size=>{
        side.reset({size});side.render(output,true);
        const row=output.getContext('2d').getImageData(16,32,64,1).data;
        return Array.from(row).filter((_,i)=>i%4===0);
      });
      side.reset({large:true});
      return [widths,side.render(output,false).renderer];
    }finally{side.dispose();}
  });
  assert.equal(result[1],'webgl2');
  for(const [i,row] of result[0].entries()){
    const period=i?8:2;
    assert.deepEqual([...new Set(row)].sort((a,b)=>a-b),[0,255]);
    assert.deepEqual(row.slice(period),row.slice(0,-period).map(n=>255-n));
  }
});
