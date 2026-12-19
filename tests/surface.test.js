// Offline Chromium setup and GUIDE_CHROME are documented in docs/stage.md.
const {test}=require('node:test');
const assert=require('node:assert/strict');
const {readFileSync}=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const source=name=>readFileSync(path.join(__dirname,'../labs',name+'.js'),'utf8');
const scenes=[];
vm.runInNewContext(source('surface'),{
  window:{LabStage:{register:(meta,frame)=>scenes.push({...meta,frame})}}
});

function diagram(n,preset,overrides={},time=1.5) {
  const scene=scenes[n-1],noop=()=>{};
  const f={w:384,h:216,gpu:false,t:time,camera:{},paint:noop,annotate:noop,
    v:{...scene.presets[preset].values,...overrides},
    s:{camera:noop,clear:noop,light:noop,scaleBar:noop,
      project:([x,y])=>[192+x*69,108-y*69,.99]},
    metric:(label,value,unit,precision)=>({label,value,unit,precision})};
  return scene.frame(f).metrics.map(m=>m.value);
}

test('surface register, bounded controls and independent diagram models',()=>{
  assert.equal(scenes.length,16);
  for(const [i,s] of scenes.entries()) {
    assert.equal(s.id,'surface-'+String(i+1).padStart(2,'0'));
    assert.equal(s.renderer,'G');
    assert.equal(s.pack,'surface');
    assert.ok(s.duration<=12&&s.markers.some(m=>m.t===s.diagnosticTime));
    assert.equal(s.controls.length,2);
    for(const {key,min,max,step} of s.controls) for(const {values} of s.presets) {
      const x=values[key],ticks=(x-min)/step;
      assert.ok(x>=min&&x<=max&&Math.abs(ticks-Math.round(ticks))<1e-6,s.id+' '+key);
    }
    const a=diagram(i+1,0),b=diagram(i+1,1);
    assert.equal(a.length,2);
    assert.ok([...a,...b].every(Number.isFinite));
    assert.notEqual(a[0],b[0],s.id);
  }
  for(const n of [1,2,4,5,7,8,9,10,11,12,15,16]) {
    const x=diagram(n,0)[0],y=diagram(n,1)[0];
    assert.ok(n===15||n===16?x>y:x<y,scenes[n-1].id);
  }
  for(const n of [3,6,14]) assert.ok(diagram(n,0)[0]>diagram(n,1)[0],scenes[n-1].id);
  const t=diagram(6,0,{thickness:80,absorption:8})[0];
  assert.ok(Math.abs(t-diagram(6,0,{thickness:40,absorption:16})[0])<1e-8);
  assert.ok(Math.abs(diagram(10,0,{depth:40})[0]/diagram(10,0,{depth:20})[0]-2)<1e-8);
  const peak=diagram(5,0,{radius:30,thickness:30})[1];
  assert.ok(peak>1&&peak<2);
  assert.equal(diagram(12,0,{split:0})[0],0);
  assert.ok(diagram(13,0)[0]>=400&&diagram(13,1)[0]<=700);
});

