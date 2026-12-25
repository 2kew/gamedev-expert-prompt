import {test} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {TakesLogic,takes} from '../skills/takes/web/takes.js';

const CASES=JSON.parse(fs.readFileSync(new URL('../skills/takes/cases.json',import.meta.url),'utf8'));
const near=(actual,expected,label)=>{for(const [d,v] of Object.entries(expected)) assert.ok(typeof v==='number'?Math.abs(actual[d]-v)<1e-4:actual[d]===v,`${label}: ${d} is ${actual[d]}, expected ${v}`);};
function start(round,options={}) {
  const logic=new TakesLogic({random:()=>0.4,...options});
  for(const [name,spec] of Object.entries(CASES.dials)) assert.equal(logic.register(name,spec),null);
  if(round) logic.push(structuredClone(round));
  return logic;
}

for(const c of CASES.cases) test(`case: ${c.name}`,()=>{
  const logic=start(CASES.rounds[c.round]);
  near(logic.live,logic.originals(),'on arrival');
  logic.go(c.take);
  for(const [part,from] of Object.entries(c.mix)) logic.keep[part]={from,amount:c.amount[part]??1};
  logic.apply();
  near(logic.live,c.values,'values');
  near(logic.answerValues(),c.answer??c.values,'answer');
});
for(const c of CASES.refused) test(`refused: ${c.name}`,()=>{
  const logic=start(CASES.rounds.plain);
  logic.go('heavy');
  const before={...logic.live};
  assert.equal(logic.push(structuredClone({...c.round,id:'r9'})),false);
  assert.equal(logic.error.round,'r9');
  assert.ok(logic.error.reason);
  assert.equal(logic.round.id,'r1','the previous round keeps running');
  assert.deepEqual(logic.live,before);
});

