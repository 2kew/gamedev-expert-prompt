// Run from the project root with node --test tests/scenes.test.js.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');

global.window = {};
require('../labs/scenes.js');
const scenes = window.LabScenes;
const scene = id => scenes.find(item => item.id === id);

// Record the draw calls, including gradient definitions and style changes.
// This exercises the offline script without a browser or a canvas dependency.
function frame(s,t,values,overlay=false,seed=1729) {
  const ops=[];
  let depth=0;
  const ctx = {};
  const record = (name,...args) => {
    if(name==='globalAlpha') assert.ok(args[0]>=0 && args[0]<=1,s.id+' invalid alpha '+args[0]);
    for (const value of args) if(typeof value==='number' && !Number.isFinite(value))
      assert.fail(s.id+' passed an invalid number to '+name);
    ops.push([name,...args]);
  };
  for(const name of ['fillRect','beginPath','moveTo','lineTo','arc','stroke','fill','clip',
    'translate','rotate','scale']) ctx[name]=(...a)=>record(name,...a);
  for(const name of ['createLinearGradient','createRadialGradient']) {
    ctx[name]=(...a)=>{
      record(name,...a);
      return {addColorStop(...values) {record('stop',...values);}};
    };
  }
  ctx.save=()=>{depth++;record('save');};
  ctx.restore=()=>{depth--;record('restore');};
  for(const style of ['fillStyle','strokeStyle','lineWidth','globalAlpha','globalCompositeOperation'])
    Object.defineProperty(ctx,style,{set(v){record(style,typeof v==='object'?'gradient':v);}});
  const metrics=s.draw(ctx,t,values,overlay,seed);
  assert.equal(depth,0);
  assert.ok(metrics.length>=2 && metrics.length<=4);
  for(const m of metrics) assert.ok(m.label && Number.isFinite(m.value) && typeof m.unit==='string');
  return {metrics,commands:JSON.stringify(ops)};
}