test('surface GPU and CPU sweeps, matched pairs, depth, rewind, context loss and retry',
  {skip:!process.env.GUIDE_CHROME&&'Set GUIDE_CHROME for offline Chromium'},async t=>{
    const browser=await require('playwright-core').chromium.launch({
      executablePath:process.env.GUIDE_CHROME,args:['--enable-unsafe-swiftshader']
    });
    const errors=[];
    t.after(async()=>{await browser.close();assert.deepEqual(errors,[]);});
    const page=await browser.newPage({offline:true});
    page.on('pageerror',e=>errors.push(e.message));
    page.on('console',m=>{if(/GL_INVALID|WebGL: INVALID/.test(m.text())) errors.push(m.text());});
    page.on('request',r=>{if(/^https?:/.test(r.url())) errors.push(r.url());});
    for(const name of ['scenes','stage']) await page.addScriptTag({content:source(name)});
    // The near probe is submitted first. If depth testing is disabled the
    // following magenta box or the sample itself will cover it.
    await page.evaluate(()=>{
      const get=HTMLCanvasElement.prototype.getContext;
      HTMLCanvasElement.prototype.getContext=function(type,...args) {
        const ctx=get.call(this,type,...args);
        if(type==='webgl2') window.device=ctx;
        return ctx;
      };
      const stage=window.LabStage;
      window.LabStage={...stage,register:(meta,frame)=>stage.register(meta,f=>{
        if(window.probe) {
          const camera=f.s.camera;
          f.s.camera=options=>{
            camera(options);
            const at=t=>options.eye.map((p,k)=>p+t*(options.target[k]-p));
            f.s.box(at(.24),.09,{color:'#00ff00',unlit:true});
            f.s.box(at(.52),.14,{color:'#ff00ff',unlit:true});
          };
        }
        const state=frame(f);
        if(window.probe) window.probeDepth=f.s.depth()[107*384+192];
        return state;
      })};
      window.output=document.createElement('canvas');
      output.width=384;output.height=216;
      const ctx=output.getContext('2d');
      window.pixels=()=>ctx.getImageData(0,0,384,216).data;
      window.sample=(side,tick=90,overlay=false)=>{
        side.seek(tick);
        const {metrics,renderer,description}=side.render(output,overlay);
        let hash=1;
        for(const value of pixels()) hash=Math.imul(hash^value,16777619);
        return {hash,metrics,renderer,description};
      };
    });
    await page.addScriptTag({content:source('surface')});
    for(const {id} of scenes) for(const cpu of [false,true]) {
      const r=await page.evaluate(({id,cpu})=>{
        const scene=LabScenes.find(s=>s.id===id),[left,right]=scene.presets.map(p=>p.values);
        const a=scene.createSide('A',{},{cpu}),b=scene.createSide('B',{},{cpu});
        function reset(side,v) {side.reset(v,57);return sample(side);}
        function delta(p,q) {
          let changed=0;
          for(let i=0;i<p.length;i+=4)
            if(Math.abs(p[i]-q[i])+Math.abs(p[i+1]-q[i+1])+Math.abs(p[i+2]-q[i+2])>15) changed++;
          return changed;
        }
        const first=reset(a,left),before=pixels(),second=reset(b,right);
        const changed=delta(before,pixels()),overlay=sample(b,90,true);
        const edits=scene.controls.map(({key,min,max})=>{
          const lo=reset(b,{...right,[key]:min}),previous=pixels();
          const hi=reset(b,{...right,[key]:max});
          return {key,lo,hi,count:delta(previous,pixels())};
        });
        const stable=sample(a),equal=reset(b,left);
        const swapped=[reset(a,right),sample(b)],restored=[reset(a,left),reset(b,right)];
        const moving=sample(a,scene.durationTicks-1),reverse=sample(a);
        const small=document.createElement('canvas');small.width=192;small.height=108;
        const resized=a.render(small).metrics;
        let probe;
        if(!cpu) {
          window.probe=true;
          sample(a);
          probe={depth:window.probeDepth,color:Array.from(pixels().slice(4*(108*384+192),4*(108*384+192)+3))};
          window.probe=false;
        }
        a.dispose();b.dispose();
        return {first,second,changed,overlay,edits,stable,equal,swapped,restored,moving,reverse,resized,probe};
      },{id,cpu});
      const tag=id+(cpu?' CPU':' GPU');
      assert.equal(r.first.renderer,cpu?'diagram':'webgl2',tag);
      assert.equal(r.first.metrics.length,2);
      assert.ok(r.changed>100,tag+' pixels '+r.changed);
      for(const [i,m] of r.first.metrics.entries()) {
        assert.notEqual(m.value.toFixed(m.precision),r.second.metrics[i].value.toFixed(m.precision),
          tag+' '+m.label);
      }
      assert.notEqual(r.second.hash,r.overlay.hash,tag);
      assert.deepEqual(r.second.metrics,r.overlay.metrics,tag);
      for(const {key,count,lo,hi} of r.edits) {
        assert.ok(count>40,tag+' '+key+' changed '+count+' pixels');
        assert.ok([...lo.metrics,...hi.metrics].every(m=>Number.isFinite(m.value)),tag+' '+key);
        assert.ok(lo.metrics.some((m,i)=>m.value.toFixed(m.precision)!==
          hi.metrics[i].value.toFixed(m.precision)),tag+' '+key+' readings');
      }
      for(const same of [r.stable,r.equal,r.reverse]) assert.deepEqual(same,r.first,tag);
      assert.deepEqual(r.resized,r.first.metrics,tag);
      assert.deepEqual(r.swapped,[r.second,r.first],tag);
      assert.deepEqual(r.restored,[r.first,r.second],tag);
      assert.notEqual(r.moving.hash,r.first.hash,tag+' playback');
      if(!cpu) {
        assert.deepEqual(r.probe.color,[0,255,0],tag);
        assert.ok(r.probe.depth>0&&r.probe.depth<.96,tag);
      }
    }
    // The screen's green face hides the moving amber strips. Opening the
    // perforations should expose both more amber and more moving pixels.
    const exposed=await page.evaluate(()=>{
      const screen=LabScenes.find(s=>s.id==='surface-16'), side=screen.createSide('A');
      try{
        return screen.presets.map(({values})=>{
          side.reset(values,57);
          sample(side,0);
          const start=pixels();
          sample(side,90);
          const end=pixels();
          let amber=0,moving=0;
          for(let y=84;y<132;y++)for(let x=150;x<234;x++){
            const k=(384*y+x)*4;
            if(end[k]>200&&end[k+1]>140&&end[k+2]<130)amber++;
            if(Math.abs(start[k]-end[k])>100)moving++;
          }
          return {amber,moving};
        });
      }finally{side.dispose();}
    });
    assert.ok(exposed[1].amber>exposed[0].amber+200,JSON.stringify(exposed));
    assert.ok(exposed[1].moving>exposed[0].moving+200,JSON.stringify(exposed));
    const recovery=await page.evaluate(async()=>{
      const scene=LabScenes.find(s=>s.id==='surface-03');
      function create() {
        const side=scene.createSide('A');
        side.reset(scene.presets[1].values,57,{fov:33});
        return side;
      }
      const a=create(),before=sample(a);
      const lost=new Promise(resolve=>addEventListener('labstagecontextlost',()=>resolve(),{once:true}));
      window.device.getExtension('WEBGL_lose_context').loseContext();
      await lost;
      const fallback=sample(a);a.dispose();
      if(!LabStage.retry()) throw Error('Unable to recover WebGL');
      const b=create(),after=sample(b);b.dispose();
      return {before,fallback,after};
    });
    assert.equal(recovery.fallback.renderer,'diagram');
    assert.equal(recovery.before.renderer,'webgl2');
    assert.deepEqual(recovery.before,recovery.after);
  });

