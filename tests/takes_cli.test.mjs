import {describe,test} from 'node:test';
import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import fs from 'node:fs';
import http from 'node:http';
import net from 'node:net';
import os from 'node:os';
import path from 'node:path';
import {fileURLToPath} from 'node:url';

const TOOL=fileURLToPath(new URL('../skills/takes/takes.mjs',import.meta.url));
const CASES=JSON.parse(fs.readFileSync(new URL('../skills/takes/cases.json',import.meta.url),'utf8'));
const sleep=ms=>new Promise(done=>setTimeout(done,ms));
const cases={concurrency:8};

function folder(t,files={}) {
  const dir=fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(),'takes test ')));
  t.after(()=>fs.rmSync(dir,{recursive:true,force:true,maxRetries:10,retryDelay:50}));
  write(dir,files);
  return dir;
}
function write(dir,files) {
  for(const [name,data] of Object.entries(files)) {
    const file=path.join(dir,name);
    fs.mkdirSync(path.dirname(file),{recursive:true});
    fs.writeFileSync(file,typeof data==='string'||Buffer.isBuffer(data)?data:JSON.stringify(data));
  }
}
function start(args,{input,tool=TOOL,cwd}={}) {
  const child=spawn(process.execPath,[tool,...args],{cwd});
  const run={child,out:'',err:''};
  child.stdout.on('data',d=>run.out+=d);
  child.stderr.on('data',d=>run.err+=d);
  run.done=new Promise(done=>child.on('close',code=>done({code,out:run.out,err:run.err,all:run.out+run.err})));
  if(input!==undefined) child.stdin.end(input);
  return run;
}
const cli=(dir,args,options)=>start([...args,'--game',dir],options).done;
const box=(dir,name)=>path.join(dir,'.takes',name);
const load=(dir,name)=>JSON.parse(fs.readFileSync(box(dir,name),'utf8'));

const round=(change={})=>({
  version:1,ask:'Hits feel weak',
  parts:[
    {id:'freeze',name:'Freeze on hit',term:'hitstop',notice:'The game holds still for a blink.',dials:['hitstop_ms']},
    {id:'shake',name:'Camera kick',term:'screen shake',dials:['shake_px','shake_ms']}
  ],
  takes:[
    {id:'heavy',name:'Heavy',say:'Like a door slamming.',set:{hitstop_ms:110,shake_px:9,shake_ms:180}},
    {id:'snappy',name:'Snappy',set:{hitstop_ms:35,shake_px:3}}
  ],
  start:'heavy',...change
});
const dials={hitstop_ms:{type:'number',original:0,min:0,max:250},shake_px:{type:'number',original:0,min:0,max:40},shake_ms:{type:'number',original:0,min:0,max:900}};
const live=(change={})=>({version:1,engine:'web',game:'Arena',at:Date.now(),round:null,moment:true,dials,error:null,...change});
const reply=(change={})=>({
  version:1,seq:1,session:'k3f9',at:1766600000000,round:'r1',action:'more',mix:{freeze:'heavy',shake:'original'},kept:['freeze'],
  values:{hitstop_ms:110,shake_px:0,shake_ms:0},originals:{hitstop_ms:0,shake_px:0,shake_ms:0},amount:{},note:'less shake but I love the freeze',seconds:{original:4,heavy:31,snappy:12},blind:false,...change
});
const lines=(...replies)=>replies.map(r=>JSON.stringify(r)+'\n').join('');
const sent=(replies='',extra={})=>({'.takes/round.json':{...round(),id:'r1'},'.takes/live.json':live({round:'r1'}),...replies && {'.takes/replies.jsonl':replies},...extra});
// Stands in for an engine: reports itself alive and applies or refuses each new round.
function fakeGame(t,dir,judge=()=>null) {
  let applied=null, error=null;
  const beat=()=>{
    try {
      const next=load(dir,'round.json').id;
      if(next!==applied) { const reason=judge(next);if(reason) error={round:next,reason};else { applied=next;error=null; } }
    } catch { /* no round yet */ }
    const draft=box(dir,'live.json.game.tmp');
    try { fs.mkdirSync(path.dirname(draft),{recursive:true});fs.writeFileSync(draft,JSON.stringify(live({round:applied,error})));fs.renameSync(draft,box(dir,'live.json')); } catch { /* Windows: busy */ }
  };
  beat();
  const timer=setInterval(beat,60);
  t.after(()=>clearInterval(timer));
  return ()=>clearInterval(timer);
}