test('keep and amount wait while the original plays',()=>{
  const L=start(CASES.rounds.plain);
  L.go('heavy');L.toggleKeep('freeze');L.nudge('freeze',-1);L.go('original');
  assert.deepEqual({...L.live},L.originals());
  assert.equal(L.canScale(L.part('freeze')),false);
  L.go('quick');near(L.live,{hitstop_ms:91,windup_ms:40},'back');
  L.go('original');
  const none=L.answer('use');
  assert.equal(none.action,'none','there is nothing to use on the original');
  assert.deepEqual([none.kept,none.amount,Object.values(none.mix)],[[],{},['original','original','original']]);
  assert.deepEqual(L.kept,['freeze'],'a change of mind costs nothing');
  const more=L.answer('more','x');
  near(more.values,{hitstop_ms:91,windup_ms:120},'more on the original');
  assert.equal(more.mix.freeze,'heavy');
});
test('a new round holds exactly what they have until the first switch',()=>{
  const L=start(CASES.rounds.plain);
  L.go('heavy');L.toggleKeep('freeze');L.nudge('freeze',1);
  const before={...L.live};
  L.push({...structuredClone(CASES.rounds.based),start:'quick'});
  assert.deepEqual({...L.live},before);
  assert.equal(L.here().name,'As you left it');
  assert.deepEqual(L.kept,[]);
  L.step(-1);assert.equal(L.cur,'quick','the first switch goes to start, whichever way');
});
test('landing on an equal slot, and a restart on yours',()=>{
  const round=structuredClone(CASES.rounds.based), L=start(CASES.rounds.plain);
  L.go('heavy');round.base={hitstop_ms:130,windup_ms:210,sound:'thud'};
  L.push(round);assert.deepEqual([L.cur,L.held],['yours',null]);
  const fresh=start();fresh.push(structuredClone(CASES.rounds.based),null,true);
  assert.equal(fresh.cur,'yours');near(fresh.live,{hitstop_ms:90,speed:7},'yours');
});
test('a part no take touches belongs to nobody and cannot be kept',()=>{
  const round=structuredClone(CASES.rounds.plain);round.takes.splice(1);
  const L=start(round);delete round.takes[0].set.windup_ms;
  const L2=start(round);L2.go('heavy');L2.toggleKeep('swing');
  assert.deepEqual(L2.kept,[]);assert.equal(L2.state().mix.swing,'original');
  L.go('heavy');L.toggleKeep('swing');assert.deepEqual(L.kept,['swing']);
});
test('blind: original shuffled in, twins left out, picking reveals',()=>{
  const L=start(CASES.rounds.plain);
  L.go('heavy');L.time(6);assert.equal(L.canBlind,false);L.go('quick');L.time(3);assert.equal(L.canBlind,true);
  L.go('heavy');L.toggleKeep('freeze');L.startBlind();
  assert.equal(L.blind.list.filter(e=>e.id==='original').length,1);
  assert.deepEqual(L.blind.out,[{name:'Heavy',twin:'Your mix'}]);
  assert.equal(L.answer('use'),null,'no answer while the names are hidden');
  L.go(L.blind.list.findIndex(e=>e.id==='quick'));L.time(1);assert.equal(Math.round(L.seconds.quick),4);
  L.pick();
  assert.deepEqual([L.cur,L.kept.length,L.reveal.top.id],['quick',0,'heavy']);
  assert.equal(L.answer('use').blind,true);
  L.go('heavy');assert.equal(L.answer('use').blind,false);
});
test('Math.random is left to the game',async t=>{
  const key=Symbol.for('takes.v1'), one=globalThis[key], spy=t.mock.method(Math,'random',()=>0.5);
  t.after(()=>{globalThis[key]=one;});delete globalThis[key];
  const fresh=await import('../skills/takes/web/takes.js?fresh');assert.notEqual(fresh.takes,one);
  const ids=new Set(), firsts=new Set();
  for(let i=0;i<40;i++) { const L=new fresh.TakesLogic();ids.add(L.session);for(const [n,d] of Object.entries(CASES.dials)) L.register(n,d);L.push(structuredClone(CASES.rounds.plain));L.startBlind();firsts.add(L.blind.list[0].id); }
  assert.equal(spy.mock.callCount(),0);assert.equal(ids.size,40);assert.ok(firsts.size>1);for(const id of ids) assert.match(id,/^[a-z0-9]{1,8}$/);
});
test('a take may be called mix',()=>{
  const round=structuredClone(CASES.rounds.plain);round.takes[1]={...round.takes[1],id:'mix',name:'Mix'};
  const L=start(round);
  L.go('heavy');L.toggleKeep('freeze');L.go('mix');L.time(3);L.startBlind();
  assert.equal(new Set(L.blind.list.map(e=>e.id)).size,L.blind.list.length);
  L.go(L.blind.list.findIndex(e=>e.id==='mix'));L.time(2);L.pick();
  assert.deepEqual([L.cur,L.kept,L.reveal.freed,Math.round(L.seconds.mix)],['mix',[],1,5]);
});
test('what they held comes back after a reload, also in a dial that registers late',()=>{
  const L=start(CASES.rounds.plain);L.register('late',{type:'number',original:1,min:0,max:9});
  L.go('heavy');L.toggleKeep('freeze');L.nudge('freeze',1);
  L.live.late=4;L.values=()=>({...L.live});L.push(structuredClone(CASES.rounds.based));delete L.values;
  const held={...L.held}, place=JSON.parse(JSON.stringify({cur:L.cur,keep:L.keep,held,fresh:true,seconds:{}}));
  assert.equal(held.late,4);
  const next=start();next.push(structuredClone(CASES.rounds.based),place);
  assert.equal(next.here().name,'As you left it');near(next.live,{hitstop_ms:held.hitstop_ms},'held');
  next.register('late',{type:'number',original:1,min:0,max:9});assert.equal(next.live.late,4);
  const shrunk=start();shrunk.push(structuredClone(CASES.rounds.based),place);
  shrunk.register('late',{type:'number',original:1,min:0,max:2});assert.equal(shrunk.live.late,1,'unless it no longer fits');
});
test('time on what they held is not time on the original',()=>{
  const L=start(CASES.rounds.plain);L.go('heavy');
  const round=structuredClone(CASES.rounds.plain);round.id='r2';L.push(round);
  assert.ok(L.held);L.time(5);assert.deepEqual(L.seconds,{});
  L.startBlind();L.go(L.blind.list.findIndex(e=>e.name==='As you left it'));L.time(5);assert.deepEqual(L.seconds,{});
  L.go(L.blind.list.findIndex(e=>e.id==='original'));L.time(1);assert.deepEqual(L.seconds,{original:1});
  L.stopBlind();const r=L.answer('use');assert.deepEqual([r.mix.freeze,r.values.hitstop_ms],['original',CASES.rounds.plain.takes[0].set.hitstop_ms]);
});
test('a value the game changes itself is the original, wherever that shows',()=>{
  const L=start(CASES.rounds.plain);L.register('pace',{type:'number',original:5,min:0,max:10});
  let pace=13;L.look=()=>L.own('pace',pace);L.go('heavy');
  assert.deepEqual([L.live.pace,L.defs.pace.original,L.defs.pace.max],[13,13,10],'also past the limits, which stay');
  L.startBlind();pace=6;for(let i=0;i<L.blind.list.length;i++) { L.go(i);assert.equal(L.live.pace,6); }
  pace='fast';L.go(0);assert.equal(L.live.pace,6,'but never another type');
});
test('a round that lands holds only what their experiment moved',()=>{
  const L=start(CASES.rounds.plain);L.register('lives',{type:'number',original:3});let lives=3;L.look=()=>L.own('lives',lives);
  L.go('heavy');L.push({...structuredClone(CASES.rounds.plain),id:'r2',base:{hitstop_ms:20,lives:3}});
  assert.deepEqual([L.here().name,Object.hasOwn(L.held,'lives'),Object.hasOwn(L.held,'speed'),Object.hasOwn(L.held,'hitstop_ms')],['As you left it',false,false,true]);
  lives=2;L.register('late',{type:'boolean',original:false});assert.equal(L.live.lives,2);
  L.register('speed',{...CASES.dials.speed,original:6});assert.equal(L.live.speed,6,'an edited original counts at once');
  L.go('yours');assert.equal(L.live.lives,2,'a base that says as it was follows the game');assert.equal(L.answer('more').values.lives,2);
  assert.equal(L.round.base.lives,3,'and the round itself is left alone');
});
test('a round that needs new code leaves the current one alone',()=>{
  const L=start(CASES.rounds.plain), said=[];L.on(what=>said.push(what));L.go('heavy');
  const next={...structuredClone(CASES.rounds.plain),id:'r2',restart:true};
  L.hold(next);L.hold(next);
  assert.deepEqual([L.round.id,L.cur,L.error,L.reload,said.filter(w=>w==='waiting').length],['r1','heavy',null,true,1]);
  L.go('quick');assert.equal(L.answer('more','x').round,'r1','it can still be answered');
  L.startBlind();assert.equal(L.reload,false);L.stopBlind();L.offline=true;assert.equal(L.reload,false);L.offline=false;
  L.push(next);assert.deepEqual([L.round.id,L.waiting],['r2',null]);
  L.hold({...next,id:'r3'});L.refuse('r4','no');assert.equal(L.waiting,null);
});
test('without a round only a problem in words can be sent',()=>{
  const L=start();
  assert.equal(L.answer('use','x'),null);assert.equal(L.answer('more','  '),null);
  const r=L.answer('more',' hits feel weak ');
  assert.deepEqual([r.round,r.mix,r.values,r.note],[null,{},{},'hits feel weak']);
});
test('limits that changed after the round came fall back to the original',()=>{
  const L=start(CASES.rounds.plain);L.go('heavy');
  L.register('hitstop_ms',{type:'number',original:0,min:0,max:100});
  assert.equal(L.live.hitstop_ms,0);
  L.register('windup_ms',{...CASES.dials.windup_ms,original:150});L.go('original');
  assert.equal(L.live.windup_ms,150,'an edited original counts');
});
test('without a page the game gets its own values, whatever it wrote',t=>{
  const log=t.mock.method(console,'error',()=>{});
  const feel=takes.dials({a:{value:3,min:0,max:5},b:true,c:'#fc0',d:{value:9,max:5},'e e':1,f:{value:{x:1}},g:{value:'x',choices:'xy'},h:null});
  assert.deepEqual(feel,{a:3,b:true,c:'#fc0',d:9,'e e':1,f:{x:1},g:'x',h:null});
  assert.equal(log.mock.callCount(),6);
  assert.equal(takes.dials({a:{value:3,min:0,max:5}}),feel,'one object for ever');
  assert.equal(takes.busy,false);
  takes.bind('nothing',undefined,'x');takes.bind('deep',{p:{x:1}},'p.x');assert.equal(feel.deep,1);
});
