// Use the offline browser setup documented in docs/stage.md for image checks.
const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const source=file=>fs.readFileSync(path.join(__dirname,'../labs',file+'.js'),'utf8');
const experiments=[];
vm.runInNewContext(source('light'),{
  window:{LabStage:{register:(scene,frame)=>experiments.push({...scene,frame})}}
});

// These checks exercise scene calculations independently of the browser.
// A real stage with depth and a separate forced fallback is exercised below.
function read(n,preset,overrides={},time) {
  const scene=experiments[n-1],t=time??scene.diagnosticTime;
  const empty=()=>{};
  const s=new Proxy({
    group:(p,r,fn)=>fn(),project:([x,y])=>[x*60,y*60,1]
  },{get:(target,name)=>target[name]||empty});
  const f={s,v:{...scene.presets[preset].values,...overrides},t,tick:60*t,
    w:384,h:216,state:{},gpu:true,camera:{},paint:empty,annotate:empty,
    metric:(label,value,unit,precision,provenance='simulated')=>({label,value,unit,precision,provenance})};
  return scene.frame(f).metrics.map(m=>m.value);
}

test('sixteen light experiments use bounded controls and two distinct, repeatable diagnostics',()=>{
  assert.equal(experiments.length,16);
  for(const [i,scene] of experiments.entries()) {
    const n=i+1;
    assert.equal(scene.id,'light-'+String(n).padStart(2,'0'));
    assert.equal(scene.renderer,n<=14?'G':'P');
    assert.equal(scene.pack,'light');
    assert.ok(scene.duration<=12 && Number.isInteger(scene.diagnosticTime*60));
    assert.ok(scene.markers.some(m=>m.t===scene.diagnosticTime));
    assert.equal(scene.controls.length,2);
    const a=read(n,0),b=read(n,1);
    assert.equal(a.length,2);
    assert.ok([...a,...b].every(Number.isFinite));
    assert.notEqual(a[0],b[0],scene.id);
    assert.deepEqual(a,read(n,0),scene.id);
    for(const {key,min,max,step} of scene.controls) {
      for(const {values} of scene.presets) {
        const x=values[key],steps=(x-min)/step;
        assert.ok(x>=min && x<=max && Math.abs(steps-Math.round(steps))<1e-7,scene.id+' '+key);
      }
      for(const value of [min,max]) {
        const edge=read(n,1,{[key]:value});
        assert.ok(edge.every(Number.isFinite),scene.id+' '+key);
      }
    }
  }
});

test('sample intervals, transport, shadows, radiometry and planar signals follow the declared models',()=>{
  assert.equal(read(1,0,{steps:8})[0],.5);
  const transmittance=read(2,0,{extinction:.1})[0]/100;
  assert.ok(Math.abs(read(2,0,{extinction:.2})[0]/100-transmittance**2)<1e-10);
  assert.ok(read(3,1)[0]>read(3,0)[0]+30);
  assert.ok(read(4,1)[0]<read(4,0)[0]);
  assert.ok(read(5,1)[0]<read(5,0)[0]);
  const bounces=Array.from({length:6},(_,i)=>read(6,0,{bounces:i})[0]);
  assert.equal(bounces[0],0);
  for(let i=1;i<bounces.length;i++) assert.ok(bounces[i]>bounces[i-1]);
  assert.ok(read(7,1)[0]>read(7,0)[0]);
  assert.ok(read(8,1)[0]>read(8,0)[0]);
  assert.equal(read(9,0,{height:1,radius:.5})[0],40);
  assert.equal(read(10,0,{bias:.1,slope:1.25})[0],12.5);
  assert.equal(read(11,1,{resolution:128})[0],3.125);
  assert.ok(read(12,1)[0]>read(12,0)[0]);
  assert.ok(Math.abs(read(13,0,{height:1,cone:60})[0]-2/Math.sqrt(3))<1e-10);
  assert.ok(Math.abs(read(14,0,{height:1,separation:1})[0]-Math.sqrt(8))<1e-10);
  assert.equal(read(15,0,{},1)[1],4);
  assert.equal(read(15,1,{},1)[1],4);
  assert.ok(Math.abs(read(15,1,{},1+read(15,1)[0])[1]-.2)<1e-8);
  assert.equal(read(16,0,{threshold:2.5})[0],0);
  assert.ok(read(16,1)[0]>read(16,0)[0]);
});