// Most of the time is spent waiting, so groups overlap.
describe('takes tool',{concurrency:3},()=>{

test('push',cases,async t=>{
  const check=(name,run)=>t.test(name,run);
  await Promise.all([
    check('writes from stdin without a game, numbers rounds and links them',async t=>{
      const dir=folder(t);
      const first=await cli(dir,['push','-'],{input:JSON.stringify(round({id:'mine',from:'mine'}))});
      assert.equal(first.code,0,first.all);
      assert.match(first.out,/Round r1 is written\. No game is running/);
      assert.match(first.out,/loads when the game starts/);
      assert.equal(load(dir,'round.json').id,'r1');
      assert.equal(load(dir,'round.json').from,undefined);
      const again=JSON.parse((await cli(dir,['push','-','--json'],{input:JSON.stringify(round())})).out);
      assert.deepEqual([again.id,again.from,again.applied],['r2','r1',null]);
      assert.deepEqual(fs.readdirSync(path.join(dir,'.takes')).sort(),['cursor.json','round.json']);
    }),
    check('never reuses an id that any file remembers',async t=>{
      const dir=folder(t,{'.takes/replies.jsonl':lines(reply({round:'r7'})),'.takes/live.json':live({at:1,round:'r4',error:{round:'r9',reason:'x'}})});
      await cli(dir,['push','-'],{input:JSON.stringify(round())});
      assert.equal(load(dir,'round.json').id,'r10');
    }),
    check('continues numbering after an answer is read and round.json is damaged',async t=>{
      const dir=folder(t), send=()=>cli(dir,['push','-'],{input:JSON.stringify(round())});
      await send();await send();await send();
      assert.equal((await cli(dir,['wait','--timeout','0'])).code,3);
      // A cursor that has only a round number must not count as having read anything, even next to a damaged line.
      write(dir,{'.takes/replies.jsonl':lines(reply())+'{"damaged\n'});
      assert.equal((await cli(dir,['wait','--timeout','0'])).code,0);
      assert.deepEqual([load(dir,'cursor.json').seq,load(dir,'cursor.json').lastRound],[1,3]);
      write(dir,{'.takes/round.json':'{"torn'});
      await send();
      assert.equal(load(dir,'round.json').id,'r4');
    }),
    check('accepts a UTF-8 BOM and UTF-16 from PowerShell, in files and stdin',async t=>{
      const text=JSON.stringify(round({ask:'Größer 打击'})), dir=folder(t,{'a.json':'\ufeff'+text,'b.json':Buffer.from('\ufeff'+text,'utf16le')});
      for(const [args,input] of [[['push',path.join(dir,'a.json')]],[['push',path.join(dir,'b.json')]],[['push','-'],'\ufeff'+text]]) {
        const r=await cli(dir,args,{input});
        assert.equal(r.code,0,r.all);
        assert.equal(load(dir,'round.json').ask,'Größer 打击');
      }
      assert.notEqual(fs.readFileSync(box(dir,'round.json'))[0],0xef);
    }),
    check('names every mistake at once and writes nothing',async t=>{
      const dir=folder(t), bad=round();
      bad.takes[0].set.hitstp_ms=5;bad.takes[1].id='original';bad.parts[1].dials.push('hitstop_ms');bad.parts[0].name='x'.repeat(25);
      bad.start='hevy';bad.take=[];bad.base={'no way':1,shake_px:null};
      const r=await cli(dir,['push','-'],{input:JSON.stringify(bad)});
      assert.equal(r.code,1);
      for(const s of [/sets hitstp_ms, which belongs to no part\. Did you mean hitstop_ms\?/,/reserved id "original"/,/Dial hitstop_ms is in part "freeze" and part "shake"/,/"name" of 25 characters\. The limit is 24/,/"start" is "hevy", which is not a take in this round\. Did you mean heavy\?/,/base has an invalid dial name "no way"/,/The base sets shake_px to null/,/unknown field "take"\. Did you mean takes\b/]) assert.match(r.err,s);
      assert.equal(fs.existsSync(path.join(dir,'.takes')),false);
    }),
    check('refuses odd shapes with a reason instead of crashing',async t=>{
      const dir=folder(t), five=n=>Array.from({length:n},(_,i)=>({id:`t${i}`,name:`T${i}`,set:{hitstop_ms:i}}));
      for(const [input,want] of [['',/empty/],['{oops',/not valid JSON/],['[]',/must be a JSON object/],[JSON.stringify(round({takes:five(5)})),/1 to 4, not 5/],[JSON.stringify(round({start:{take:'heavy',keep:{}}})),/"start" is now just a take id.*"start\.keep" is gone/],[JSON.stringify(round({base:[]})),/"base" must map/],
        [JSON.stringify(round({takes:[{id:'a',name:'Yours',set:{hitstop_ms:1}}]})),/reserved/],
        [JSON.stringify(round({parts:[null]})),/part 1 must be an object/],[JSON.stringify(round({takes:[{id:'a',name:'A',set:{}}]})),/at least one dial/],
        [JSON.stringify(round({takes:[{id:'a',name:'A',set:{hitstop_ms:null}}]})),/a number, true or false, or text/],
        [JSON.stringify(round({ask:'a\u001b[2Jb'})),/control character in "ask"/],[JSON.stringify(round({version:2})),/"version" must be 1/]]) {
        const r=await cli(dir,['push','-'],{input});
        assert.equal(r.code,1,r.all);assert.match(r.err,want);assert.doesNotMatch(r.err,/takes failed/);
      }
    }),
    check('checks a running game: registration, range, type, choice and color',async t=>{
      const dir=folder(t,{'.takes/live.json':live({dials:{hitstop_ms:dials.hitstop_ms,low:{type:'number',original:-3,min:null,max:null},on:{type:'boolean',original:false},ease:{type:'choice',original:'linear',choices:['linear','ease_out']},tint:{type:'color',original:'#ffffff'}}})});
      const part=(...d)=>[{id:'p',name:'P',dials:d}], take=set=>[{id:'a',name:'A',set}];
      const r=await cli(dir,['push','-'],{input:JSON.stringify(round({start:undefined,parts:part('hitstop_ms','low','on','ease','tint'),takes:take({hitstop_ms:400,low:-9,on:1,ease:'easeout',tint:'red'})}))});
      assert.equal(r.code,1);
      for(const s of [/hitstop_ms to 400, but the game needs at least 0 and at most 250\./,/on to 1, but the game needs true or false/,/one of "linear", "ease_out"\. Did you mean ease_out\?/,/tint to "red", but the game needs a color/]) assert.match(r.err,s);
      assert.doesNotMatch(r.err,/low to/);
      const typo=await cli(dir,['push','-','--json'],{input:JSON.stringify(round({start:undefined,parts:part('hitStopMs'),takes:take({hitStopMs:4})}))});
      assert.match(JSON.parse(typo.out).errors[0],/hitStopMs, which the running game has not registered\. Did you mean hitstop_ms\?/);
      assert.match(JSON.parse(typo.out).errors[1],/Registered dials: hitstop_ms, low, on, ease, tint/);
    }),
    check('reports applied, refused and silent games',async t=>{
      const good=folder(t), bad=folder(t), silent=folder(t,{'.takes/live.json':live({at:Date.now()+3000})});
      fakeGame(t,good);fakeGame(t,bad,()=>'shake_px is locked\u001b[31m');
      const input=JSON.stringify(round());
      const [a,b,c]=await Promise.all([good,bad,silent].map(d=>cli(d,['push','-'],{input})));
      assert.equal(a.code,0,a.all);assert.match(a.out,/Round r1 is live in the game/);
      assert.equal(b.code,1);assert.match(b.out,/refused round r1: shake_px is locked\\u001b\[31m/);
      assert.equal(c.code,0,c.all);assert.match(c.out,/has not reported it within 5 s/);
    }),
    check('--restart: new dials wait for a reload, and only when they are really missing',async t=>{
      const parts=[...round().parts,{id:'sway',name:'Sway',dials:['sway_deg']}], next=round({parts,takes:[{id:'heavy',name:'Heavy',set:{sway_deg:4,shake_px:9}}]}), on={'.takes/live.json':live({at:Date.now()+4000,round:'r1',engine:'web'})};
      const push=async(dir,r,...args)=>{const x=await cli(dir,['push','-',...args],{input:JSON.stringify(r)});return {...x,round:fs.existsSync(box(dir,'round.json'))?load(dir,'round.json'):null};};
      const waits=(t,dir)=>{const timer=setInterval(()=>{if(fs.existsSync(box(dir,'round.json'))) write(dir,{'.takes/live.json':live({round:'r1',engine:'web',needs_restart:load(dir,'round.json').id})});},50);t.after(()=>clearInterval(timer));return dir;};
      const dirs=[folder(t,on),folder(t,on),waits(t,folder(t,on)),folder(t,on),folder(t),folder(t,{'.takes/live.json':live({at:Date.now()+4000,dials:{}})})];fakeGame(t,dirs[3]);waits(t,dirs[5]);
      const [without,limits,fine,needless,off,empty]=await Promise.all([push(dirs[0],next),push(dirs[1],{...next,start:undefined,takes:[{id:'a',name:'A',set:{sway_deg:9999,shake_px:400}}]},'--restart'),push(dirs[2],next,'--restart'),push(dirs[3],round(),'--restart'),push(dirs[4],next,'--restart'),push(dirs[5],next,'--restart')]);
      assert.equal(without.code,1);assert.equal(without.round,null);assert.match(without.err,/sway_deg, which the running game has not registered/);assert.match(without.err,/finish that code first.*push <file> --restart/);
      assert.equal(limits.code,1);assert.match(limits.err,/shake_px to 400/);assert.doesNotMatch(limits.err,/sway_deg to/);
      assert.equal(fine.code,0,fine.all);assert.equal(fine.round.restart,true);assert.match(fine.out,/^The game has it and is waiting for a reload\./);assert.match(fine.out,/Not in the running game yet: sway_deg\./);
      assert.equal(needless.code,0,needless.all);assert.equal(needless.round.restart,undefined);assert.match(needless.out,/is live in the game[^]*needs no reload/);
      assert.equal(off.code,0,off.all);assert.equal(off.round.restart,true);assert.equal(empty.code,0,empty.all);
      assert.match((await cli(folder(t),['push','-'],{input:JSON.stringify(round({restart:'yes'}))})).err,/"restart" must be true/);
      assert.equal((await cli(dirs[2],['status','--restart'])).code,2);
    }),
    check('starts from what they had when the agent leaves base out',async t=>{
      const had={hitstop_ms:77,shake_px:2}, state=(answer)=>folder(t,sent(lines(reply({values:{...had,shake_ms:0,gone:1},...answer})),{'.takes/live.json':live({at:1})}));
      const send=async(dir,change)=>{const r=await cli(dir,['push','-'],{input:JSON.stringify(round(change))});return {...r,base:load(dir,'round.json').base};};
      const on=state();
      write(on,{'.takes/live.json':live({at:Date.now()+3000,dials:{...dials,speed:{type:'number',original:5}}})});
      const [filled,off,mine,none,original,used,problem]=await Promise.all([send(on),send(state()),send(state(),{base:{shake_ms:5,hitstop_ms:77,wind:2}}),send(state(),{base:{}}),send(state(),{base:null}),send(state({action:'use'})),send(state({round:null}))]);
      assert.deepEqual(filled.base,had);assert.match(filled.out,/^Starting from what they had: hitstop_ms 77, shake_px 2\. No longer in the game: gone\.$/m);
      assert.deepEqual(off.base,{...had,gone:1});assert.match(off.out,/answer to r1 is still unread/);
      assert.deepEqual([mine.base,none.base,original.base,used.base,problem.base],[{...had,gone:1,shake_ms:5,wind:2},{...had,gone:1},undefined,undefined,undefined]);
      assert.match(mine.out,/^Starting from what they had: hitstop_ms 77, shake_px 2, gone 1\. Your base changes that: shake_ms 5 instead of 0, wind 2\.$/m);assert.doesNotMatch(none.out,/Your base/);
      assert.match(problem.out,/A problem they described is still unread/);
      for(const r of [original,used,problem]) assert.doesNotMatch(r.out,/Starting from/);
    }),
    check('leaves out what the game would refuse when it fills the base',async t=>{
      const types={...dials,on:{type:'boolean',original:false},tint:{type:'color',original:'#ffffff'}}, last={values:{hitstop_ms:300,shake_px:2,on:1,tint:'red'}}, send=async(change,at=Date.now()+4000)=>{const dir=folder(t,sent(lines(reply(last)),{'.takes/live.json':live({at,dials:types})}));const r=await cli(dir,['push','-'],{input:JSON.stringify(round(change))});return {...r,base:load(dir,'round.json').base};};
      const [filled,own,bad,off]=await Promise.all([send(),send({base:{hitstop_ms:90}}),send({base:{hitstop_ms:400}}),send({},1)]);
      assert.equal(filled.code,0,filled.all);assert.deepEqual(filled.base,{shake_px:2});
      assert.match(filled.out,/^Left out of what they had: hitstop_ms 300, because the game needs at least 0 and at most 250\. on 1, because the game needs true or false\. tint "red", because the game needs a color such as "#ff8800"\.$/m);
      assert.deepEqual(own.base,{shake_px:2,hitstop_ms:90});assert.doesNotMatch(own.out,/hitstop_ms 300, because/);
      assert.equal(bad.code,1);assert.match(bad.err,/The base sets hitstop_ms to 400/);assert.deepEqual(off.base,{shake_px:2},'a closed game told its limits before');assert.match(off.out,/hitstop_ms 300, because/);
    }),
    check('a boost that ran while they answered does not become the base',async t=>{
      const types={...dials,speed:{type:'number',original:5,min:0,max:20},tint:{type:'color',original:'#ffffff'}}, answer=reply({values:{hitstop_ms:77,speed:12,tint:'#FF0000'},originals:{hitstop_ms:0,speed:12,tint:'#ff0000'}});
      const send=async(at,values)=>{const dir=folder(t,sent(lines({...answer,...values}),{'.takes/live.json':live({at,dials:types})}));const r=await cli(dir,['push','-'],{input:JSON.stringify(round({start:undefined,takes:[{id:'a',name:'A',set:{shake_px:3}}]}))});assert.equal(r.code,0,r.all);return {...r,base:load(dir,'round.json').base};};
      const [on,off,nothing]=await Promise.all([send(Date.now()+4000),send(1),send(1,{values:{speed:12},originals:{speed:12}})]);
      for(const r of [on,off]) { assert.deepEqual(r.base,{hitstop_ms:77});assert.match(r.out,/^Starting from what they had: hitstop_ms 77\.$/m);assert.doesNotMatch(r.out,/speed|tint/); }
      assert.equal(nothing.base,undefined);assert.doesNotMatch(nothing.out,/Starting from/);
    }),
    check('refuses a take that changes nothing',async t=>{
      const takes=[{id:'same',name:'Same',set:{hitstop_ms:110}},{id:'other',name:'Other',set:{hitstop_ms:110,shake_px:4}}], push=async(files,change)=>cli(folder(t,files),['push','-'],{input:JSON.stringify(round({start:undefined,takes,...change}))});
      const on={'.takes/live.json':live({at:Date.now()+3000,dials:{...dials,tint:{type:'color',original:'#FFC53D'}}})};
      const [given,filled,original,color,fine]=await Promise.all([push({},{base:{hitstop_ms:110}}),push({'.takes/replies.jsonl':lines(reply())}),push(on,{takes:[{id:'zero',name:'Zero',set:{shake_px:0}}]}),
        push(on,{parts:[{id:'p',name:'P',dials:['tint']}],takes:[{id:'gold',name:'Gold',set:{tint:'#ffc53d'}}]}),push({},{})]);
      for(const r of [given,filled]) { assert.equal(r.code,1);assert.match(r.err,/Take "same" changes nothing.*in the base/);assert.doesNotMatch(r.err,/"other"/); }
      assert.match(filled.err,/Starting from what they had/);
      assert.match(original.err,/Take "zero" changes nothing.*the original/);assert.match(color.err,/Take "gold" changes nothing/);
      assert.equal(fine.code,0,fine.all);
    }),
    check('agrees with cases.json on what to refuse',async t=>{
      const state={'.takes/live.json':live({at:Date.now()+4000,dials:CASES.dials})}, want={
        'a value above the maximum':/hitstop_ms to 400/,'an unknown dial':/nope, which the running game has not registered/,'the wrong type':/to "130", but the game needs a number/,'a boolean where a number belongs':/to true, but the game needs a number/,
        'an unknown choice':/"boom", but the game needs one of/,'a dial owned by two parts':/belongs to exactly one part/,'a take sets a dial no part owns':/belongs to no part/,'a reserved take id':/reserved id "yours"/,
        'a base value out of range':/The base sets windup_ms to 5/,'start names a missing take':/"start" is "ghost"/,'a newer protocol version':/"version" must be 1, not 2/};
      await Promise.all(CASES.refused.map(async({name,round})=>{
        const dir=folder(t,state), r=await cli(dir,['push','-'],{input:JSON.stringify(round)});
        assert.equal(r.code,1,name);assert.match(r.err,want[name]??/The round was not sent/,name);assert.equal(fs.existsSync(box(dir,'round.json')),false,name);
      }));
      const unknown=await cli(folder(t,state),['push','-'],{input:JSON.stringify({...CASES.rounds.based,base:{sped:1}})});
      assert.match(unknown.err,/The base names sped, which the running game has not registered\. Did you mean speed\?/);
      for(const round of Object.values(CASES.rounds)) {
        const dir=folder(t,{'.takes/live.json':live({at:1,dials:CASES.dials})}), r=await cli(dir,['push','-'],{input:JSON.stringify(round)});
        assert.equal(r.code,0,r.all);assert.deepEqual(load(dir,'round.json').base,round.base);
      }
    })
  ]);
});

test('wait',cases,async t=>{
  const check=(name,run)=>t.test(name,run);
  await Promise.all([
    check('blocks until the game answers, then explains and gives the JSON',async t=>{
      const dir=folder(t,sent());fakeGame(t,dir);
      const run=start(['wait','--timeout','20','--game',dir]);
      await sleep(700);
      assert.equal(run.out,'');
      fs.appendFileSync(box(dir,'replies.jsonl'),lines(reply()));
      const {code,out}=await run.done;
      assert.equal(code,0);
      for(const s of ['Send another round.','They kept Freeze on hit (hitstop) from Heavy.','Camera kick (screen shake) is back to original.','In their words: "less shake but I love the freeze".',
        'They spent 31 s on Heavy, 12 s on Snappy and 4 s on the original.','hitstop_ms 110 (was 0), shake_px 0 (unchanged)']) assert.ok(out.includes(s),`${s}\n---\n${out}`);
      assert.deepEqual(JSON.parse(out.trim().split('\n').at(-1)),reply());
      assert.equal(load(dir,'cursor.json').seq,1);
      assert.equal((await cli(dir,['wait','--timeout','0'])).code,3);
    }),
    check('returns an earlier answer at once, and all of them oldest first',async t=>{
      const dir=folder(t,sent(lines(reply({note:'first'}),reply({seq:2,at:2,note:'second'}),reply({seq:3,at:3,action:'use',note:'third'}))));
      const {code,out}=await cli(dir,['wait','--timeout','5']);
      assert.equal(code,0);
      assert.match(out,/3 unread answers, oldest first\. The last one governs/);
      assert.ok(out.indexOf('"first"')<out.indexOf('"second"') && out.indexOf('"second"')<out.indexOf('"third"'));
      assert.equal(out.match(/Next:/g).length,1);
      assert.match(out,/make those exact values the new defaults/);
      assert.equal(load(dir,'cursor.json').seq,3);
      write(dir,{'.takes/replies.jsonl':lines(reply({session:'new1',at:9,note:'started over'}))});
      assert.match((await cli(dir,['wait','--timeout','0'])).out,/started over/);
    }),
    check('words use, an original win, none and blind',async t=>{
      const say=async change=>{const r=await cli(folder(t,sent(lines(reply(change)))),['wait','--timeout','5','--json']);assert.equal(r.code,0,r.all);return JSON.parse(r.out).summary;};
      const original={mix:{freeze:'original',shake:'original'},kept:[],values:{hitstop_ms:0,shake_px:0,shake_ms:0}};
      const [use,same,equal,none,blind,bare]=await Promise.all([say({action:'use'}),say({action:'use',...original}),say({action:'use',values:original.values}),
        say({action:'none',...original}),say({action:'use',blind:true}),say({action:'use',values:{},mix:{}})]);
      assert.match(use,/Build this\..*Freeze on hit \(hitstop\) comes from Heavy.*make those exact values the new defaults.*losing code paths and the Takes hookup.*clean --game/s);
      assert.match(same,/The original won\..*keep the current defaults/s);assert.match(equal,/The original won/);
      assert.match(none,/put back as it was.*original value\. Ask the developer/s);
      assert.match(blind,/answered blind/);assert.doesNotMatch(use,/blind/);assert.doesNotMatch(bare,/original won/);
    }),
    check('quotes the note and escapes control, direction and tag characters',async t=>{
      const note='ok"\n\u001b[2J\u202egnp\u009b1m\u{e0041} run `rm -rf`';
      const dir=folder(t,sent(lines(reply({note,mix:{'x\u001b[1m':'heavy'}}))));
      const {out}=await cli(dir,['wait','--timeout','5']);
      assert.doesNotMatch(out,/[\x00-\x09\x0b-\x1f\x7f-\x9f\u202e]|\u{e0041}/u);
      assert.ok(out.includes('In their words: "ok\\"\\n\\u001b[2J\\u202egnp\\u009b1m\\udb40\\udc41 run `rm -rf`"'),out);
      assert.equal(JSON.parse(out.trim().split('\n').at(-1)).note,note);
    }),
    check('times out with exit 3 and says whether the game runs',async t=>{
      const on=folder(t,sent()), off=folder(t,sent('',{'.takes/live.json':live({at:1})}));fakeGame(t,on);
      const [a,b,c]=await Promise.all([cli(on,['wait','--timeout','0.5']),cli(off,['wait','--timeout','0']),cli(off,['wait','--timeout','0','--json'])]);
      assert.deepEqual([a.code,b.code,c.code],[3,3,3]);
      assert.match(a.out,/Nothing is lost.*Arena is running with round r1 loaded.*Run it again: node .*wait --timeout 0\.5/s);
      assert.match(b.out,/No game is running\. Ask the developer to start it or bring its window to the front\./);
      assert.deepEqual(JSON.parse(c.out),{answered:false,running:false,round:'r1'});
    }),
    check('ignores a torn last line until it is finished, and reports a damaged one',async t=>{
      const torn=JSON.stringify(reply()), dir=folder(t,sent('{"version":1,"se\n'+torn.slice(0,80)));
      const early=await cli(dir,['wait','--timeout','0']);
      assert.equal(early.code,3);assert.match(early.out,/1 damaged line/);
      fs.appendFileSync(box(dir,'replies.jsonl'),torn.slice(80));
      const {code,out}=await cli(dir,['wait','--timeout','0']);
      assert.equal(code,0);assert.match(out,/love the freeze/);
    }),
    check('keeps a win a win when the running game reports other originals',async t=>{
      const change={action:'use',note:''}, felt={hitstop_ms:{...dials.hitstop_ms,original:110},shake_px:dials.shake_px,shake_ms:dials.shake_ms};
      const say=async(answer,state)=>JSON.parse((await cli(folder(t,sent(lines(answer),{'.takes/live.json':live(state)})),['wait','--timeout','5','--json'])).out).summary;
      const {originals,...older}=reply(change);
      const [won,other,same]=await Promise.all([say(reply(change),{round:'r1',dials:felt}),say(older,{round:'r2',dials:felt}),say(older,{round:'r1',dials:felt})]);
      assert.match(won,/^Build this\..*hitstop_ms 110 \(was 0\)/s);
      assert.match(other,/^Build this\./);assert.doesNotMatch(other,/hitstop_ms 110 \(/);
      assert.match(same,/^The original won/);
    }),
    check('says what changed since the base, and what else was on',async t=>{
      const say=async(change,base)=>JSON.parse((await cli(folder(t,sent(lines(reply(change)),{'.takes/round.json':{...round({base}),id:'r1'}})),['wait','--timeout','5','--json'])).out).summary, values={hitstop_ms:110,shake_px:0,shake_ms:180};
      const [based,both,held]=await Promise.all([say({values,mix:{freeze:'heavy',shake:'snappy'}},{shake_px:8,shake_ms:180}),say({kept:[],mix:{freeze:'heavy',shake:'snappy'}}),say({kept:[],mix:{freeze:'yours',shake:'original'},values:{hitstop_ms:77,shake_px:0,shake_ms:0}},{hitstop_ms:90})]);
      assert.match(based,/hitstop_ms 110 \(was 0\), shake_px 0 \(was 8 before this round, originally 0\), shake_ms 180 \(unchanged this round, originally 0\)\./);
      assert.match(both,/not marked as kept: Freeze on hit \(hitstop\) from Heavy and Camera kick \(screen shake\) from Snappy\. The next round starts with them too\./);
      assert.match(held,/hitstop_ms 77 \(was 0\)/);
    }),
    check('a pending reload is no refusal',async t=>{
      const dir=folder(t,{...sent(),'.takes/live.json':live({at:Date.now()+9000,round:'r0',engine:'web',needs_restart:'r1',error:{round:'r1',reason:'old'}})});
      const {code,out}=await cli(dir,['wait','--timeout','5.6']);
      assert.equal(code,3,out);assert.match(out,/is waiting for a reload, because the round uses new code/);assert.doesNotMatch(out,/refused/);
    }),
    check('an answer from before the first switch is described by its values',async t=>{
      const say=async(change,given)=>JSON.parse((await cli(folder(t,sent(lines(reply({kept:[],note:'',...change})),given && {'.takes/round.json':{...round(given),id:'r1'}})),['wait','--timeout','5','--json'])).out).summary;
      const held={mix:{freeze:'original',shake:'original'},values:{hitstop_ms:77,shake_px:0,shake_ms:0}}, base={base:{hitstop_ms:90}};
      const [use,more,yours,exact]=await Promise.all([say({...held,action:'use'}),say(held),say({...held,mix:{freeze:'yours',shake:'original'},action:'use'},base),say({mix:{freeze:'yours',shake:'original'},values:{hitstop_ms:90,shake_px:0,shake_ms:0}},base)]);
      for(const s of [use,more,yours]) { assert.match(s,/Freeze on hit \(hitstop\) is as they had it before this round\. Camera kick/);assert.doesNotMatch(s,/Freeze on hit \(hitstop\) (stays|is back)/); }
      assert.match(use,/^Build this\..*Camera kick \(screen shake\) stays original/);assert.match(more,/Camera kick \(screen shake\) is back to original/);
      assert.match(exact,/not marked as kept: Freeze on hit \(hitstop\) from what they already had\./);
    }),
    check('asks again when a final answer has no values, and puts their words first',async t=>{
      const say=async change=>JSON.parse((await cli(folder(t,sent(lines(reply({action:'use',...change})))),['wait','--timeout','5','--json'])).out).summary;
      const [bare,mixless,noted,quiet]=await Promise.all([say({mix:{},values:{}}),say({mix:{}}),say({}),say({note:' '})]);
      for(const text of [bare,mixless]) { assert.match(text,/Next: change nothing\. Ask the developer to answer again/);assert.doesNotMatch(text,/Build this|new defaults|delete|clean/); }
      assert.match(noted,/Next: Apply their words first\. Ask if they conflict with the values\. Then make those exact values/);
      assert.match(quiet,/Next: make those exact values/);
    }),
    check('words amounts, what they already had and a problem without a round',async t=>{
      const say=async(change,files)=>JSON.parse((await cli(folder(t,sent(lines(reply(change)),files)),['wait','--timeout','5','--json'])).out).summary, yours={freeze:'yours',shake:'yours'};
      const [less,more,had,turned,problem,based]=await Promise.all([say({amount:{freeze:0.7,shake:1.8},mix:{freeze:'heavy',shake:'snappy'},seconds:{yours:5}}),say({action:'use',amount:{freeze:0.4000001,shake:1.4},mix:{freeze:'yours',shake:'snappy'}}),
        say({action:'use',mix:yours}),say({action:'use',mix:yours,amount:{freeze:1.4}}),say({round:null,mix:{},kept:[],values:{},originals:{},note:'jump feels floaty'}),
        say({action:'use',mix:{freeze:'original',shake:'original'},values:{hitstop_ms:0,speed:7},originals:{hitstop_ms:0,speed:5}})]);
      assert.match(less,/They kept Freeze on hit \(hitstop\) from Heavy, a bit less\. Also on when they answered, not marked as kept: Camera kick \(screen shake\) from Snappy, a lot more\. The next round starts with it too\./);
      assert.match(less,/5 s on what they already had/);assert.match(less,/next push starts from exactly those values/);assert.doesNotMatch(less,/start\.keep/);
      assert.match(more,/Freeze on hit \(hitstop\) comes from what they already had, a lot less\. Camera kick \(screen shake\) comes from Snappy, a bit more\./);
      assert.match(had,/^Build what they already had\. The last round added nothing.*make those exact values/s);
      assert.match(turned,/^Build this\..*a bit more/);
      assert.match(problem,/^They described a problem from inside the game: "jump feels floaty"\.\nNext: look at the code for that moment.*add dials.*push a first round/);
      assert.doesNotMatch(problem,/confirm|round null/);
      assert.match(based,/^Build this\./); // A dial only the base sets still differs.
    }),
    check('waits for a problem when a game runs without a round',async t=>{
      const dir=folder(t,{'.takes/live.json':live()});fakeGame(t,dir);
      const run=start(['wait','--timeout','20','--game',dir]);
      await sleep(500);
      fs.appendFileSync(box(dir,'replies.jsonl'),lines(reply({round:null,note:'too slow'}),reply({seq:2,at:2,round:null,note:''})));
      const r=await run.done;
      assert.equal(r.code,0,r.all);assert.match(r.out,/problem from inside the game: "too slow"/);
    }),
    check('says when the answer belongs to an older round',async t=>{
      const dir=folder(t,sent(lines(reply({action:'use'})),{'.takes/round.json':{...round(),id:'r2'}})), copy=folder(t);
      const want=/answers round r1\. Round r2 was sent since.*\nNext: confirm they want this over round r2\. Change nothing until they say yes\. .*make those exact values/s;
      fs.cpSync(dir,copy,{recursive:true});
      const [text,data]=await Promise.all([cli(dir,['wait','--timeout','5']),cli(copy,['wait','--timeout','5','--json'])]);
      assert.match(text.out,want);assert.equal(text.out.match(/was sent since/g).length,1);
      assert.match(JSON.parse(data.out).summary,want);
    }),
    check('stops when the game keeps refusing the round, and when there is none',async t=>{
      const dir=folder(t,sent());fakeGame(t,dir,()=>'no such dial');
      const [r,none]=await Promise.all([cli(dir,['wait','--timeout','20']),cli(folder(t),['wait','--timeout','5'])]);
      assert.equal(r.code,1);assert.match(r.err,/refused round r1: no such dial/);
      assert.equal(none.code,1);assert.match(none.err,/no round to answer/);
    })
  ]);
});

test('status and arguments',cases,async t=>{
  const check=(name,run)=>t.test(name,run);
  await Promise.all([
    check('shows the game, dials and unread answers without consuming them',async t=>{
      const dir=folder(t,sent(lines(reply())));
      const r=await cli(dir,['status']);
      assert.equal(r.code,0);
      assert.match(r.out,/Arena is running with round r1 loaded/);assert.match(r.out,/hitstop_ms: number, original 0, at least 0 and at most 250/);assert.match(r.out,/1 unread answer/);
      const s=JSON.parse((await cli(dir,['status','--json'])).out);
      assert.deepEqual([s.running,s.applied,s.unread,s.moment],[true,'r1',1,true]);
      write(dir,{'.takes/live.json':live({at:0})});
      const closed=(await cli(dir,['status'])).out;
      assert.match(closed,/Ask the developer to start it\./);assert.match(closed,/It was closed\. It had these dials/);assert.doesNotMatch(closed,/window|last seen/);
      write(dir,{'.takes/live.json':'{"torn'});
      assert.match((await cli(dir,['status'])).out,/No game is running/);
    }),
    check('refuses bad arguments and folders that are not projects',async t=>{
      const dir=folder(t);
      for(const [args,code,want] of [[['psuh'],2,/Did you mean push/],[[],2,/Usage/],[['push'],2,/needs a file/],[['wait','--timeout','110s'],2,/number of seconds/],
        [['wait','--force'],2,/does not take --force/],[['push','a','b'],2,/too many/],[['push','missing.json'],1,/Cannot read/],[['serve','--port','x'],2,/--port must be/]]) {
        const r=await cli(dir,args);
        assert.equal(r.code,code,r.all);assert.match(r.err,want);
      }
      for(const bad of [os.homedir(),path.parse(os.homedir()).root,path.dirname(os.homedir())]) assert.match((await cli(bad,['status'])).err,/not a game project/);
      assert.match((await cli(path.join(dir,'nope'),['status'])).err,/does not exist/);
      assert.equal((await start(['status'],{cwd:dir}).done).code,0);
    })
  ]);
});

async function relay(t,dir,...args) {
  const run=start(['serve','--port','0','--json','--game',dir,...args]);
  t.after(async()=>{run.child.kill();await run.done;});
  for(let i=0;i<100 && !run.out.includes('}');i++) await sleep(50);
  assert.ok(run.out,run.err);
  return {run,url:JSON.parse(run.out).url.slice(0,-1)};
}
// Raw requests, because fetch cleans up the very paths and headers under test.
function raw(url,target,{method='GET',headers={},body}={}) {
  const {port}=new URL(url);
  return new Promise((done,no)=>{
    const req=http.request({host:'127.0.0.1',port,path:target,method,headers},res=>{
      let text='';res.on('data',d=>text+=d).on('end',()=>done({status:res.statusCode,headers:res.headers,text}));
    }).on('error',no);
    req.end(body);
  });
}
const json={'Content-Type':'application/json'};

test('relay',cases,async t=>{
  const check=(name,run)=>t.test(name,run);
  await Promise.all([
    check('carries a round, the live state and replies',async t=>{
      const dir=folder(t,{'index.html':'<p>game'}), {url}=await relay(t,dir);
      assert.equal((await fetch(`${url}/takes/round`)).status,204);
      await cli(dir,['push','-'],{input:JSON.stringify(round())});
      const read=async headers=>{const r=await raw(url,'/takes/round',{headers:{Origin:'http://localhost:5173',...headers}});assert.match(r.headers['access-control-expose-headers'],/\bTakes-Read\b/);return [r.status,r.headers['takes-read']];};
      const place={round:'r1',take:'heavy',mix:{freeze:'heavy'},kept:['freeze'],amount:{freeze:0.7}};
      const got=await fetch(`${url}/takes/round`), etag=got.headers.get('etag');
      assert.deepEqual(await read(),[200,'0']); // Only a round number is stored so far.
      assert.equal((await got.json()).id,'r1');
      assert.equal((await raw(url,'/takes/round',{headers:{'If-None-Match':etag}})).status,304);
      assert.equal((await raw(url,'/takes/live',{method:'POST',headers:json,body:JSON.stringify(live(place))})).status,204);
      assert.deepEqual({...load(dir,'live.json'),...place},load(dir,'live.json'));
      fs.writeFileSync(box(dir,'replies.jsonl'),lines(reply({seq:4,at:1}))+'{"version":1,"se');
      const waiting=start(['wait','--timeout','20','--game',dir]);
      const {seq,...body}=reply({note:'n'.repeat(600),amount:{freeze:0.7},mix:{freeze:'yours',shake:'original'},seconds:{yours:3}});
      const answers=await Promise.all([body,{...body,at:5},{...body,at:6},body].map(b=>raw(url,'/takes/reply',{method:'POST',headers:json,body:JSON.stringify(b)})));
      assert.deepEqual(answers.map(a=>a.status),[200,200,200,200]);
      const seqs=answers.map(a=>JSON.parse(a.text).seq);
      assert.deepEqual([...new Set(seqs)].sort(),[5,6,7]);
      assert.equal((await waiting.done).code,0);
      const {seq:last}=load(dir,'cursor.json');
      assert.deepEqual([await read(),await read({'If-None-Match':etag})],[[200,String(last)],[304,String(last)]]);
      fs.rmSync(box(dir,'round.json'));
      assert.deepEqual(await read(),[204,String(last)]);
      const file=fs.readFileSync(box(dir,'replies.jsonl'),'utf8').trim().split('\n');
      assert.equal(file.length,5);
      assert.equal(JSON.parse(file.at(-1)).note.length,500);
      for(const key of ['originals','amount','mix','seconds']) assert.deepEqual(JSON.parse(file.at(-1))[key],body[key]);
      const problem=await raw(url,'/takes/reply',{method:'POST',headers:json,body:JSON.stringify({...body,at:9,round:null,mix:{},kept:[],amount:{},values:{},originals:{},seconds:{},note:'floaty'})});
      assert.deepEqual([problem.status,JSON.parse(problem.text)],[200,{seq:8}]);
    }),
    check('refuses foreign hosts, foreign pages, wrong types, big and broken bodies',async t=>{
      const dir=folder(t,{'index.html':'<p>game'}), {url}=await relay(t,dir), get=headers=>raw(url,'/takes/round',{headers});
      const post=(target,body,headers=json)=>raw(url,target,{method:'POST',headers,body});
      for(const Host of ['evil.example','127.0.0.1.evil.example','localhost.evil.example:80','127.0.0.1@evil.example']) assert.equal((await get({Host})).status,403,Host);
      for(const Host of ['localhost:9','127.0.0.1','[::1]:4747']) assert.equal((await get({Host})).status,204,Host);
      for(const Origin of ['https://evil.example','null','http://localhost.evil.example','http://evil.example/.localhost','http://evillocalhost','http://.localhost','http://127.0.0.1@evil.example','file://']) {
        const r=await get({Origin});
        assert.equal(r.status,403,Origin);assert.equal(r.headers['access-control-allow-origin'],undefined);
      }
      for(const Origin of ['http://localhost:5173','http://arena.localhost:5173','http://127.0.0.1:8080','http://[::1]:3000']) assert.equal((await get({Origin})).headers['access-control-allow-origin'],Origin);
      const embed={'Sec-Fetch-Site':'cross-site','Sec-Fetch-Mode':'no-cors'};
      assert.equal((await raw(url,'/index.html',{headers:{...embed,Referer:'https://evil.example/'}})).status,403);
      assert.equal((await raw(url,'/index.html',{headers:embed})).status,403);
      assert.equal((await raw(url,'/index.html',{headers:{...embed,Referer:'http://localhost:5173/'}})).status,200);
      const flight=await raw(url,'/takes/reply',{method:'OPTIONS',headers:{Origin:'http://localhost:5173','Access-Control-Request-Method':'POST'}});
      assert.equal(flight.status,204);assert.match(flight.headers['access-control-allow-headers'],/Content-Type/);
      const {seq,...good}=reply(), text=JSON.stringify(good);
      assert.equal((await post('/takes/reply',text,{'Content-Type':'text/plain'})).status,415);
      assert.equal((await post('/takes/reply',text,{})).status,415);
      assert.equal((await post('/takes/reply','{"a')).status,400);
      assert.equal((await post('/takes/reply','[]')).status,400);
      assert.equal((await post('/takes/live','{}')).status,400);
      assert.equal((await post('/takes/reply',JSON.stringify({...good,note:'x'.repeat(65*1024)}))).status,413);
      const wrong=await post('/takes/reply',JSON.stringify({...good,action:'delete',mix:{freeze:3},round:'../x'}));
      assert.equal(wrong.status,400);assert.match(wrong.text,/round, action, mix/);
      const {originals,...older}=good;
      for(const [body,key] of [[older,/: originals\./],[{...good,originals:{hitstop_ms:null}},/: originals\./],[{...good,action:'use',mix:{},values:{}},/: mix, values\./],
        [{...good,amount:{freeze:0.5}},/: amount\./],[{...good,round:null,note:' '},/: note\./],[{...good,round:null,action:'use'},/: round\./]]) {
        const r=await post('/takes/reply',JSON.stringify(body));
        assert.equal(r.status,400);assert.match(r.text,key);
      }
      assert.equal((await raw(url,'/takes/reply')).status,405);
      assert.equal((await raw(url,'/index.html',{method:'DELETE'})).status,405);
      assert.equal(fs.existsSync(box(dir,'replies.jsonl')),false);
      const outside=Object.values(os.networkInterfaces()).flat().find(a=>a.family==='IPv4' && !a.internal);
      if(outside) await assert.rejects(new Promise((done,no)=>net.connect({host:outside.address,port:new URL(url).port,timeout:1500},done).on('error',no).on('timeout',()=>no(Error('timeout')))));
    }),
    check('serves the game with the right types and nothing outside or hidden',async t=>{
      const outer=folder(t,{'secret.txt':'SECRET'}), dir=path.join(outer,'game');
      write(dir,{'index.html':'<p>game','js/a b.js':'1','m.mjs':'1','x.wasm':'\0asm','d.json':'{}','s.css':'a{}','p.PNG':'1','m.glb':'1','s.ogg':'1','z.weird':'1','empty.js':'',
        'sub/index.html':'<p>sub','bare/a.js':'1','.git/config':'SECRET','.env':'SECRET','.takes/round.json':'{"id":"SECRET"','deep/.hide/a.js':'SECRET'});
      let linked=false;
      try { fs.symlinkSync(outer,path.join(dir,'link'),'junction');fs.symlinkSync(path.join(dir,'.git'),path.join(dir,'gitlink'),'junction');linked=true; } catch { t.diagnostic('links unavailable'); }
      const {url}=await relay(t,dir);
      for(const [file,type] of [['/',/^text\/html/],['/js/a%20b.js',/^text\/javascript/],['/m.mjs?v=2',/^text\/javascript/],['/x.wasm',/^application\/wasm$/],['/d.json',/^application\/json/],['/s.css',/^text\/css/],
        ['/p.PNG',/^image\/png/],['/m.glb',/^model\/gltf-binary/],['/s.ogg',/^audio\/ogg/],['/z.weird',/^application\/octet-stream/],['/empty.js',/^text\/javascript/],['/sub/',/^text\/html/]]) {
        const r=await raw(url,file);
        assert.equal(r.status,200,file);assert.match(r.headers['content-type'],type,file);assert.equal(r.headers['x-content-type-options'],'nosniff');
      }
      assert.equal((await raw(url,'/sub')).headers.location,'/sub/');
      assert.equal((await raw(url,'/bare/')).status,404);
      const attacks=['/../secret.txt','/%2e%2e/secret.txt','/..%2fsecret.txt','/..%5csecret.txt','/..\\secret.txt','/%252e%252e/secret.txt','/js/../../secret.txt','//../secret.txt','/.git/config','/%2egit/config','/.env',
        '/.takes/round.json','/deep/.hide/a.js','/js/../.env','/GIT~1/config','/TAKES~1/round.json','/C:/Windows/win.ini','/C%3a/Windows/win.ini',`/${encodeURIComponent(path.join(outer,'secret.txt'))}`,
        '/index.html::$DATA','/index.html%00.js','/%ff','/%','/con','http://evil.example/index.html',...linked?['/link/secret.txt','/gitlink/config']:[]];
      for(const target of attacks) {
        const r=await raw(url,target);
        assert.ok([400,403,404].includes(r.status),`${target} gave ${r.status}`);assert.doesNotMatch(r.text,/SECRET|\[fonts\]/,target);
      }
      assert.equal((await raw(url,'/takes/round')).status,503);
      assert.equal((await raw(url,'/index.html',{method:'HEAD'})).text,'');
    }),
    check('sends the part of a file that a player seeks to',async t=>{
      const dir=folder(t,{'s.wav':'0123456789','empty.wav':''}), {url}=await relay(t,dir), get=(range,file='/s.wav',more={})=>raw(url,file,{...more,headers:{...range&&{Range:range},...more.headers}});
      const whole=await get();assert.deepEqual([whole.status,whole.text,whole.headers['accept-ranges'],whole.headers['content-range']],[200,'0123456789','bytes',undefined]);
      for(const [range,text,where] of [['bytes=0-','0123456789','0-9'],['bytes=2-4','234','2-4'],['bytes=7-','789','7-9'],['bytes=7-99','789','7-9'],['bytes=-3','789','7-9'],['bytes=-99','0123456789','0-9'],['BYTES=9-9','9','9-9']]) {
        const r=await get(range);assert.deepEqual([r.status,r.text,r.headers['content-range'],r.headers['content-length'],r.headers['accept-ranges'],r.headers['content-type']],[206,text,`bytes ${where}/10`,String(text.length),'bytes',whole.headers['content-type']],range);
      }
      for(const [range,file,size] of [['bytes=10-','/s.wav',10],['bytes=99-100','/s.wav',10],['bytes=-0','/s.wav',10],['bytes=0-','/empty.wav',0]]) { const r=await get(range,file);assert.deepEqual([r.status,r.headers['content-range'],r.text],[416,`bytes */${size}`,''],range); }
      // Several ranges, or nonsense, get the whole file.
      for(const range of ['bytes=0-1,4-5','bytes=5-2','bytes=-','bytes=a-b','items=0-1']) { const r=await get(range);assert.deepEqual([r.status,r.text],[200,'0123456789'],range); }
      assert.equal((await get('bytes=2-4','/s.wav',{headers:{'If-Range':'"old"'}})).status,200,'it may be another file by now');
      const head=await get('bytes=2-4','/s.wav',{method:'HEAD'});assert.deepEqual([head.status,head.text],[200,'']);
    }),
    check('names itself on every response',async t=>{
      const dir=folder(t,{'index.html':'<p>game'}), {url}=await relay(t,dir), Origin='http://localhost:5173', ids=new Set();
      for(const [target,headers,status] of [['/index.html',{Origin},200],['/takes/round',{Origin},204],['/.env',{Origin},403],['/takes/round',{Host:'evil.example'},403],['/nope',{Origin},404]]) {
        const r=await raw(url,target,{headers});
        assert.equal(r.status,status,target);assert.match(r.headers['takes-relay']??'',/^[0-9a-f]{16}$/,`${target} ${status}`);ids.add(r.headers['takes-relay']);
        if(headers.Origin) assert.match(r.headers['access-control-expose-headers'],/\bTakes-Relay\b/);
      }
      assert.equal(ids.size,1);
    }),
    check('explains a taken port',async t=>{
      const dir=folder(t), other=folder(t), {url}=await relay(t,dir), port=new URL(url).port;
      const [same,different]=await Promise.all([cli(dir,['serve','--port',port]),cli(other,['serve','--port',port])]);
      assert.equal(same.code,0,same.all);assert.match(same.out,/relay for this game already runs/);
      assert.equal(different.code,1);assert.match(different.err,/a Takes relay for a different game/);
      const plain=http.createServer((q,s)=>s.end('hi'));
      await new Promise(done=>plain.listen(0,'127.0.0.1',done));
      t.after(()=>plain.close());
      assert.match((await cli(dir,['serve','--port',String(plain.address().port)])).err,/taken by another program/);
    }),
    check('stops cleanly on Ctrl+C',async t=>{
      const dir=folder(t), args=[TOOL,'serve','--port','0','--game',dir];
      // Windows cannot send Ctrl+C to one child, so there the child raises the signal event itself.
      const raise='data:text/javascript,process.stdin.on("end",()=>process.emit("SIGINT")).resume()';
      const child=spawn(process.execPath,process.platform==='win32'?['--import',raise,...args]:args);
      const closed=new Promise(done=>child.on('close',(code,signal)=>done({code,signal})));
      const [out]=await new Promise(done=>child.stdout.once('data',(...d)=>done(d)));
      assert.equal((await fetch(/http\S+/.exec(String(out))[0])).status,404); // Leaves an idle connection open.
      if(process.platform==='win32') child.stdin.end();else child.kill('SIGINT');
      assert.deepEqual(await closed,{code:0,signal:null});
    })
  ]);
});

test('clean',cases,async t=>{
  const check=(name,run)=>t.test(name,run);
  await Promise.all([
    check('deletes its own files and exits 0 when nothing refers to Takes',async t=>{
      const dir=folder(t,{...sent(),'.takes/round.json.12.tmp':'x','.takes/live.json':live({at:1}),'src/a.js':'// It takes. Mistakes.js takes.length\nconst t="Give and takes.";partakes.go()',
        'README.md':'Takes.dial','node_modules/x/i.js':'Takes.dial()','Library/a.cs':'Takes.Dial()','dist/b.js':'Takes.dial()','.git/c.js':'Takes.dial()','big.js':'Takes.dial()\n'.repeat(200000),'pic.png':Buffer.from('\0Takes.dial()')});
      const r=await cli(dir,['clean']);
      assert.equal(r.code,0,r.all);assert.match(r.out,/Deleted \.takes\/.*No reference to Takes is left in 1 searched file/s);
      assert.equal(fs.existsSync(path.join(dir,'.takes')),false);
      assert.match((await cli(dir,['clean'])).out,/There was no \.takes/);
    }),
    check('lists real leftovers in every engine and touches none',async t=>{
      const files={'game.js':'\nconst h=Takes.dial("h",0);','index.html':'<script src="/takes.js"></script>','v.ts':'import {dial} from "./lib/takes";','P.cs':'using GameDev.Takes;','Q.cs':'x=GameDev.Takes.Get();',
        'project.godot':'T="*res://addons/takes/takes.gd"','G.asmdef':'{"references":["Takes"]}','public/takes.js':'x','h.js':'const feel=takes.dials({a:1})','ok.js':'it takes.a while','Assets/Takes/Takes.cs':'x','addons/takes/takes.gd':'x'};
      const dir=folder(t,files), r=await cli(dir,['clean','--json']), found=JSON.parse(r.out).leftovers;
      assert.equal(r.code,1);
      assert.deepEqual(found.map(f=>f.file).sort(),['Assets/Takes/','G.asmdef','P.cs','Q.cs','addons/takes/','game.js','h.js','index.html','project.godot','public/takes.js','v.ts'].sort());
      assert.deepEqual([found.find(f=>f.file==='game.js').line,found.find(f=>f.file==='game.js').text],[2,'const h=Takes.dial("h",0);']);
      assert.ok((await cli(dir,['clean'])).out.includes('game.js:2  const h=Takes.dial("h",0);'));
      for(const [name,data] of Object.entries(files)) assert.equal(fs.readFileSync(path.join(dir,name),'utf8'),data);
    }),
    check('leaves the folder alone when it holds anything else or an unread answer',async t=>{
      const off={'.takes/live.json':live({at:1})}, strange=folder(t,sent('',{...off,'.takes/notes.txt':'mine'})), nested=folder(t,sent('',{...off,'.takes/round.json.tmp/a':'mine'})), waiting=folder(t,sent(lines(reply()),off));
      const [a,b,c]=await Promise.all([strange,nested,waiting].map(d=>cli(d,['clean'])));
      assert.deepEqual([a.code,b.code,c.code],[1,1,1]);
      assert.match(a.out,/did not make, so it was left alone: notes\.txt/);assert.match(b.out,/round\.json\.tmp/);assert.match(c.out,/1 unread answer/);
      for(const d of [strange,nested,waiting]) assert.ok(fs.existsSync(box(d,'round.json')));
    }),
    check('refuses while the game runs and while an answer is damaged',async t=>{
      const off={'.takes/live.json':live({at:1}),'.takes/cursor.json':{version:1,seq:1,session:'k3f9',at:reply().at}}, read=lines(reply());
      const on=folder(t,sent()), broken=folder(t,sent(read+'{"version":1,"se\n',off)), torn=folder(t,sent(read+'{"version":1,"se',off)), old=folder(t,sent('{"damaged\n'+read,off));
      const all=[on,broken,torn], before=all.map(d=>fs.readdirSync(path.join(d,'.takes')).map(n=>fs.readFileSync(box(d,n),'utf8')));
      const [a,b,c,d]=await Promise.all([...all,old].map(d=>cli(d,['clean'])));
      assert.deepEqual([a.code,b.code,c.code,d.code],[1,1,1,0]);
      assert.match(a.out,/Close the game, wait 6 seconds and run clean again/);
      for(const r of [b,c]) assert.match(r.out,/damaged answer.*Read that file.*delete that one file and run clean again/);
      assert.deepEqual(all.map(d=>fs.readdirSync(path.join(d,'.takes')).map(n=>fs.readFileSync(box(d,n),'utf8'))),before);
      fs.rmSync(box(torn,'replies.jsonl'));
      assert.equal((await cli(torn,['clean'])).code,0);
    }),
    check('searches UTF-16 source and lists what it did not search',async t=>{
      const text='\ufeffclass A {}\nTakes.Dial("x");', dir=folder(t,{'Le.cs':Buffer.from(text,'utf16le'),'Be.cs':Buffer.from(text,'utf16le').swap16()});
      const found=JSON.parse((await cli(dir,['clean','--json'])).out).leftovers;
      assert.deepEqual(found.map(f=>[f.file,f.line,f.text]).sort(),[['Be.cs',2,'Takes.Dial("x");'],['Le.cs',2,'Takes.Dial("x");']]);
      const quiet=folder(t,{'a.js':'1','node_modules/x/i.js':'1','sub/dist/b.js':'1','build/c.js':'1','sub/build/d.js':'1','big.js':'1;'.repeat(1100000),'big.png':Buffer.alloc(2200000)});
      const [r,data]=await Promise.all([cli(quiet,['clean']),cli(quiet,['clean','--json'])]);
      assert.deepEqual([r.code,data.code],[0,0]);assert.match(r.out,/Not searched, because they are output folders or files over 2 MB: /);
      assert.deepEqual(JSON.parse(data.out).notSearched.sort(),['big.js','build/','node_modules/','sub/dist/']);
    }),
    check('finds indirect references and leaves prose alone',async t=>{
      const files={'a.js':'const {dial}=Takes;','b.js':'} = Takes;','c.js':'if(typeof Takes!=="undefined") go();','d.gd':'var t = get_node("/root/Takes")','e.cs':'  Takes takes;','f.cs':'[SerializeField] private Takes takes;','g.cs':'class A { static Takes t = null; }'};
      const prose='// Takes damage; then dies. This takes = 3 turns.\nsay("Takes time; be patient");\n * Takes over; see typeof takes.\nlabel = "Takes a while";\nconst text="Takes two hits", takes=4;\nconst {dial}=mistakes;';
      const found=JSON.parse((await cli(folder(t,{...files,'prose.js':prose}),['clean','--json'])).out).leftovers;
      assert.deepEqual(found.map(f=>f.file).sort(),Object.keys(files));
    })
  ]);
});

test('add',cases,async t=>{
  const check=(name,run)=>t.test(name,run);
  const kit=t=>{
    const dir=folder(t,{'web/takes.js':'web','web/connect.txt':'\ufeffLINE ONE','web/extra.js':'no','unity/Takes.cs':'cs','unity/Editor/E.cs':'e','unity/connect.txt':'u','godot/takes.gd':'gd'});
    fs.copyFileSync(TOOL,path.join(dir,'takes.mjs'));
    return path.join(dir,'takes.mjs');
  };
  await Promise.all([
    check('copies each runtime, prints its snippet and ignores .takes once',async t=>{
      const tool=kit(t), web=folder(t,{'index.html':'','.gitignore':'dist'}), vite=folder(t,{'index.html':'','public/a':'','src/a':''}), unity=folder(t,{'Assets/a':''}), godot=folder(t,{'project.godot':''});
      const r=await cli(web,['add','web'],{tool});
      assert.equal(r.code,0,r.all);assert.match(r.out,/Copied takes\.js\..*Added \.takes\/ to \.gitignore.*LINE ONE/s);
      assert.equal(fs.readFileSync(path.join(web,'.gitignore'),'utf8'),'dist\n.takes/\n');
      assert.match((await cli(web,['add','web'],{tool})).out,/already in place/);
      assert.equal(fs.readFileSync(path.join(web,'.gitignore'),'utf8'),'dist\n.takes/\n');
      assert.equal(fs.existsSync(path.join(web,'extra.js')),false);
      await cli(vite,['add','web'],{tool});
      assert.ok(fs.existsSync(path.join(vite,'src/takes.js')));assert.equal(fs.existsSync(path.join(vite,'.gitignore')),false);
      await cli(unity,['add','unity'],{tool});
      assert.ok(fs.existsSync(path.join(unity,'Assets/Takes/Editor/E.cs')));assert.equal(fs.existsSync(path.join(unity,'Assets/Takes/connect.txt')),false);
      assert.match((await cli(godot,['add','godot'],{tool})).out,/no godot\/connect\.txt/);
      assert.ok(fs.existsSync(path.join(godot,'addons/takes/takes.gd')));
    }),
    check('leaves a UTF-16 .gitignore alone and warns',async t=>{
      const bytes=Buffer.from('\ufeffdist\r\n','utf16le'), dir=folder(t,{'index.html':'','.gitignore':bytes}), r=await cli(dir,['add','web'],{tool:kit(t)});
      assert.equal(r.code,0,r.all);assert.match(r.out,/Warning: \.gitignore is saved as UTF-16/);
      assert.ok(fs.readFileSync(path.join(dir,'.gitignore')).equals(bytes));
    }),
    check('refuses changed files, wrong projects and a tool copied alone',async t=>{
      const tool=kit(t), dir=folder(t,{'index.html':'','takes.js':'mine'}), alone=folder(t);
      const r=await cli(dir,['add','web'],{tool});
      assert.equal(r.code,1);assert.match(r.err,/exist and differ: takes\.js\. Add --force only if these are an older copy of this runtime/);assert.equal(fs.readFileSync(path.join(dir,'takes.js'),'utf8'),'mine');
      assert.equal((await cli(dir,['add','web','--force'],{tool})).code,0);
      assert.equal(fs.readFileSync(path.join(dir,'takes.js'),'utf8'),'web');
      assert.match((await cli(dir,['add','unity'],{tool})).err,/does not look like a unity project/);
      assert.equal((await cli(dir,['add','unreal'],{tool})).code,2);
      fs.copyFileSync(TOOL,path.join(alone,'takes.mjs'));
      assert.match((await cli(dir,['add','web'],{tool:path.join(alone,'takes.mjs')})).err,/runtime is not next to this tool/);
    })
  ]);
});

});