test('wax texture and plot use the same two-unit scale, and the rail span ends on graduations',()=>{
  const noop=()=>{},plot=[],degrees=[];
  let red=0,bar;
  const s={mesh:noop,rod:noop,camera:noop,clear:noop,light:noop,shadow:noop,
    box:([x,y,z])=>{if(y===.094&&z===.308)degrees.push(x);},
    scaleBar:(a,b)=>{bar=[a[0],b[0]];},
    texture:(w,h,data)=>{for(let i=0;i<data.length;i+=4)red=Math.max(red,data[i]);}};
  const {metrics}=scenes[4].frame({s,v:{radius:30,thickness:30},t:1.5,gpu:true,w:384,h:216,
    metric:(label,value,unit,precision)=>({label,value,unit,precision}),
    annotate:fn=>fn({fillRect:noop,fillText:noop,beginPath:noop,stroke:noop,lineTo:(x,y)=>plot.push((209-y)/25)})});
  const peak=metrics[1].value;
  assert.ok(Math.abs(peak/2-Math.max(...plot))<1e-6);
  assert.equal(red,Math.round(255*(.21+.79*peak/2)));
  assert.ok(bar.every(x=>degrees.some(v=>Math.abs(v-x)<1e-8)));
  assert.ok(Math.abs(bar[1]-bar[0]-.5)<1e-8);
});
