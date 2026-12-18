// Run from the project root with node --test tests/playground.test.js.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const M = require('../playground/physics');
const brief = require('../playground/brief');
const c = M.defaults;
const flat = [[-100,100,0]];
const near = (a,b) => assert.ok(Math.abs(a-b) < 1e-7, a+' != '+b);

test('the comparison uses real fixed-step motion, including the takeoff frame', () => {
  for (const {values} of M.presets) {
    const config = {...c,...values};
    for (const tap of [false,true]) {
      const p=M.create(), trace=M.trace(config,tap);
      p.vx=c.speed;
      const start=p.x;
      for (const [i,f] of trace.frames.entries()) {
        near(p.x-start,f.x);
        near(p.y,f.y);
        near(p.vx,f.vx);
        assert.ok(Number.isFinite(f.stride));
        M.step(p,config,{dir:1,press:i===0,held:!tap || i<12},flat);
      }
      near(trace.time*c.speed,trace.distance);
      assert.ok(trace.frames.at(-1).y===0);
    }
  }
});

test('gravity, falling, tap height and apex hang change distinct properties', () => {
  const profile=i=>({...c,...M.presets[i].values});
  assert.ok(M.trace(profile(0)).peak < M.trace(c).peak);
  assert.ok(M.trace(profile(2),true).peak < M.trace(profile(2)).peak);
  near(M.trace(profile(0),true).peak,M.trace(profile(0)).peak);
  assert.ok(M.trace({...c,hang:75}).time > M.trace(c).time);
  near(M.trace({...c,fall:3}).peak,M.trace(c).peak);
  assert.ok(M.trace({...c,fall:3}).time < M.trace(c).time);
});

test('every preset can reach each next main platform at run speed', () => {
  for (const {name,values} of M.presets) {
    for (let floor=0;floor<M.mainCount-1;floor++) {
      const [left,right,y]=M.platforms[floor];
      let canLand=false;
      for (let x=right-.02;x>=left && !canLand;x-=.1) {
        const p={...M.create(),x,y,floor,vx:c.speed};
        for (let i=0;i<360;i++) {
          M.step(p,{...c,...values},{dir:1,press:!i,held:true});
          if (p.floor!==null) {
            canLand=p.floor===floor+1;
            break;
          }
        }
      }
      assert.ok(canLand,name+' failed gap '+(floor+1));
    }
  }
});

test('landing matrix includes equality, uses takeoff speed, caps the final partial tick', () => {
  for (const [speed,peak,contact,exit] of [
    [3,1,3,2.68],[7,1,7,6.2],[3,2,3,2.36],[7,2,7,5.4],
    [5,1.5,4,2.4],[4.99,1.49,7,6.68],[7,2,.25,0],[0,1,0,0]
  ]) {
    const p={...M.create(),floor:null,y:.001,vy:-2,vx:contact,jump:{speed,peak,time:0,y:0}};
    M.step(p,c,{},flat);
    assert.ok(p.landing);
    for(let i=0;p.landing && i<60;i++) M.step(p,c,{dir:1},flat);
    assert.equal(p.landing,null);
    near(p.vx,exit);
    near(p.stats.exit,exit);
  }
});

test('pose-only changes leave drive intact and a new jump cancels braking', () => {
  const t=M.trace({...c,fast:0});
  near(t.exit,c.speed);
  assert.ok(t.frames.some(f=>f.bend>0));
  const p=M.create();
  for (let i=0;i<150 && !p.landing;i++) M.step(p,c,{press:!i,held:true},flat);
  assert.ok(p.landing);
  M.step(p,c,{press:true,held:true},flat);
  assert.equal(p.landing,null);
  assert.ok(p.vy>0);
});

test('late jumps need coyote time and walking off never triggers recovery', () => {
  for (const delay of [4,20]) {
    const p={...M.create(),x:12.79,vx:7};
    for (let i=0;i<delay;i++) M.step(p,c,{dir:1});
    M.step(p,c,{dir:1,press:true,held:true});
    assert.equal(p.vy>0,delay===4);
  }
  const p={...M.create(),floor:null,y:.001,vy:-2,vx:5};
  M.step(p,c);
  assert.equal(p.landing,null);
  assert.equal(p.stats,null);
});

test('a buffered tap takes priority, expired taps stay expired, no multi-jump', () => {
  for (const early of [7,20]) {
    const p=M.create();
    const touchdown=Math.round(M.trace(c).time/M.dt);
    for(let i=0;i<touchdown;i++)
      M.step(p,c,{press:i===0 || i===touchdown-early,held:i<touchdown-early},flat);
    assert.equal(!!p.jump,early===7);
    assert.equal(!!p.landing,early===20);
    assert.equal(p.queue,0);
    for(let i=0;i<150;i++) M.step(p,c,{},flat);
    assert.equal(p.floor,0);
  }
});

test('hitstop counts the contact tick once, with a single impulse and no freeze on a miss', () => {
  for(const stop of [0,70,100,200]) for(const hit of [true,false]) {
    const p=M.create();
    if (hit) p.x=M.targets[0][0]-1.9;
    let hits=0, frozen=0, pushed=false;
    for (let i=0;i<125;i++) {
      const time=p.time;
      M.step(p,{...c,stop},{strike:i===0});
      if (p.events.includes('hit')) hits++;
      if (p.time===time) frozen++;
      if (M.offset(p,0)>0) pushed=true;
    }
    assert.equal(hits,+hit);
    assert.equal(frozen,hit?Math.ceil(stop*120/1000):0);
    assert.equal(pushed,hit);
    assert.equal(p.strike,null);
  }
});

test('camera stays on the player at high speed and high jumps', () => {
  const p={...M.create(),x:35,y:2.5,floor:7,vx:10};
  for(let i=0;i<360;i++) {
    M.step(p,{...c,vertical:0,follow:600,look:4,gravity:16,lift:14,hang:80},{dir:i<115?1:-1,press:!i,held:true});
    assert.ok(p.x-p.camera>0 && p.x-p.camera<20);
    assert.ok(p.y-p.cameraY<=6.01);
  }
});

test('storage restores independent profiles and rejects invalid settings', () => {
  const raw=M.initial();
  raw.B.speed=8.5;
  raw.active='B';
  raw.trail=false;
  const restored=M.restore(JSON.parse(JSON.stringify(raw)));
  assert.deepEqual(restored,raw);
  restored.B.speed=5;
  assert.equal(restored.A.speed,c.speed);
  const bad=M.restore({active:'X',A:{speed:1e6,hang:'high',test:true,fall:1.39}});
  assert.equal(bad.active,'A');
  assert.deepEqual(bad.A,{...c,fall:1.4});
});

test('export includes all controls, actual measurements, and valid catalog IDs', () => {
  const config={...c,gravity:44,speed:6};
  const text=brief(config,'test');
  for(const [k,[label,unit]] of Object.entries(M.fields))
    assert.ok(text.includes(label+': '+config[k]+' '+unit),label);
  for(const tap of [true,false]) assert.ok(text.includes(M.trace(config,tap).time.toFixed(3)+' s'));
  const folder=path.join(__dirname,'../data/terms');
  const ids=fs.readdirSync(folder).filter(f=>f.endsWith('.json'))
    .flatMap(f=>JSON.parse(fs.readFileSync(path.join(folder,f),'utf8')).map(t=>t.id));
  for(const id of text.split('\n').at(-1).split(', ')) assert.ok(ids.includes(id),id);
});