test('offline light frames match across sides, resets, reverse seeks, overlays and diagram readings',
  {skip:!process.env.GUIDE_CHROME && 'Set GUIDE_CHROME to run offline Chromium tests'},async t=>{
    const browser=await require('playwright-core').chromium.launch({
      executablePath:process.env.GUIDE_CHROME,args:['--enable-unsafe-swiftshader']
    });
    const errors=[];
    t.after(async()=>{await browser.close();assert.deepEqual(errors,[]);});
    const page=await browser.newPage({offline:true});
    page.on('pageerror',e=>errors.push(e.message));
    page.on('console',m=>{if(/GL_INVALID|WebGL: INVALID/.test(m.text())) errors.push(m.text());});
    for(const name of ['scenes','stage','light']) await page.addScriptTag({content:source(name)});
    const results=await page.evaluate(()=>{
      const get=HTMLCanvasElement.prototype.getContext;
      HTMLCanvasElement.prototype.getContext=function(type,...args) {
        const ctx=get.call(this,type,...args);
        if(type==='webgl2') window.stageGL=ctx;
        return ctx;
      };
      const canvas=document.createElement('canvas');
      canvas.width=384;canvas.height=216;
      const ctx=canvas.getContext('2d');
      return LabScenes.filter(scene=>scene.pack==='light').map(scene=>{
        const {id,diagnosticTick:tick,presets,controls}=scene;
        const a=scene.createSide('A'),b=scene.createSide('B'),cpu=scene.createSide('A',{},{cpu:true});
        function render(side,at=tick,overlay=false) {
          side.seek(at);
          const result=side.render(canvas,overlay);
          const pixels=ctx.getImageData(0,0,384,216).data;
          let hash=1;
          for(const value of pixels) hash=Math.imul(hash^value,16777619);
          return {hash,metrics:result.metrics,renderer:result.renderer};
        }
        const left=presets[0].values,right=presets[1].values;
        a.reset(left,53); b.reset(right,53);
        const first=render(a);
        const before=ctx.getImageData(0,0,384,216).data;
        const second=render(b);
        const after=ctx.getImageData(0,0,384,216).data;
        let changed=0;
        for(let k=0;k<before.length;k+=4) {
          const delta=Math.abs(before[k]-after[k])+Math.abs(before[k+1]-after[k+1])+Math.abs(before[k+2]-after[k+2]);
          if(delta>15) changed++;
        }
        const overlay=render(b,tick,true);
        const edits=controls.map(({key,min,max})=>{
          b.reset({...right,[key]:right[key]===max?min:max},53);
          return render(b).hash;
        });
        b.reset(left,53);
        const equal=render(b);
        render(a,scene.durationTicks-1);
        const rewind=render(a);
        const smaller=document.createElement('canvas');
        smaller.width=192;smaller.height=108;
        const resized=a.render(smaller).metrics;
        a.reset(right,53);b.reset(left,53);
        const swapped=[render(a),render(b)];
        a.reset(left,53);b.reset(right,53);
        const restored=[render(a),render(b)];
        cpu.reset(left,53);
        const cpuA=render(cpu);
        cpu.reset(right,53);
        const cpuB=render(cpu);
        const cpuEdits=controls.map(({key,min,max})=>{
          cpu.reset({...right,[key]:right[key]===max?min:max},53);
          return render(cpu).hash;
        });
        a.dispose();b.dispose();cpu.dispose();
        return {id,first,second,changed,overlay,edits,equal,rewind,resized,swapped,restored,cpuA,cpuB,cpuEdits};
      });
    });
    const crops=await page.evaluate(()=>{
      const scene=LabScenes.find(s=>s.id==='light-11');
      const output=document.createElement('canvas');
      output.width=256; output.height=144;
      const draw=CanvasRenderingContext2D.prototype.drawImage;
      const samples=[];
      CanvasRenderingContext2D.prototype.drawImage=function(raw,...args) {
        if(args.length===8) {
          const [x,y,w,h]=args;
          const data=raw.getContext('2d').getImageData(x,y,w,h).data;
          const red=Array.from(data).filter((v,i)=>i%4===0);
          samples.push({args,dark:red.filter(v=>v<50).length,lit:red.filter(v=>v>200).length});
        }
        return draw.call(this,raw,...args);
      };
      try {
        for(const tick of [180,0]) for(const yaw of [35,5,45]) {
          const side=scene.createSide('A',{},{width:256,height:144});
          side.reset({resolution:yaw===35?256:32,yaw},1,{fov:32});
          side.seek(tick); side.render(output,true); side.dispose();
        }
      } finally { CanvasRenderingContext2D.prototype.drawImage=draw; }
      return samples;
    });
    assert.equal(crops.length,6);
    for(const [i,crop] of crops.entries()) {
      assert.deepEqual(crop.args,crops[i-i%3].args);
      assert.ok(Math.min(crop.lit,crop.dark)>100,JSON.stringify(crop));
    }
    assert.notDeepEqual(crops[0].args,crops[3].args);

    const recovery=await page.evaluate(async()=>{
      const scene=LabScenes.find(s=>s.id==='light-02');
      const out=document.createElement('canvas');
      out.width=384; out.height=216;
      const side=scene.createSide('A');
      const reset=()=>side.reset(scene.presets[1].values,42,{fov:32});
      const sample=()=>{
        side.seek(180);
        const reading=side.render(out);
        return {reading,pixels:out.toDataURL()};
      };
      reset();
      const before=sample();
      const lost=new Promise(resolve=>addEventListener('labstagecontextlost',()=>resolve(),{once:true}));
      window.stageGL.getExtension('WEBGL_lose_context').loseContext();
      await lost;
      const cpu=sample();
      if(!LabStage.retry()) throw Error('Retry failed');
      reset();
      side.seek(240); side.render(out);
      const after=sample();
      side.dispose();
      return {before:before.reading,cpu:cpu.reading,after:after.reading,same:before.pixels===after.pixels};
    });
    assert.equal(recovery.cpu.renderer,'diagram');
    assert.deepEqual(recovery.cpu.metrics,recovery.before.metrics);
    assert.equal(recovery.after.renderer,'webgl2');
    assert.deepEqual(recovery.after,recovery.before);
    assert.ok(recovery.same);
    assert.equal(results.length,16);
    for(const [i,r] of results.entries()) {
      const {id,first,second,overlay,edits,equal,rewind,resized,swapped,restored,cpuA,cpuB}=r;
      assert.equal(first.renderer,i<14?'webgl2':'canvas',id);
      assert.notEqual(first.hash,second.hash,id);
      assert.ok(r.changed>=100,id+' needs at least 100 visibly changed pixels at the diagnostic tick');
      for(const [j,hash] of edits.entries()) assert.notEqual(hash,second.hash,id+' control '+j);
      assert.notDeepEqual(first.metrics,second.metrics,id);
      assert.notEqual(second.hash,overlay.hash,id+' overlay');
      assert.deepEqual(second.metrics,overlay.metrics,id);
      assert.deepEqual(first,equal,id);
      assert.deepEqual(first,rewind,id);
      assert.deepEqual(first.metrics,resized,id);
      assert.deepEqual(swapped,[second,first],id);
      assert.deepEqual(restored,[first,second],id);
      assert.equal(cpuA.renderer,i<14?'diagram':'canvas',id);
      assert.notEqual(cpuA.hash,cpuB.hash,id+' diagram');
      for(const [j,hash] of r.cpuEdits.entries()) assert.notEqual(hash,cpuB.hash,id+" CPU control "+j);
      assert.deepEqual(cpuA.metrics,first.metrics,id);
      assert.deepEqual(cpuB.metrics,second.metrics,id);
    }
  });