test('nine complete comparisons with exact published field guide links',()=>{
  const catalog=fs.readFileSync(require.resolve('../web/catalog.js'),'utf8');
  const terms = new Set(Array.from(catalog.matchAll(/"term":"([^"]+)"/g),m=>m[1]));
  assert.deepEqual(scenes.map(s=>s.id),['movement','combat','light','camera','materials','animation','ai','audio','vfx']);
  for(const s of scenes) {
    assert.ok(s.title && s.question && s.prompt && s.input && s.terms.length);
    for(const term of s.terms) assert.ok(terms.has(term),term);
    assert.equal(s.presets.length,2);
    for(const {values} of s.presets) {
      assert.deepEqual(Object.keys(values).sort(),s.controls.map(c=>c.key).sort());
      for(const {key,min,max,step} of s.controls) {
        assert.ok(values[key]>=min && values[key]<=max);
        assert.ok(Number.isInteger((values[key]-min)/step));
      }
    }
    for(const marker of s.markers) assert.ok(marker.label && marker.t>=0 && marker.t<=s.duration);
  }
});

test('frames reproduce after a scrub, and diagnostic overlays leave all metrics unchanged',()=>{
  for(const s of scenes) {
    const [a,b]=s.presets.map(p=>Object.freeze({...p.values}));
    const t=s.duration*.42;
    const before=frame(s,t,a);
    frame(s,s.duration,b,true);
    frame(s,0,b);
    const again=frame(s,t,a),diagnostic=frame(s,t,a,true);
    assert.ok(before.commands===again.commands,s.id);
    assert.deepEqual(before.metrics,again.metrics);
    assert.deepEqual(before.metrics,diagnostic.metrics);
    assert.ok(before.commands!==diagnostic.commands,s.id);
  }
});

test('every tuning control changes the drawing at one or more timeline markers',()=>{
  for(const s of scenes) {
    const base=s.presets[0].values;
    for(const {key,min,max} of s.controls) {
      const changed=s.markers.some(({t})=>{
        const low=frame(s,t,{...base,[key]:min});
        const high=frame(s,t,{...base,[key]:max});
        return low.commands!==high.commands;
      });
      assert.ok(changed,s.id+' '+key);
    }
  }
});

function values(id,t,overrides={},side=0) {
  const s=scene(id);
  return Object.fromEntries(frame(s,t,{...s.presets[side].values,...overrides}).metrics.map(m=>[m.label,m.value]));
}
test('jump apex, hitstop and camera reversal follow their input schedules',()=>{
  const apex=values('movement',1.4,{gravity:600,speed:300});
  assert.equal(apex['Up speed'],0);
  assert.equal(apex.Height,75);
  assert.equal(values('movement',2,{gravity:600,speed:300}).Height,0);
  const contact=values('combat',.7,{windup:250,stop:200});
  assert.equal(contact['Time frozen'],150);
  assert.equal(contact['Target travel'],0);
  assert.ok(values('combat',.8,{windup:250,stop:200})['Target travel']>0);
  assert.ok(values('camera',1.4).Lead>0);
  assert.ok(values('camera',4.5).Lead<0);
});
test('soft shadows, rough reflections and foot placement use the edited settings',()=>{
  assert.equal(values('light',2.5,{soft:0,mist:100,ev:2})['Far edge blur'],0);
  assert.ok(values('light',2.5,{soft:24})['Far edge blur']>60);
  assert.ok(values('materials',2,{rough:90})['Half-power area']>values('materials',2,{rough:5})['Half-power area']);
  assert.equal(values('animation',2,{ik:100},1)['Boot offset'],0);
  assert.ok(Math.abs(values('animation',2,{ik:0},1)['Boot offset'])>8);
});
test('roof greenery stays on the same world tiles as the camera crosses seams',()=>{
  for(const t of [0,.6,1.4,2.8,4.6,6]) {
    const {commands,metrics}=frame(scene('camera'),t,{zone:0,damp:0,lead:0});
    const scroll=metrics.find(m=>m.label==='Camera X').value;
    const leaves=JSON.parse(commands).filter(([op,x,y,w,h])=>op==='fillRect' && y===210 && w===17 && h===3);
    assert.ok(leaves.length>=4);
    for(const [,x] of leaves) {
      const world=x+scroll-10;
      assert.ok(Math.abs(world-132*Math.round(world/132))<.51);
    }
  }
});
test('the courier goes around the vent with clearance for head, boots and scarf',()=>{
  const s=scene('ai');
  for(let i=0;i<=60*s.duration;i++) {
    const t=i/60;
    const ops=JSON.parse(frame(s,t,s.presets[0].values).commands);
    const [,x,y]=ops.find(([op])=>op==='translate');
    const [,left,top,w,h]=ops.find(([op,,,w,h])=>op==='fillRect' && w===44 && h===133);
    // At 0.8 scale the scarf extends 28px left and the head reaches 40px up.
    assert.ok(x+16<=left || x-28>=left+w || y-40>=top+h || y<=top,'collision at '+t);
    if(t===2.7) assert.ok(x>left+w && y-13<top+h);
  }
});
test('a long-range guard skirts the vent when pursuing the courier and returning',()=>{
  const s=scene('ai');
  for(let i=0;i<=60*s.duration;i++) {
    const t=i/60;
    const ops=JSON.parse(frame(s,t,{cone:110,range:290,notice:200}).commands);
    const [,left,top,w,h]=ops.find(([op,,,w,h])=>op==='fillRect' && w===44 && h===133);
    // The top pixel of the guard's radius-16 disc follows the courier sprite.
    const start=ops.findLastIndex(([op])=>op==='restore');
    const [,x,y]=ops.slice(start).find(([op])=>op==='fillRect');
    assert.ok(x+16<=left || x-16>=left+w || y>=top+h || y+32<=top,'collision at '+t);
  }
});
test('a guard loses sight at cover, investigates only after alert and returns to patrol',()=>{
  assert.equal(values('ai',1.4)['In sight'],1);
  assert.equal(values('ai',2.7)['In sight'],0);
  assert.equal(values('ai',4).Investigating,1);
  assert.equal(values('ai',4,{},1).Investigating,0);
  assert.equal(values('ai',7.5).Suspicion,0);
});
test('silent rendering works without audio hardware and the wall attenuates only blocked sound',()=>{
  scene('audio').sound(0,{},false);
  assert.deepEqual(values('audio',.76,{block:0}),values('audio',.76,{block:100}));
  assert.ok(values('audio',2.26,{block:0})['Bell gain']>values('audio',2.26,{block:100})['Bell gain']);
  assert.equal(values('audio',2.26,{wet:0})['Reverb input'],0);
  assert.equal(values('audio',2.26,{duck:0})['Backing gain'],100);
});
function fakeAudio(t) {
  const param=()=>({setTargetAtTime(value){this.value=value;}});
  const node=()=>({connect(target){return target;}});
  const stats={starts:0,closes:0,gains:[]};
  window.AudioContext=class {
    sampleRate=8000;
    destination=node();
    createGain() {
      const gain=param();
      stats.gains.push(gain);
      return {...node(),gain};
    }
    createBiquadFilter(){return {...node(),frequency:param()};}
    createConvolver(){return node();}
    createBuffer(channels,n){return {getChannelData(){return new Float32Array(n);}};}
    createOscillator(){return {...node(),frequency:param(),start(){stats.starts++;}};}
    async close(){stats.closes++;}
  };
  window.setTimeout=fn=>fn();
  t.after(()=>{
    scene('audio').sound(0,{},false);
    delete window.AudioContext;
    delete window.setTimeout;
  });
  return stats;
}
test('the audio graph starts only on opt-in, ramps the master and releases on mute',t=>{
  const stats=fakeAudio(t),{gains}=stats;
  const s=scene('audio'),p=s.presets[0].values;
  frame(s,.2,p);
  s.sound(.2,p,false);
  assert.equal(gains.length,0);
  s.sound(.2,p,true);
  assert.ok(stats.starts>0 && gains[0].value>0 && gains[0].value<.1);
  const alreadyPlaying=stats.starts;
  s.sound(.9,p,true);
  assert.equal(stats.starts,alreadyPlaying);
  s.sound(.9,p,false);
  assert.equal(gains[0].value,0);
  assert.equal(stats.closes,1);
});
test('audio releases partially built and failed graphs and can retry',async t=>{
  const stats=fakeAudio(t);
  const s=scene('audio'),p=s.presets[0].values;
  const proto=window.AudioContext.prototype;
  const fail=()=>{throw new Error('device lost');};
  const convolver=proto.createConvolver;
  proto.createConvolver=fail;
  assert.throws(()=>s.sound(0,p,true),/device lost/);
  assert.equal(stats.closes,1);
  proto.createConvolver=convolver;
  const masterIndex=stats.gains.length;
  s.sound(0,p,true);
  stats.gains[masterIndex].setTargetAtTime=fail;
  assert.throws(()=>s.sound(.2,p,true),/device lost/);
  assert.equal(stats.closes,2);
  proto.state='suspended';
  proto.resume=async()=>fail();
  await assert.rejects(s.sound(0,p,true),/device lost/);
  assert.equal(stats.closes,3);
  const stale=s.sound(0,p,true);
  s.sound(0,p,false);
  proto.state='running';
  s.sound(0,p,true);
  await stale;
  assert.equal(stats.closes,4);
  s.sound(0,p,false);
  assert.equal(stats.closes,5);
});
test('the burst uses the supplied seed and lifetime',()=>{
  const s=scene('vfx'),p=s.presets[0].values;
  assert.ok(frame(s,.9,p,false,1).commands!==frame(s,.9,p,false,2).commands);
  assert.equal(values('vfx',.5)['Live shards'],p.count);
  assert.equal(values('vfx',1.1,{life:500})['Live shards'],0);
});
