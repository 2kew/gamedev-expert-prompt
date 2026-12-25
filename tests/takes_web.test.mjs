// The web runtime in a real Chrome, with the real relay and the real command line tool.
import {after,before,describe,test} from 'node:test';
import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import fs from 'node:fs';
import http from 'node:http';
import {createRequire} from 'node:module';
import os from 'node:os';
import path from 'node:path';
import {fileURLToPath,pathToFileURL} from 'node:url';

const ROOT=fileURLToPath(new URL('..',import.meta.url)), TOOL=path.join(ROOT,'skills/takes/takes.mjs'), RUNTIME=path.join(ROOT,'skills/takes/web/takes.js');
const CHROME=process.env.CHROME_PATH??'C:/Program Files/Google/Chrome/Application/chrome.exe';
const SHOTS=process.env.TAKES_SHOTS;           // a folder, to save screenshots on the way
let chromium;
try { ({chromium}=createRequire(path.join(ROOT,'.local/playground-qa/package.json'))('playwright-core')); } catch { /* skipped below */ }
const skip=!chromium?'playwright-core is not in .local/playground-qa':!fs.existsSync(CHROME)?`no Chrome at ${CHROME}`:false;
// With TAKES_BROWSER=1 a missing browser is a failure and not a skip.
if(skip && process.env.TAKES_BROWSER==='1') test('takes in a browser',()=>assert.fail(skip));
const sleep=ms=>new Promise(done=>setTimeout(done,ms));
// Closes things in the opposite order they were opened: the page before its relay, the relay before its folder.
const opened=new WeakMap();
function last(t,fn) {
  if(!opened.has(t)) { opened.set(t,[]);t.after(async()=>{const errors=[];for(const f of opened.get(t).reverse()) { try { await f(); } catch(e) { errors.push(e); } } if(errors.length) throw errors[0];}); }
  opened.get(t).push(fn);
}

// ---------- Game, tool and servers

const GAME=`import { takes } from './takes.js';
const make=()=>({speed:5,mesh:{position:{x:2}},material:{color:{isColor:true,hex:'ff0000',exact:true,getHexString(){return this.hex;},set(h){this.hex=h.slice(1);this.exact=false;return this;},copy(o){this.hex=o.hex;this.exact=o.exact;return this;},clone(){return {...this};}}}});
window.player??=make(); window.enemy??={...make(),speed:8};
window.feel=takes.dials({hitstop_ms:{value:0,min:0,max:250},shake_px:{value:0,min:0,max:40},sound:{value:'tick',choices:['tick','thud']},trail:false});
takes.bind('speed',player,'speed',{min:0,max:20}); takes.bind('speed',enemy,'speed',{min:0,max:20});
takes.bind('tint',player,'material.color'); takes.bind('x',player,'mesh.position.x');
window.restarts??=0; takes.moment(()=>{restarts++;}); takes.pause(on=>{window.paused=on;});
window.takes=takes;`;
const page=(head='',body='<script type="module" src="./game.js"></script>')=>`<!doctype html><title>Arena</title><link rel="icon" href="data:,">${head}<body><canvas id="game" tabindex="0" style="width:600px;height:400px"></canvas>${body}`;
const ROUND={
  ask:'Hits feel weak',
  parts:[
    {id:'freeze',name:'Freeze on hit',term:'hitstop',notice:'The game holds still for a blink.',dials:['hitstop_ms']},
    {id:'camera',name:'Camera kick',term:'screen shake',dials:['shake_px']},
    {id:'body',name:'Body',dials:['speed','tint','sound','trail']}
  ],
  takes:[
    {id:'heavy',name:'Heavy',say:'Like a door slamming.',set:{hitstop_ms:110,shake_px:9,speed:3,tint:'#00ff00',sound:'thud'}},
    {id:'snappy',name:'Snappy',set:{hitstop_ms:35,shake_px:3,trail:true}}
  ]
};
function folder(t,files={}) {
  const dir=fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(),'takes web ')));
  last(t,()=>fs.rmSync(dir,{recursive:true,force:true,maxRetries:20,retryDelay:50}));
  for(const [name,text] of Object.entries({'index.html':page(),'game.js':GAME,...files})) fs.writeFileSync(path.join(dir,name),text);
  fs.copyFileSync(RUNTIME,path.join(dir,'takes.js'));
  return dir;
}
function cli(dir,args,input) {
  const child=spawn(process.execPath,[TOOL,...args,'--game',dir]);
  let out='';
  child.stdout.on('data',d=>out+=d);child.stderr.on('data',d=>out+=d);
  child.stdin.end(input);
  return new Promise(done=>child.on('close',code=>done({code,out})));
}
const push=async(dir,round,...flags)=>{const r=await cli(dir,['push','-',...flags],JSON.stringify(round));assert.equal(r.code,0,r.out);
  // On a busy machine the tool may give up waiting before the page has had its turn.
  if(/has not reported it/.test(r.out)) { const {id}=JSON.parse(fs.readFileSync(box(dir,'round.json'),'utf8'));await until(()=>[live(dir).round,live(dir).needs_restart].includes(id),`round ${id} in the game`,20000); }
  return r.out;};
async function serve(t,dir,port=0) {
  const child=spawn(process.execPath,[TOOL,'serve','--port',String(port),'--game',dir]);
  const stop=()=>new Promise(done=>{if(child.exitCode!==null||child.signalCode) return done();child.on('close',done);child.kill();});
  last(t,stop);
  let out='';
  child.stderr.on('data',d=>out+=d);
  const url=await new Promise((done,no)=>{child.stdout.on('data',d=>{out+=d;const m=/http:\/\/127\.0\.0\.1:\d+/.exec(out);if(m) done(m[0]);});child.on('close',()=>no(new Error(`the relay did not start: ${out}`)));});
  return {url,port:Number(new URL(url).port),stop};
}
// Any other dev server.
async function plainServer(t,dir) {
  const types={'.js':'text/javascript','.html':'text/html'}, server=http.createServer((req,res)=>{
    const file=path.join(dir,new URL(req.url,'http://x').pathname.replace(/\/$/,'/index.html'));
    if(!fs.existsSync(file)) { res.writeHead(404);return res.end(); }
    res.writeHead(200,{'Content-Type':types[path.extname(file)]??'text/plain','Cache-Control':'no-store'});res.end(req.method==='HEAD'?undefined:fs.readFileSync(file));
  });
  await new Promise(done=>server.listen(0,'127.0.0.1',done));
  last(t,()=>{server.close();server.closeAllConnections();});
  return server.address().port;
}
const box=(dir,name)=>path.join(dir,'.takes',name);
const live=dir=>JSON.parse(fs.readFileSync(box(dir,'live.json'),'utf8'));
const replies=dir=>fs.existsSync(box(dir,'replies.jsonl'))?fs.readFileSync(box(dir,'replies.jsonl'),'utf8').trim().split('\n').map(l=>JSON.parse(l)):[];

// ---------- Browser

let browser;
async function open(t,url,{init,errors=0,...options}={}) {
  const context=await browser.newContext({viewport:{width:1280,height:720},...options});
  last(t,()=>context.close());
  if(init) await context.addInitScript(init);
  context.setDefaultTimeout(20000);
  const p=await context.newPage();
  p.errors=[];p.info=[];
  p.on('pageerror',e=>p.errors.push(String(e)));
  p.on('console',m=>(m.type()==='error'?p.errors:p.info).push(`${m.text()} ${m.location().url}`));
  if(errors===0) last(t,()=>assert.deepEqual(p.errors,[]));
  await p.goto(url);
  return p;
}
async function until(what,label,ms=20000) {
  let last;
  for(const end=Date.now()+ms;Date.now()<end;await sleep(40)) { try { last=await what();if(last) return last; } catch(e) { last=e; } }
  assert.fail(`${label} did not happen. Last: ${last}`);
}
const text=(p,css)=>p.locator(`#takes-overlay ${css}`).first().innerText();
const shows=(p,css,want)=>until(async()=>(await text(p,css)).includes(want),`"${want}" in ${css}`);
const feel=p=>p.evaluate(()=>({...feel}));
const press=async(p,...keys)=>{for(const k of keys) await p.keyboard.press(k);};
// Time counts per drawn frame, and a busy machine draws few.
const play=(p,ms)=>p.evaluate(ms=>new Promise(done=>{let sum=0,last=performance.now();const f=now=>{sum+=Math.min(100,now-last);last=now;if(sum>=ms) done();else requestAnimationFrame(f);};requestAnimationFrame(f);}),ms);
const shot=(p,name)=>SHOTS&&p.screenshot({path:path.join(SHOTS,name)});

describe('takes in a browser',{skip,concurrency:8},()=>{
  // Closing through Playwright can take most of a minute on a busy Windows machine. Its own handle ends Chrome at once.
  let chrome, profile;
  before(async()=>{
    profile=fs.mkdtempSync(path.join(os.tmpdir(),'takes chrome '));
    chrome=spawn(CHROME,['--headless=new','--remote-debugging-port=0',`--user-data-dir=${profile}`,'--host-resolver-rules=MAP game.test 127.0.0.1','--no-first-run','--no-default-browser-check','--disable-extensions','--disable-sync','--disable-background-networking','--disable-component-update',
      '--disable-background-timer-throttling','--disable-backgrounding-occluded-windows','--disable-renderer-backgrounding','--mute-audio','--js-flags=--expose-gc','about:blank'],{stdio:['ignore','ignore','pipe']});
    const address=await new Promise((done,no)=>{let said='';chrome.stderr.on('data',d=>{said+=d;const m=/ws:\/\/\S+/.exec(said);if(m) done(m[0]);});chrome.on('error',no);chrome.on('close',()=>no(new Error(`Chrome did not start: ${said}`)));});
    browser=await chromium.connectOverCDP(address);
  });
  after(async()=>{
    if(chrome.exitCode===null&&!chrome.signalCode) { const gone=new Promise(done=>chrome.on('close',done));chrome.kill();await gone; }
    fs.rmSync(profile,{recursive:true,force:true,maxRetries:20,retryDelay:100});
  });

  test('the whole loop: push, switch, keep, less, note, wait, second push, blind, use, clean',async t=>{
    const dir=folder(t);fs.rmSync(path.join(dir,'takes.js'));
    const added=await cli(dir,['add','web']);
    assert.equal(added.code,0);assert.match(added.out,/takes\.dials/);
    const {url}=await serve(t,dir), p=await open(t,url);
    await until(()=>live(dir).dials.tint,'the game reports its dials');
    assert.deepEqual(live(dir).dials.hitstop_ms,{type:'number',original:0,min:0,max:250});
    assert.equal(live(dir).moment,true);
    const before=await feel(p);
    await p.evaluate(()=>{window.same=true;});
    assert.match(await push(dir,ROUND),/is live in the game/);
    assert.equal(await text(p,'.nm'),'2 versions to try');
    assert.deepEqual(await feel(p),before,'nothing changes until they switch');
    await press(p,']');
    assert.deepEqual([(await feel(p)).hitstop_ms,await text(p,'.nm')],[110,'Heavy']);
    assert.deepEqual(await p.evaluate(()=>[player.speed,enemy.speed,player.material.color.hex]),[3,3,'00ff00']);
    await press(p,'\\');assert.equal(await p.evaluate(()=>takes.busy&&paused),true);
    await press(p,'1');assert.match(await text(p,'.help'),/Kept from Heavy\. The word for this is hitstop\./);
    await press(p,'ArrowLeft',']');
    assert.deepEqual([(await feel(p)).hitstop_ms,(await feel(p)).shake_px],[77,3]);
    await press(p,'Backspace');assert.deepEqual(await p.evaluate(()=>[restarts,takes.busy]),[1,false]);
    await press(p,'\\','Enter');await p.keyboard.type('less shake [but] love the freeze \\o/');await press(p,'Enter');
    assert.equal(await p.evaluate(()=>takes.busy),false);
    const heard=await cli(dir,['wait','--timeout','5']);
    assert.equal(heard.code,0,heard.out);
    assert.match(heard.out,/They kept Freeze on hit \(hitstop\) from Heavy, a bit less/);
    assert.match(heard.out,/less shake \[but\] love the freeze \\\\o\//);
    await shows(p,'.stat','Working');
    const had=await feel(p);
    await push(dir,{ask:'Less shake',parts:ROUND.parts,takes:[{id:'soft',name:'Soft',set:{shake_px:1}},{id:'none',name:'Still',set:{shake_px:0}}]});
    assert.equal(await text(p,'.nm'),'2 versions to try');
    assert.deepEqual(await feel(p),had);
    assert.equal(await p.evaluate(()=>window.same),true,'no reload');
    await press(p,']');assert.deepEqual([(await feel(p)).shake_px,(await feel(p)).hitstop_ms],[1,77]);
    await play(p,2300);await press(p,']');await play(p,2300);
    await press(p,'\\');await p.click('#takes-overlay [data-act=blind]');
    assert.match(await text(p,'.nm'),/^Mystery 1 of \d$/);
    assert.equal(await p.locator('#takes-overlay').evaluate(h=>/Soft|Still/.test(h.shadowRoot.querySelector('#p').textContent)),false,'names are hidden');
    for(let i=0;i<4&&!(await feel(p)).hitstop_ms;i++) await press(p,']');   // anything but the original
    await press(p,'\\','Enter');assert.match(await text(p,'.now'),/^You picked /);
    await shot(p,'4-blind-picked.png');
    await press(p,'Enter');await shows(p,'.now','Your agent is building this in');
    const used=await cli(dir,['wait','--timeout','5']);
    assert.match(used.out,/They answered blind/);assert.match(used.out,/hitstop_ms 77 \(unchanged this round, originally 0\)/);
    await p.close();
    await until(()=>live(dir).at===0,'a closed page says goodbye');
    const cleaned=await cli(dir,['clean']);
    assert.equal(fs.existsSync(path.join(dir,'.takes')),false,cleaned.out);
    assert.match(cleaned.out,/takes\.js/);assert.match(cleaned.out,/game\.js:1/);
  });

  test('the relay dies with an answer queued: a reload keeps it and it arrives exactly once',async t=>{
    const dir=folder(t), first=await serve(t,dir), port=await plainServer(t,dir);
    const init=`addEventListener('DOMContentLoaded',()=>takes.config({relay:'${first.url}'}))`;
    const p=await open(t,`http://localhost:${port}/`,{init,errors:9});
    await push(dir,ROUND);await shows(p,'.nm','2 versions');
    await press(p,']');await first.stop();
    await shows(p,'.stat','Not connected');
    await press(p,'\\','2','Enter');await p.keyboard.type('saved for later');await press(p,'Enter');
    await press(p,'\\');assert.match(await text(p,'.warn'),/Not connected to your agent/);assert.match(await text(p,'.foot'),/Saved\./);
    await shot(p,'3-not-connected.png');
    await p.reload();
    assert.deepEqual(replies(dir),[]);
    // The first delivery is stored, but the page never hears about it.
    let lost=0;
    await p.route('**/takes/reply',async route=>{if(route.request().method()==='POST'&&!lost++) { await route.fetch();return route.abort(); } return route.continue();});
    await serve(t,dir,first.port);
    await until(()=>replies(dir).length,'the answer arrives',40000);
    await until(async()=>lost>=2,'it is sent again',40000);
    await sleep(1200);
    assert.deepEqual(replies(dir).map(r=>[r.seq,r.round,r.note,r.kept.join()]),[[1,'r1','saved for later','camera']]);
    assert.equal(lost,2);
    assert.equal((await feel(p)).shake_px,9,'and the place came back');
    assert.match((await cli(dir,['wait','--timeout','5'])).out,/saved for later/);
    await shows(p,'.stat','Working');
    assert.ok(p.errors.every(e=>/Failed to load resource|ERR_/.test(e)),p.errors.join('\n'));
  });

  test('a page reload and a hot reload keep the place',async t=>{
    const dir=folder(t), {url}=await serve(t,dir), p=await open(t,url);
    await until(()=>live(dir).dials.tint,'the game runs');await push(dir,ROUND);
    await press(p,']','\\','1','ArrowRight',']','Enter');await p.keyboard.type('half a thou');
    const had=await feel(p);assert.equal(had.hitstop_ms,154);
    await p.reload();await until(async()=>(await feel(p)).hitstop_ms===154,'the place comes back');
    assert.deepEqual(await feel(p),had);
    assert.equal(await text(p,'.stat'),'1 kept');
    await press(p,'\\');assert.equal(await p.locator('#takes-overlay .note').inputValue(),'half a thou');await press(p,'\\');
    await p.evaluate(async()=>{const old=feel;await import('./game.js?hot=1');window.stable=old===feel;await import('./takes.js?hot=1').then(m=>{window.one=m.takes===takes;});});
    assert.deepEqual(await p.evaluate(()=>[stable,one,document.querySelectorAll('#takes-overlay').length]),[true,true,1]);
    assert.deepEqual(await feel(p),had);
    await press(p,']');await sleep(600);assert.deepEqual([live(dir).take,live(dir).kept],['original',['freeze']]);
    assert.deepEqual(await p.evaluate(()=>[player.speed,enemy.speed,player.material.color.exact,player.mesh.position.x]),[5,8,true,2],'each object has its own original back');
    // The agent edits the code and pushes. The page starts over with the new round, on what they had.
    await press(p,'\\','Enter');await p.keyboard.type('more');await press(p,'Enter');await until(()=>replies(dir).length,'the answer');
    await cli(dir,['wait','--timeout','5']);
    await p.goto('about:blank');await until(()=>live(dir).at===0,'closed');
    await push(dir,{...ROUND,start:'snappy'});
    await p.goto(url);await until(async()=>(await feel(p)).hitstop_ms===154,'yours');
    assert.equal(live(dir).take==='yours'||await until(()=>live(dir).take==='yours','live says yours'),true);
    await press(p,']');assert.equal((await feel(p)).hitstop_ms,35,'the first switch goes to start');
  });

  test('hostile page: no body yet, important rules, transforms, an emptied body, fullscreen',async t=>{
    const css='<style>body *,div,button,input{display:none!important;color:red!important;background:lime!important;font:40px serif!important;opacity:0!important;visibility:hidden!important;pointer-events:none!important;transform:scale(2)!important}html{filter:blur(4px)}canvas,main{display:block!important}</style>';
    const early='<script type="module">import{takes}from"./takes.js";takes.config({dock:"tl"});</script>';
    const dir=folder(t,{'index.html':page(`<script type="module" async src="./takes.js"></script>${css}${early}`)}), {url}=await serve(t,dir), p=await open(t,url);
    await until(()=>live(dir).dials.tint,'the game runs');await push(dir,ROUND);
    const look=()=>p.locator('#takes-overlay').evaluate(h=>{const b=h.shadowRoot.querySelector('.box'),r=b.getBoundingClientRect(),c=getComputedStyle(b),x=h.getRootNode().elementFromPoint(r.x+60,r.y+10);return [Math.round(r.x),Math.round(r.y),Math.round(r.width),c.backgroundColor,c.color,c.visibility,getComputedStyle(h).opacity,x===h];});
    const want=[16,16,320,'rgb(20, 24, 26)','rgb(255, 255, 255)','visible','1',true];
    assert.deepEqual(await look(),want);
    await p.evaluate(()=>{document.body.innerHTML='';});
    assert.deepEqual(await look(),want);
    await p.evaluate(()=>{const c=document.createElement('canvas');document.body.append(c);window.full=c;});
    await p.locator('#takes-overlay [data-act=next]').click();assert.equal((await feel(p)).hitstop_ms,110);
    await p.evaluate(()=>{const d=document.createElement('main');d.append(full);document.body.append(d);window.wrap=d;return d.requestFullscreen();});await sleep(200);
    assert.equal((await look()).at(-1),true,'inside a fullscreen wrapper');
    await press(p,'\\','Enter');await p.keyboard.type('hi');assert.deepEqual([await p.locator('#takes-overlay .note').inputValue(),await p.evaluate(()=>document.fullscreenElement===wrap)],['hi',true]);await press(p,'ArrowUp');
    await p.evaluate(()=>document.exitFullscreen());await p.mouse.click(900,600);await p.evaluate(()=>full.requestFullscreen());await sleep(200);
    await press(p,']');assert.equal((await feel(p)).hitstop_ms,35,'a fullscreen canvas hears the keys');
    await press(p,'\\');await until(()=>p.evaluate(()=>!document.fullscreenElement),'the panel leaves a fullscreen canvas');
    await press(p,'ArrowDown');await p.keyboard.type('!');assert.equal(await p.locator('#takes-overlay .note').inputValue(),'hi!');await press(p,'Escape');
    await p.evaluate(()=>document.querySelector('#takes-overlay').remove());await sleep(100);
    assert.equal((await look()).at(-1),true,'and it comes back');
  });

  test('pointer lock: everything works by keyboard and the lock stays',async t=>{
    const dir=folder(t), {url}=await serve(t,dir), p=await open(t,url);
    await until(()=>live(dir).dials.tint,'the game runs');await push(dir,ROUND);
    await p.mouse.click(100,300);await p.evaluate(()=>document.querySelector('#game').requestPointerLock());
    const locked=()=>p.evaluate(()=>document.pointerLockElement?.id);
    await until(async()=>await locked()==='game','the lock');
    await press(p,']','\\','2','Enter');await p.keyboard.type('softer');await press(p,'Enter');
    await until(()=>replies(dir).length,'the answer');
    assert.deepEqual([await locked(),replies(dir)[0].note,replies(dir)[0].kept],['game','softer',['camera']]);
  });

  test('a page that listens to everything never hears the note, and no key sticks',async t=>{
    const types=['keydown','keyup','keypress','beforeinput','input','change','textInput','compositionstart','compositionupdate','compositionend','paste','click','mousedown','pointerdown'];
    const listen=`<script type="module">import{takes}from"./takes.js";window.log=[];for(const type of ${JSON.stringify(types)}) for(const at of [window,document]) for(const c of [true,false]) at.addEventListener(type,e=>{if(at===window&&c) log.push(type+':'+(e.code||e.data||''));},c);</script>`;
    const dir=folder(t,{'index.html':page('',`${listen}<input id="chat"><script type="module" src="./game.js"></script>`)}), {url}=await serve(t,dir), p=await open(t,url);
    await until(()=>live(dir).dials.tint,'the game runs');await push(dir,ROUND);
    const log=()=>p.evaluate(()=>log.splice(0));
    await p.keyboard.down('d');await press(p,']','\\');await p.keyboard.down('d');await p.keyboard.up('d');
    assert.deepEqual(await log(),['keydown:KeyD','keypress:KeyD','keyup:KeyD'],'a held key is released');
    await press(p,'Enter');await p.keyboard.type('secret d');await p.keyboard.insertText('é');await press(p,'Control+a','ArrowUp','a','ArrowDown');
    await p.evaluate(()=>document.querySelector('#takes-overlay').shadowRoot.activeElement.dispatchEvent(new ClipboardEvent('paste',{bubbles:true,composed:true})));
    await p.locator('#takes-overlay .note').click();await press(p,'Escape');
    assert.deepEqual(await log(),[]);
    await p.locator('#takes-overlay [data-act=prev]').click();assert.deepEqual(await log(),[],'nor a click on the pill');
    await p.click('#chat');await p.keyboard.type('a]b\\');assert.equal(await p.inputValue('#chat'),'a]b\\','other text fields keep their keys');
    assert.equal(await p.evaluate(()=>takes.busy),false);
  });

  test('other keyboards, a changed key and a gamepad',async t=>{
    const init=()=>{window.pad={axes:[0,0],buttons:Array.from({length:16},()=>({pressed:false}))};navigator.getGamepads=()=>[pad];};
    const dir=folder(t), {url}=await serve(t,dir), p=await open(t,url,{init});
    await until(()=>live(dir).dials.tint,'the game runs');await push(dir,ROUND);
    const cdp=await p.context().newCDPSession(p), nm=()=>text(p,'.nm');
    const key=async(code,key,vk,modifiers=0)=>{for(const type of ['keyDown','keyUp']) await cdp.send('Input.dispatchKeyEvent',{type,code,key,windowsVirtualKeyCode:vk,modifiers,...type==='keyDown'&&{text:key}});};
    await key('BracketRight','+',187);assert.equal(await nm(),'Heavy','the key where ] sits');
    await key('Digit9',']',57,3);assert.equal(await nm(),'Snappy','AltGr+9 prints ]');
    await press(p,'Control+]');assert.equal(await nm(),'Snappy','other combinations are left alone');
    await p.evaluate(()=>takes.config({keys:{next:'KeyP'}}));await press(p,']');assert.equal(await nm(),'Snappy');await press(p,'p');assert.equal(await nm(),'Original');
    const tap=async(...all)=>{for(const on of [true,false]) for(const i of all) { await p.evaluate(([i,on])=>{pad.buttons[i].pressed=on;},[i,on]);await p.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)))); }};
    await tap(15);assert.equal(await nm(),'Original','the d-pad alone is the game\'s');
    await tap(8,15);assert.equal(await nm(),'Heavy');
    await tap(8,13);assert.equal(await p.evaluate(()=>takes.busy),true);
    await tap(0);await tap(14);assert.equal((await feel(p)).hitstop_ms,77,'A keeps, left lessens');
    await tap(1);assert.equal(await p.evaluate(()=>takes.busy),false,'B closes');
    const hold=async(on,...all)=>{await p.evaluate(([on,all])=>{for(const i of all) pad.buttons[i].pressed=on;},[on,all]);await sleep(120);return p.evaluate(()=>[takes.busy,!!document.querySelector('#takes-overlay').shadowRoot.querySelector('.panel')]);};
    await tap(8,13);assert.deepEqual(await hold(true,0,1),[true,false],'closed, with A and B still down');
    assert.deepEqual(await hold(false,1),[true,false]);assert.deepEqual(await hold(false,0),[false,false],'the game gets the next press');
  });

  test('a bound property: a power-up before the first switch, and a restart that resets it',async t=>{
    const dir=folder(t,{'game.js':GAME+'\ntakes.moment(()=>{player.speed=5;return sleep().then(()=>{player.speed=5;});});const sleep=()=>new Promise(done=>setTimeout(done,150));'}), {url}=await serve(t,dir), p=await open(t,url);
    const speed=()=>p.evaluate(()=>[player.speed,feel.speed]);
    await until(()=>live(dir).dials.tint,'the game runs');await push(dir,ROUND);
    await p.evaluate(()=>{player.speed=12;});await press(p,']');assert.deepEqual(await speed(),[3,3]);
    await press(p,'Backspace');assert.deepEqual(await speed(),[3,3],'after the restart');await sleep(400);assert.deepEqual(await speed(),[3,3],'and after its slow half');
    await press(p,']');assert.deepEqual([...await speed(),await p.evaluate(()=>enemy.speed)],[5,5,8],'what the restart set is the original now');
    await p.evaluate(()=>{player.speed=12;});await press(p,'[');assert.deepEqual(await speed(),[3,3]);await press(p,']');assert.deepEqual(await speed(),[12,12],'going back keeps a power-up');
    await p.evaluate(()=>{player.speed=14;});await press(p,'\\');await p.click('#takes-overlay [data-act=use]');
    await until(()=>replies(dir).length,'the answer');assert.deepEqual([replies(dir)[0].values.speed,replies(dir)[0].originals.speed],[14,14],'what the game was really using');
    await press(p,'\\');await press(p,']',']');assert.deepEqual(await speed(),[3,3]);
    assert.deepEqual(await p.evaluate(()=>{takes.config({enabled:false});return [player.speed,enemy.speed];}),[14,8],'switched off');
  });

  test('what the game changes itself: during a blind test, past the limits, and a replaced weapon',async t=>{
    const more='\nwindow.lives={n:3};takes.bind("lives",lives,"n",{min:0,max:3});player.weapon={power:10};takes.bind("power",player,"weapon.power",{min:0,max:50});takes.moment(null);';
    const dir=folder(t,{'game.js':GAME+more}), {url}=await serve(t,dir), p=await open(t,url), power=()=>p.evaluate(()=>player.weapon.power);
    const parts=[...ROUND.parts,{id:'hit',name:'Hit',dials:['power']},{id:'life',name:'Life',dials:['lives']}], takes=[{id:'a',name:'Strong',set:{power:20}},{id:'b',name:'Weak',set:{power:4}}];
    await until(()=>live(dir).dials.power,'the game runs');await push(dir,{parts,takes});
    await press(p,']');assert.equal(await power(),20);await play(p,2200);await press(p,']');await play(p,2200);
    await press(p,'\\');await p.click('#takes-overlay [data-act=blind]');
    await p.evaluate(()=>{lives.n=1;});for(let i=0;i<4;i++) { await press(p,']');assert.equal(await p.evaluate(()=>lives.n),1,'the round never moved it'); }
    await press(p,'\\');await p.click('#takes-overlay [data-act=stopblind]');await press(p,'\\');assert.equal(await p.evaluate(()=>lives.n),1);
    assert.equal(await power(),4);await p.evaluate(()=>{window.old=player.weapon;player.weapon={power:30};});
    await until(async()=>await power()===4,'the take goes on the new weapon');assert.equal(await p.evaluate(()=>old.power),10,'the old one is as it was');
    await press(p,']');assert.equal(await power(),30);await p.evaluate(()=>{player.weapon=null;});await press(p,']');await p.evaluate(()=>{player.weapon=old;});
    await until(async()=>await power()===20,'and back');await press(p,']');assert.equal(await power(),4);
    await p.evaluate(()=>{lives.n=9;takes.bind('lives',lives,'n',{min:0,max:3});});await press(p,'\\','Enter','Enter');await until(()=>replies(dir).length,'the answer');
    const {values,originals}=replies(dir)[0];assert.deepEqual([values.lives,originals.lives,values.power,originals.power],[9,9,4,10]);
    const said=await push(dir,{parts,takes:[takes[0]]});assert.match(said,/Starting from what they had: power 4\./);assert.doesNotMatch(said,/lives/);
  });

  // One dial with a slow and a fast take. The object is on the page as thing.
  const one=async(t,make,{dial='speed',limits='{min:0,max:20}',slow=3,fast=8}={})=>{
    const dir=folder(t,{'game.js':`import { takes } from './takes.js';window.takes=takes;const limits=${limits};\n${make}`}), {url}=await serve(t,dir), p=await open(t,url);
    await until(()=>live(dir).dials[dial],'the game runs');
    const round={parts:[{id:'p',name:'Pace',dials:[dial]}],takes:[{id:'slow',name:'Slow',set:{[dial]:slow}},{id:'fast',name:'Fast',set:{[dial]:fast}}]};
    await push(dir,round);
    const answer=async(n=replies(dir).length+1)=>{await until(()=>replies(dir).length===n,`answer ${n}`);const r=replies(dir)[n-1];return [r.values[dial],r.originals[dial]];};
    return {dir,p,round,answer,warned:()=>p.info.filter(m=>/Takes:.*writes/.test(m))};
  };

  test('a pause hook that stops a bound time scale',async t=>{
    const make="window.thing={scale:1};takes.bind('time_scale',thing,'scale',limits);let saved;window.hook=on=>{if(on) { saved=thing.scale;thing.scale=0; } else thing.scale=saved;};takes.pause(on=>hook(on));";
    const {dir,p,round,answer,warned}=await one(t,make,{dial:'time_scale',limits:'{min:0,max:3}',slow:0.5,fast:1.5}), scale=()=>p.evaluate(()=>thing.scale), use='#takes-overlay [data-act=use]';
    // No take has moved it.
    await press(p,'\\');assert.equal(await scale(),0);await play(p,300);await press(p,'Enter');await p.keyboard.type('slower');await press(p,'Enter');
    assert.deepEqual(await answer(1),[1,1]);assert.equal(await scale(),1);
    assert.doesNotMatch(await push(dir,round),/time_scale/);
    // A take has, and then the original is chosen behind the pause.
    await press(p,']',']');assert.equal(await scale(),1.5);await press(p,'\\');await play(p,300);assert.equal(await scale(),0);
    await p.click(use);assert.deepEqual(await answer(2),[1.5,1]);assert.equal(await scale(),0);await press(p,'\\');assert.equal(await scale(),1.5);
    await press(p,'\\',']');await play(p,200);assert.equal(await scale(),0,'the game stays paused');await press(p,'\\');assert.equal(await scale(),1,'the original');
    // The other way round, and answered before it resumes.
    await press(p,'\\',']');await play(p,200);assert.equal(await scale(),0);await p.click(use);assert.deepEqual(await answer(3),[0.5,1]);await press(p,'\\');assert.equal(await scale(),0.5);
    // A hook that always goes back to 1.
    await p.evaluate(()=>{hook=on=>{thing.scale=on?0:1;};});await press(p,'\\');await play(p,200);await press(p,'\\');assert.equal(await scale(),0.5);await play(p,200);
    assert.deepEqual(warned(),[],'the hook is no fault of the game');
    await press(p,'\\');assert.equal(await p.evaluate(()=>{takes.config({enabled:false});return thing.scale;}),1,'switched off in the panel');
  });

  test('a game that writes a property while a version is on it',async t=>{
    const {p,answer,warned}=await one(t,"window.thing={speed:5};takes.bind('speed',thing,'speed',limits);"), speed=()=>p.evaluate(()=>thing.speed), use='#takes-overlay [data-act=use]';
    await press(p,']',']');assert.equal(await speed(),8);
    await p.evaluate(()=>{thing.speed=5;});await until(async()=>await speed()===8,'a respawn gets the version again');
    await p.evaluate(()=>{thing.speed+=7;});await play(p,300);assert.equal(await speed(),15,'a boost is left alone');
    await press(p,'\\');await p.click(use);assert.deepEqual(await answer(1),[15,5],'and reported as it is');await press(p,'\\');
    await p.evaluate(()=>{thing.speed-=7;});await play(p,200);await press(p,'\\');await p.click(use);assert.deepEqual(await answer(2),[8,5]);await press(p,'\\');
    await p.evaluate(()=>{thing.speed+=7;});await play(p,200);await press(p,']');assert.equal(await speed(),5,'the original');
    await until(()=>warned().length,'the warning');assert.equal(warned().length,1);assert.match(warned()[0],/speed.*dial the game reads/);
  });

  test('two objects share one settings object, one is dropped and a new one binds during a take',async t=>{
    const make="window.shared={speed:5};window.make=()=>{const o={config:shared};takes.bind('speed',o,'config.speed',limits);return o;};window.all=[make(),make()];", {p,answer}=await one(t,make), speed=()=>p.evaluate(()=>shared.speed);
    const collect=()=>p.evaluate(async()=>{for(let i=0;i<3;i++) { gc();await new Promise(done=>setTimeout(done,30)); }});
    await press(p,']',']');assert.equal(await speed(),8);
    await p.evaluate(()=>{all.shift();});await collect();await play(p,200);await p.evaluate(()=>{all.push(make());});await play(p,200);
    assert.equal(await speed(),8);await press(p,'\\');await p.click('#takes-overlay [data-act=use]');assert.deepEqual(await answer(1),[8,5]);await press(p,'\\',']');assert.equal(await speed(),5);
    // A boost that runs while another one joins is no original either.
    await press(p,'[');assert.equal(await speed(),8);await p.evaluate(()=>{shared.speed=15;});await play(p,200);await p.evaluate(()=>{all.push(make());});await play(p,200);assert.equal(await speed(),15);await press(p,']');assert.equal(await speed(),5);
    // All of them gone: it goes back at once, and whoever comes next finds the true original.
    await press(p,']');assert.equal(await speed(),3);await p.evaluate(()=>{all.length=0;});await collect();await until(async()=>await speed()===5,'the settings go back with their last object');
    await p.evaluate(()=>{all.push(make());});assert.equal(await speed(),3);
    // One of them moves on to settings of its own.
    await p.evaluate(()=>{all.push(make());window.own={speed:6};all[0].config=own;});await until(()=>p.evaluate(()=>own.speed===3&&shared.speed===3),'both play the take');
    await press(p,'[','[');assert.deepEqual(await p.evaluate(()=>[shared.speed,own.speed]),[8,8]);await press(p,']');assert.deepEqual(await p.evaluate(()=>[shared.speed,own.speed]),[5,6]);
  });

  test('an object that binds first and gets its value just afterwards',async t=>{
    const make="class Enemy { constructor() { this.speed=5;takes.bind('speed',this,'speed',limits); } }\nclass Bare { constructor() { takes.bind('speed',this,'speed',limits); } }\nwindow.Fast=class extends Bare { speed=11; };window.spawn=v=>{const e=new Enemy();e.speed=v;return e;};window.first=spawn(5);";
    const {p,warned}=await one(t,make), read=()=>p.evaluate(()=>[first.speed,a.speed,b.speed]);
    await press(p,']',']');await p.evaluate(()=>{window.a=spawn(9);window.b=new Fast();});
    await until(async()=>String(await read())==='8,8,8','they play the version');
    await press(p,']');assert.deepEqual(await read(),[5,9,11]);await press(p,']');assert.deepEqual(await read(),[3,3,3]);assert.deepEqual(warned(),[]);
    // Without a version on it there is nothing to write.
    await press(p,'[');await p.evaluate(()=>{window.a=spawn(12);window.b=new Fast();});await play(p,200);assert.deepEqual(await read(),[5,12,11]);await press(p,'[');assert.deepEqual(await read(),[8,8,8]);await press(p,']');assert.deepEqual(await read(),[5,12,11]);
  });

  test('an object on the path that is null for a moment and returns',async t=>{
    const {p,answer}=await one(t,"window.thing={gun:{speed:5}};takes.bind('speed',thing,'gun.speed',limits);"), both=()=>p.evaluate(()=>[thing.gun?.speed,gun.speed]);
    await press(p,']',']');await p.evaluate(()=>{window.gun=thing.gun;thing.gun=null;});await play(p,200);await p.evaluate(()=>{thing.gun=gun;});await play(p,200);assert.deepEqual(await both(),[8,8]);
    await p.evaluate(()=>{thing.gun=null;});await press(p,']');await play(p,200);await p.evaluate(()=>{thing.gun=gun;});await play(p,200);assert.deepEqual(await both(),[5,5]);
    await p.evaluate(()=>{thing.gun=null;});await press(p,']');await play(p,200);await p.evaluate(()=>{thing.gun=gun;});await until(async()=>(await both())[0]===3,'the version is on it again');
    await p.evaluate(()=>{thing.gun=null;});await play(p,200);await p.evaluate(()=>{thing.gun={speed:7};});await until(async()=>String(await both())==='3,5','another one takes over and the first goes back');
    await press(p,'\\');await p.click('#takes-overlay [data-act=use]');assert.deepEqual(await answer(1),[3,7]);await press(p,'\\','[');assert.deepEqual(await both(),[7,5]);
  });

  test('a note survives closing and a new round, and is never sent twice',async t=>{
    const dir=folder(t), {url}=await serve(t,dir), p=await open(t,url), note=p.locator('#takes-overlay .note');
    await until(()=>live(dir).dials.tint,'the game runs');await push(dir,ROUND);
    await press(p,']','\\','Enter');await p.keyboard.type('less shake');await press(p,'Escape');if(await p.evaluate(()=>takes.busy)) await press(p,'\\');
    await push(dir,{...ROUND,ask:'Second'});await press(p,'\\');assert.equal(await note.inputValue(),'less shake');await press(p,'\\',']','\\');
    await p.click('#takes-overlay [data-act=use]');await until(()=>replies(dir).length===1,'the answer');assert.deepEqual([replies(dir)[0].action,replies(dir)[0].note],['use','less shake']);
    await push(dir,{...ROUND,ask:'Third'});if(await p.evaluate(()=>takes.busy)) await press(p,'\\');
    await press(p,'\\');assert.equal(await note.inputValue(),'');await press(p,'\\',']','\\');await p.click('#takes-overlay [data-act=use]');
    await until(()=>replies(dir).length===2,'the second');assert.deepEqual([replies(dir)[1].round,replies(dir)[1].note],['r3','']);
    await p.reload();await until(()=>p.evaluate(()=>!!window.takes),'a new page');await press(p,'\\');assert.equal(await note.inputValue(),'');
  });

  test('a reload into a round that does not fit keeps the one they were on',async t=>{
    const dir=folder(t), {url}=await serve(t,dir), p=await open(t,url), write=round=>fs.writeFileSync(box(dir,'round.json'),JSON.stringify({version:1,...ROUND,...round}));
    await until(()=>live(dir).dials.tint,'the game runs');await push(dir,ROUND);await press(p,']','\\','1','ArrowLeft',']','\\');
    const mine={hitstop_ms:77,shake_px:3,trail:true}, now=async()=>{const f=await feel(p);return {hitstop_ms:f.hitstop_ms,shake_px:f.shake_px,trail:f.trail};};assert.deepEqual(await now(),mine);
    write({id:'r7',restart:true,parts:[...ROUND.parts,{id:'wind',name:'Wind',dials:['wind']}],takes:[{id:'gust',name:'Gust',set:{wind:2}}]});
    await until(()=>live(dir).needs_restart==='r7','it waits for new code');
    // The new code still lacks the dial.
    await p.reload();await until(async()=>(await now()).hitstop_ms===77,'the round before it');assert.deepEqual(await now(),mine);
    await until(()=>live(dir).error?.round==='r7','the reason');assert.equal(live(dir).round,'r1');assert.deepEqual(await now(),mine);
    await press(p,'\\');assert.match(await text(p,'.warn'),/You are still on what you had/);await press(p,'\\');
    await p.reload();await until(async()=>(await now()).hitstop_ms===77,'and after another reload');
    await p.evaluate(()=>takes.dials({wind:{value:1,min:0,max:3}}));await until(()=>live(dir).round==='r7','the dial came after all');assert.deepEqual(await now(),mine,'nothing changes until they switch');
    await press(p,']');assert.equal((await feel(p)).wind,2);
    // With nothing saved the card does not claim more than it knows.
    write({id:'r8',takes:[{id:'x',name:'X',set:{hitstop_ms:400}}]});await p.evaluate(()=>{takes.config({enabled:false});sessionStorage.clear();takes.config({enabled:true});});
    await until(()=>live(dir).error?.round==='r8','refused');await press(p,'\\');assert.match(await text(p,'.warn'),/did not fit/);assert.doesNotMatch(await text(p,'.warn'),/what you had/);
  });

  test('a strict Content-Security-Policy, and a browser without the new parts',async t=>{
    const html=policy=>`<!doctype html><title>Strict</title>${policy?`<meta http-equiv="Content-Security-Policy" content="${policy}">`:''}<link rel="icon" href="data:,"><canvas id="game"></canvas><script type="module" src="./game.js"></script>`;
    const dir=folder(t,{'index.html':html("default-src 'self'; img-src 'self' data:"),'trusted.html':html("default-src 'self'; img-src 'self' data:; require-trusted-types-for 'script'"),'old.html':html('')}), {url}=await serve(t,dir);
    const old=()=>{delete window.trustedTypes;window.CSSStyleSheet=function() { throw new TypeError('Illegal constructor'); };};
    const pages=await Promise.all([open(t,url),open(t,`${url}/trusted.html`),open(t,`${url}/old.html`,{init:old})]);
    await until(()=>live(dir).dials.tint,'the game runs');await push(dir,ROUND);
    for(const p of pages) {
      await shows(p,'.nm','versions to try');await press(p,']','\\');
      const look=await p.locator('#takes-overlay .panel').evaluate(e=>{const s=getComputedStyle(e);return [s.position,s.backgroundColor,s.width,e.getBoundingClientRect().top];});
      assert.deepEqual(look,['fixed','rgb(20, 24, 26)','360px',16]);assert.equal(await text(p,'.now b'),'Heavy');assert.equal((await feel(p)).hitstop_ms,110);
    }
  });

  test('leaving twice before the dials exist keeps the place',async t=>{
    const wait='window.go=()=>import("./real.js");if(!window.menu) await go();\n', dir=folder(t,{'game.js':wait,'real.js':GAME}), {url}=await serve(t,dir);
    const p=await open(t,url,{init:'window.menu=!!localStorage.menu'});
    await until(()=>live(dir).dials.tint,'the game runs');await push(dir,ROUND);await press(p,']','\\','1','ArrowLeft',']','\\');
    await p.evaluate(()=>{localStorage.menu=1;});
    for(const ms of [0,600,4500]) { await p.reload();await sleep(ms); }   // at once, at a menu, and after the round was refused for its dials
    await p.reload();await p.evaluate(()=>go());
    await until(async()=>(await feel(p)).hitstop_ms===77,'the place');assert.equal((await feel(p)).shake_px,3);
  });

  test('seconds count play: not a hidden page, not an empty chair',async t=>{
    const init=()=>{window.later=0;window.away=false;const now=performance.now.bind(performance);performance.now=()=>now()+later;Object.defineProperty(document,'hidden',{get:()=>away});};
    const dir=folder(t), {url}=await serve(t,dir), p=await open(t,url,{init});
    await until(()=>live(dir).dials.tint,'the game runs');await push(dir,ROUND);
    await press(p,']');await p.evaluate(()=>{away=true;});await sleep(2500);
    await p.evaluate(()=>{away=false;later+=21000;});await sleep(2500);
    await press(p,'\\');await p.click('#takes-overlay [data-act=use]');await until(()=>replies(dir).length,'the answer');
    assert.ok((replies(dir)[0].seconds.heavy??0)<=2,`${replies(dir)[0].seconds.heavy} s on Heavy`);
    // The parts Heavy leaves alone say so, and those it changes give their values.
    assert.match(await text(p,'.list'),/hitstop\s+110 ms/);
    await press(p,'\\',']');await play(p,1700);await press(p,'\\');await p.click('#takes-overlay [data-act=use]');await until(()=>replies(dir).length===2,'the second');
    assert.ok(replies(dir)[1].seconds.snappy>=1,'and playing does count');
    await press(p,'\\');await push(dir,{parts:ROUND.parts,takes:[{id:'only',name:'Only',set:{shake_px:4}}],base:null});
    await press(p,']','\\');await p.click('#takes-overlay [data-act=use]');assert.match(await text(p,'.list'),/hitstop\s+as it was\s+[^]*4 px\s+[^]*Body\s+as it was/);
  });

  test('a held Enter sends once and never reaches the game, and F5 stays with the browser',async t=>{
    const dir=folder(t), {url}=await serve(t,dir), p=await open(t,url);
    await until(()=>live(dir).dials.tint,'the game runs');await push(dir,ROUND);
    await p.evaluate(()=>{window.log=[];for(const type of ['keydown','keyup']) document.addEventListener(type,e=>log.push(type+e.code));});
    const held=async n=>{for(let i=0;i<n;i++) await p.keyboard.down('Enter');await sleep(150);};
    await press(p,']','\\');await p.evaluate(()=>{log.length=0;});
    const stopped=code=>p.evaluate(code=>!document.querySelector('#takes-overlay').shadowRoot.activeElement.dispatchEvent(new KeyboardEvent('keydown',{code,key:code,bubbles:true,composed:true,cancelable:true})),code);
    assert.deepEqual([await stopped('F5'),await stopped('KeyQ')],[false,true]);
    await held(5);assert.equal(await p.evaluate(()=>takes.busy),true,'from a part to the note and no further');await p.keyboard.up('Enter');
    assert.equal(await stopped('F5'),false);
    await p.keyboard.type('once');await held(5);await p.keyboard.up('Enter');
    await until(()=>replies(dir).length,'the answer');await sleep(400);
    assert.deepEqual([replies(dir).map(r=>r.note),await p.evaluate(()=>[takes.busy,log])],[['once'],[false,[]]]);
    await p.evaluate(()=>takes.config({keys:{panel:'F2'}}));await press(p,'F2');assert.equal(await stopped('F2'),true,'unless it is one of our keys');
    await press(p,'\\');
  });

  test('an answer the relay refuses is kept to copy, and the next one passes',async t=>{
    const dir=folder(t), {url}=await serve(t,dir), p=await open(t,url,{errors:9});
    await until(()=>live(dir).dials.tint,'the game runs');await push(dir,ROUND);
    let bad=1;await p.route('**/takes/reply',r=>bad-->0?r.fulfill({status:400,headers:{'Takes-Relay':'x'},json:{error:'Missing or invalid: mix.'}}):r.continue());
    await p.evaluate(()=>{navigator.clipboard.writeText=async text=>{window.copied=text;};});
    const say=async words=>{await press(p,'\\');await p.locator('#takes-overlay .note').fill(words);await press(p,'Enter');};
    await press(p,']');await say('lost?');
    await shows(p,'.nm','Not sent');await p.reload();await shows(p,'.stat','Not sent');
    await p.evaluate(()=>{navigator.clipboard.writeText=async text=>{window.copied=text;};});
    await press(p,'\\');assert.match(await text(p,'.warn'),/Not sent\. Missing or invalid: mix\. Copy it/);assert.equal(await p.locator('#takes-overlay .foot').count(),0,'nothing says Sent');
    await p.click('#takes-overlay [data-act=unsent]');await shows(p,'[data-act=unsent]','Copied');
    assert.equal(await p.evaluate(()=>JSON.parse(copied).note),'lost?');await press(p,'\\');
    await say('second');await until(()=>replies(dir).length,'the next answer');assert.deepEqual(replies(dir).map(r=>r.note),['second']);
    await press(p,'\\');await until(async()=>!await p.locator('#takes-overlay .warn').count(),'a copied answer is done with');await press(p,'\\');
    bad=1;await press(p,'\\');await p.click('#takes-overlay [data-act=use]');await shows(p,'.now b','Not sent.');assert.equal(await p.locator('#takes-overlay .warn').count(),0);
  });

  test('a page on a .localhost name, with the plain script tags from connect.txt',async t=>{
    const connect=fs.readFileSync(path.join(ROOT,'skills/takes/web/connect.txt'),'utf8'), tag=/<script type="module" src="takes\.js"><\/script>/.exec(connect)[0];
    assert.match(connect,/add defer to the game's own <script src>/);
    const classic=GAME.replace(/^import.*\n/,'').replace(/^window\.takes=takes;$/m,'')+'\nvar classic=this===window;';
    const dir=folder(t,{'index.html':page('',`${tag}<script defer src="game.js"></script>`),'game.js':classic}), relay=await serve(t,dir), port=await plainServer(t,dir);
    const p=await open(t,`http://arena.localhost:${port}/`,{init:`addEventListener('DOMContentLoaded',()=>takes.config({relay:'${relay.url}'}))`});
    await until(()=>live(dir).dials.tint,'the relay answers this origin');
    await push(dir,ROUND);await press(p,']');assert.deepEqual([(await feel(p)).hitstop_ms,await p.evaluate(()=>classic)],[110,true]);
    await p.goto(relay.url.replace('127.0.0.1','arena.localhost'));await shows(p,'.nm','2 versions to try');   // the relay serves the page under that name too
  });

  test('a round that lands while a note is half typed',async t=>{
    const dir=folder(t), {url}=await serve(t,dir), p=await open(t,url);
    await until(()=>live(dir).dials.tint,'the game runs');await push(dir,ROUND);
    await press(p,']','\\','Enter');await p.keyboard.type('less shke');await press(p,'ArrowLeft','ArrowLeft');
    const cdp=await p.context().newCDPSession(p), note=p.locator('#takes-overlay .note');
    await push(dir,{...ROUND,ask:'Second'});await p.keyboard.type('a');
    assert.deepEqual([await note.inputValue(),await p.evaluate(()=>takes.busy),await text(p,'.now b')],['less shake',true,'As you left it']);
    // The same in the middle of a composed character. The redraw waits for its end.
    await press(p,'End');await cdp.send('Input.imeSetComposition',{text:'あ',selectionStart:1,selectionEnd:1});
    await push(dir,{...ROUND,ask:'Third'});assert.match(await text(p,'.ask'),/Second/);
    await cdp.send('Input.insertText',{text:'亜'});await shows(p,'.ask','Third');await p.keyboard.type('!');
    assert.equal(await note.inputValue(),'less shake亜!');
    await press(p,'Enter');await until(()=>replies(dir).length,'the answer');assert.deepEqual([replies(dir)[0].round,replies(dir)[0].note],['r3','less shake亜!']);
  });

  test('a round that needs new code: a card, a reload and their own mix',async t=>{
    const dir=folder(t), {url}=await serve(t,dir), p=await open(t,url);
    await until(()=>live(dir).dials.tint,'the game runs');await push(dir,ROUND);
    await press(p,']','\\','1','ArrowLeft','Enter');await p.keyboard.type('let it sway');await press(p,'Enter');
    assert.equal((await cli(dir,['wait','--timeout','5'])).code,0);
    await p.evaluate(()=>{window.old=true;});
    const sway={ask:'let it sway',parts:[...ROUND.parts,{id:'sway',name:'Sway',dials:['sway_deg']}],takes:[{id:'tilt',name:'Tilt',set:{sway_deg:6}}]};
    fs.appendFileSync(path.join(dir,'game.js'),"\ntakes.dials({sway_deg:{value:0,min:0,max:20}});");
    assert.match((await cli(dir,['push','-'],JSON.stringify(sway))).out,/--restart/);
    assert.match(await push(dir,sway,'--restart'),/The game has it and is waiting for a reload/);
    assert.deepEqual([await text(p,'.nm'),await text(p,'.more p')],['New versions are ready','They need a reload. You come back to your own mix.']);
    await shot(p,'5-needs-a-reload.png');
    assert.deepEqual([live(dir).round,live(dir).needs_restart,live(dir).error],['r1','r2',null]);
    await press(p,'[','[');assert.deepEqual([(await feel(p)).shake_px,(await feel(p)).hitstop_ms],[3,77],'the current round goes on');
    await press(p,'\\');assert.match(await text(p,'.warn'),/New versions are ready\. They need a reload/);await shot(p,'6-reload-in-the-panel.png');
    await press(p,'Enter');await p.keyboard.type('wait, one more thing');await press(p,'Enter');
    await until(()=>replies(dir).length===2,'the current round can still be answered');assert.equal(replies(dir)[1].round,'r1');
    assert.equal(await p.evaluate(()=>window.old),true);await shows(p,'.stat','reload');
    await press(p,']');await until(()=>live(dir).round==='r2','the new code has the dial');
    await until(()=>p.evaluate(()=>window.old===undefined),'a new page');
    assert.deepEqual([live(dir).needs_restart,live(dir).take,(await feel(p)).hitstop_ms,(await feel(p)).sway_deg],[null,'yours',77,0]);
    await press(p,']');assert.deepEqual([(await feel(p)).sway_deg,(await feel(p)).hitstop_ms],[6,77]);
    // Code that still lacks the dial after a reload is an ordinary refusal, so the agent hears of it.
    await push(dir,{...sway,parts:[{id:'roll',name:'Roll',dials:['roll_deg']}],takes:[{id:'roll',name:'Roll',set:{roll_deg:6}}]},'--restart');
    await press(p,'\\');await p.click('#takes-overlay [data-act=reload]');
    await until(()=>live(dir).error?.round==='r3','the reason');assert.match(live(dir).error.reason,/not registered roll_deg/);assert.equal(live(dir).needs_restart,null);
  });

  test('a clipped start: no round yet, a problem in words, late dials and a refusal',async t=>{
    const dir=folder(t), {url}=await serve(t,dir), p=await open(t,url);
    await shows(p,'.stat','ask for changes');
    await press(p,']');assert.equal(await text(p,'.nm'),'Nothing to switch yet');
    await press(p,'\\');assert.match(await text(p,'.now'),/What feels wrong\?/);await press(p,'Enter');
    assert.equal(await p.evaluate(()=>takes.busy),true,'an empty note is not sent');
    await p.keyboard.type('hits feel weak');await press(p,'Enter');
    assert.match((await cli(dir,['wait','--timeout','5'])).out,/They described a problem from inside the game: "hits feel weak"/);
    await push(dir,ROUND);await press(p,']');
    const write=round=>fs.writeFileSync(box(dir,'round.json'),JSON.stringify({version:1,...ROUND,...round}));
    write({id:'r7',takes:[{id:'x',name:'X',set:{hitstop_ms:400}}]});   // push would have caught this
    await shows(p,'.nm','Those did not fit');
    await until(()=>live(dir).error?.round==='r7','the agent hears why');
    assert.match(live(dir).error.reason,/X sets hitstop_ms to 400\. The game allows 0 to 250\./);assert.equal(live(dir).round,'r1');
    await press(p,'\\');assert.match(await text(p,'.warn'),/You are still on what you had/);await press(p,'\\');
    assert.equal((await feel(p)).hitstop_ms,110);
    write({id:'r8',parts:[{id:'wind',name:'Wind',dials:['wind']}],takes:[{id:'gust',name:'Gust',set:{wind:2}}]});
    await until(()=>live(dir).error?.round==='r8','a missing dial is reported');
    assert.match(live(dir).error.reason,/not registered wind yet/);
    await p.evaluate(()=>takes.dials({wind:{value:1,min:0,max:3}}));
    await until(()=>live(dir).round==='r8'&&live(dir).error===null,'it loads once the dial exists');
    await press(p,']');assert.equal((await feel(p)).wind,2);
    // At the start of a page a missing dial is not even an error.
    await p.reload();await sleep(800);assert.equal(live(dir).error,null);
    await p.evaluate(()=>takes.dials({wind:{value:1,min:0,max:3}}));await until(async()=>(await feel(p)).wind===2,'the place is back');assert.equal(live(dir).error,null);
  });

  test('without a relay: quiet, slower and slower, on the usual address',async t=>{
    const dir=folder(t), port=await plainServer(t,dir), asked=[];
    const p=await open(t,'about:blank',{errors:9});
    await p.route('http://127.0.0.1:4747/**',r=>{asked.push(Date.now());return r.abort('connectionrefused');});
    await p.goto(`http://arena.localhost:${port}/`);
    await shows(p,'.stat','Not connected');await sleep(6000);
    assert.ok(asked.length>=2&&asked.length<=4,`${asked.length} requests in 6 s`);
    assert.equal(p.errors.length,asked.length,p.errors.join('\n'));
    assert.equal(p.info.filter(m=>/no relay/.test(m)).length,1);assert.match(p.info.join('\n'),/no relay.*connect-src/);assert.match(fs.readFileSync(path.join(ROOT,'skills/takes/web/connect.txt'),'utf8'),/connect-src/);
    await p.evaluate(()=>dispatchEvent(new Event('focus')));await until(()=>asked.length>=3,'coming back asks at once',600);
    await p.evaluate(()=>takes.config({enabled:false}));
    assert.equal(await p.evaluate(()=>document.querySelectorAll('#takes-overlay').length),0,'off means gone');
    const n=asked.length;await press(p,'\\');assert.equal(await p.evaluate(()=>takes.busy),false);await sleep(500);assert.equal(asked.length,n);
  });

  test('on any other address it does nothing at all',async t=>{
    const dir=folder(t), port=await plainServer(t,dir), asked=[];
    const init=()=>{window.added=[];const add=EventTarget.prototype.addEventListener;EventTarget.prototype.addEventListener=function(type,...rest){added.push(type);return add.call(this,type,...rest);};window.frames_=0;const raf=requestAnimationFrame;window.requestAnimationFrame=f=>{frames_++;return raf(f);};};
    const p=await open(t,'about:blank',{init});p.on('request',r=>asked.push(new URL(r.url()).pathname));
    await p.goto(`http://game.test:${port}/`);await sleep(1200);await press(p,']','\\');
    assert.deepEqual(asked.filter(a=>a.startsWith('/')),['/','/game.js','/takes.js']);
    assert.deepEqual(await p.evaluate(()=>[added,frames_,document.documentElement.children.length,takes.busy,player.speed,sessionStorage.length]),[[],0,2,false,5,0]);
    assert.deepEqual(await feel(p),{hitstop_ms:0,shake_px:0,sound:'tick',trail:false,speed:5,tint:'#ff0000',x:2});
  });

  const prepared=async(t,url)=>{
    const p=await open(t,url), nm=()=>text(p,'.nm');
    await shows(p,'.nm','Original');
    for(let i=0;i<8&&await nm()!=='3 versions to try';i++) { await press(p,'j');await sleep(700); }
    await shows(p,'.nm','3 versions to try');assert.match(await p.innerText('#how'),/Now press \]/);
    if(url.startsWith('file')) await shot(p,'1-round-lands.png');
    await press(p,']');assert.equal(await nm(),'Heavy');assert.equal(await p.locator('#how').count(),0);
    await press(p,'\\','1');assert.match(await text(p,'.foot'),/No agent is connected on this page/);
    if(url.startsWith('file')) await shot(p,'2-keep-the-freeze.png');
    await press(p,'Enter');await p.keyboard.type('heavier, less shake');await press(p,'Enter');
    assert.equal(await nm(),'No agent here');
    await shows(p,'.nm','3 versions to try');assert.match(await text(p,'.more'),/Prepared round\. For: heavier, less shake/);
    await press(p,']');assert.equal(await nm(),'Slow arm');
    await press(p,'\\');await p.click('#takes-overlay [data-act=use]');assert.match(await text(p,'.now'),/This is what your agent would get/);
    await press(p,'Enter','\\','Enter');await p.keyboard.type('again');await press(p,'Enter');assert.equal(await nm(),'No more versions here');
    return p;
  };
  test('demo as one file from disk',async t=>{
    const file=path.join(folder(t),'root cause.html');
    await new Promise((done,no)=>spawn(process.execPath,[path.join(ROOT,'skills/takes/demo/build.mjs'),file]).on('close',c=>c?no(new Error(`build ${c}`)):done()));
    const p=await prepared(t,pathToFileURL(file).href);
    await p.reload();await sleep(300);assert.equal(await text(p,'.nm'),'Original','a reload starts over');
  });
  test('demo from a static server',async t=>{await prepared(t,`http://localhost:${await plainServer(t,path.join(ROOT,'skills/takes'))}/demo/`);});
  test('demo with a real agent: real rounds and no demo labels',async t=>{
    const dir=fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(),'takes web ')));
    last(t,()=>fs.rmSync(dir,{recursive:true,force:true,maxRetries:20,retryDelay:50}));
    for(const d of ['web','demo']) fs.cpSync(path.join(ROOT,'skills/takes',d),path.join(dir,d),{recursive:true});
    const {url}=await serve(t,dir), p=await open(t,`${url}/demo/`);
    await until(()=>live(dir).dials.lunge_px,'the demo runs');
    for(let i=0;i<4;i++) { await press(p,'j');await sleep(600); }
    assert.equal(await text(p,'.nm'),'Original','no prepared round');
    await push(dir,{ask:'Softer',parts:[{id:'freeze',name:'Freeze',dials:['hitstop_ms']}],takes:[{id:'soft',name:'Soft',set:{hitstop_ms:40}}]});
    await shows(p,'.nm','1 version to try');await press(p,']','\\');
    assert.equal(await p.locator('#takes-overlay .foot').count(),0);
    await press(p,'1','Enter');await p.keyboard.type('good');await press(p,'Enter');
    assert.match((await cli(dir,['wait','--timeout','5'])).out,/"good"/);
  });
});
