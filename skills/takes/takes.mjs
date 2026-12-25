#!/usr/bin/env node
// Takes: playable options inside a running game. PROTOCOL.md is the contract for the files and the relay.
import crypto from 'node:crypto';
import fs from 'node:fs';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {parseArgs} from 'node:util';

const USAGE=`Usage: node takes.mjs <command> [--game <project folder>] [--json]

  push <file or ->            Check a round and send it to the game. "-" reads stdin. --restart allows dials that
                              only exist in new code. The game then waits for a reload.
  wait [--timeout seconds]    Block until the developer answers in the game (default 110). Exit 3 on timeout.
  status                      Show the running game, its dials, the round and any unread answer.
  serve [--port 4747]         Relay for web games. Also serves the game folder.
  clean                       Delete .takes/ and list leftover references. Exit 1 while any remain or the game runs.
  add <web, unity or godot>   Copy the runtime into the project. --force overwrites changed files.

--game defaults to the current directory.`;
const ID=/^[a-z0-9][a-z0-9_-]{0,39}$/, DIAL=/^[A-Za-z_][A-Za-z0-9_.]{0,63}$/, COLOR=/^#[0-9a-f]{6}$/i;
const LOCAL=/^((?:[a-z0-9_-]+\.)*localhost|127\.0\.0\.1|\[::1\])(:\d+)?$/i, BODY=64*1024;
const self=fileURLToPath(import.meta.url), here=path.dirname(self);
const plain=o=>!!o && typeof o==='object' && !Array.isArray(o);
const sleep=ms=>new Promise(done=>setTimeout(done,ms));
const pause=ms=>Atomics.wait(new Int32Array(new SharedArrayBuffer(4)),0,0,ms); // blocks
const list=(items,join='and')=>items.length<2?items.join(''):`${items.slice(0,-1).join(', ')} ${join} ${items.at(-1)}`;
const equal=(a,b)=>a===b || COLOR.test(a) && COLOR.test(b) && a.toLowerCase()===b.toLowerCase();
const count=(n,word)=>`${n} ${word}${n===1?'':'s'}`;

// Text from the game reaches an agent's terminal, so control, direction and invisible tag characters are escaped.
const HIDDEN=/[\x7f-\x9f\u061c\u200b\u200e\u200f\u2028-\u202e\u2060-\u2069\ufeff]|[\u{e0000}-\u{e007f}]/gu;
const hide=s=>s.replace(HIDDEN,c=>c.split('').map(u=>'\\u'+u.charCodeAt(0).toString(16).padStart(4,'0')).join(''));
const quote=s=>hide(JSON.stringify(String(s)));
const word=s=>quote(s).slice(1,-1);
const show=v=>typeof v==='string'?quote(v):word(v);

class Failure extends Error {
  constructor(message,{code=1,errors}={}) { super(message);this.code=code;this.errors=errors; }
}
const fail=(message,options)=>{throw new Failure(message,options);};

// ---------- Files

let game, box, flags;
const at=name=>path.join(box,name);
const command=(...words)=>`node "${self.replaceAll('\\','/')}" ${words.join(' ')} --game "${game.replaceAll('\\','/')}"`;

// Windows refuses to rename over or delete a file another process has open for a moment.
function retry(act) {
  for(let n=0;;n++) try { return act(); }
  catch(e) {
    if(!['EPERM','EBUSY','EACCES'].includes(e.code) || n>=20) throw e;
    pause(25);
  }
}
const wide=bytes=>['fffe','feff'].includes(bytes.toString('hex',0,2)); // UTF-16, either byte order
function decode(bytes) {
  if(!wide(bytes)) return bytes.toString().replace(/^\ufeff/,'');
  const even=Buffer.from(bytes.subarray(0,bytes.length & ~1));
  return (bytes[0]===0xfe?even.swap16():even).toString('utf16le').slice(1);
}
function readText(name) {
  try { return decode(retry(()=>fs.readFileSync(at(name)))); }
  catch(e) { if(e.code==='ENOENT') return null;throw e; }
}
function readJson(name) {
  try { const value=JSON.parse(readText(name));return plain(value)?value:null; }
  catch(e) { if(e instanceof SyntaxError) return null;throw e; }
}
function makeBox() {
  try { fs.mkdirSync(box,{recursive:true}); }
  catch(e) { fail(`Cannot create ${box}: ${e.message}`); }
}
function writeJson(name,value) {
  makeBox();
  const draft=at(`${name}.${process.pid}.tmp`);
  try { fs.writeFileSync(draft,JSON.stringify(value,null,2)+'\n');retry(()=>fs.renameSync(draft,at(name))); }
  catch(e) { fs.rmSync(draft,{force:true});throw e; }
}
const readRound=()=>{const r=readJson('round.json');return typeof r?.id==='string'?r:null;};
// Godot replaces a file on Windows by deleting it first, so look again before deciding no game is there.
function readLive() {
  let l=readJson('live.json');
  if(!l && fs.existsSync(box)) { pause(40);l=readJson('live.json'); }
  return plain(l?.dials)&&Number.isFinite(l.at)?l:null;
}
const stalled=live=>live?.at>0 && !running(live); // A clean exit leaves "at" at 0.
const running=live=>!!live && Math.abs(Date.now()-live.at)<6000;

function parseReply(line) {
  let r;
  try { r=JSON.parse(line); } catch { return null; }
  if(!plain(r) || r.version!==1 || !Number.isInteger(r.seq) || r.seq<1) return null;
  // Without a round the developer can only describe a problem.
  if(typeof r.round!=='string' && !(r.round===null && r.action==='more' && typeof r.note==='string' && r.note.trim())) return null;
  if(!['use','more','none'].includes(r.action)) return null;
  const object=o=>plain(o)?o:{};
  return {...r,mix:object(r.mix),kept:Array.isArray(r.kept)?r.kept:[],values:object(r.values),originals:object(r.originals),amount:object(r.amount),
    note:typeof r.note==='string'?r.note.slice(0,500):'',seconds:object(r.seconds),blind:r.blind===true};
}
// One entry per line, null for a damaged one. An unfinished last line is still being written, so it is left out.
function readReplies() {
  const lines=(readText('replies.jsonl')??'').split('\n'), tail=parseReply(lines.pop());
  const entries=lines.filter(l=>l.trim()).map(parseReply);
  return tail?[...entries,tail]:entries;
}
// The cursor names one exact reply. If that reply is gone the file was started over, so everything in it is unread.
function unread() {
  const c=readJson('cursor.json'), entries=readReplies();
  const last=Number.isInteger(c?.seq)?entries.findLastIndex(r=>r?.seq===c.seq && (c.at===undefined || r.at===c.at && r.session===c.session)):-1;
  const rest=entries.slice(last+1), replies=rest.filter(Boolean);
  return {replies,damaged:rest.length-replies.length};
}

// ---------- Rounds

function near(name,options) {
  const flat=s=>s.toLowerCase().replace(/[^a-z0-9]/g,'');
  const distance=(a,b)=>{
    let row=[...Array(b.length+1).keys()];
    for(let i=1;i<=a.length;i++) {
      const next=[i];
      for(let j=1;j<=b.length;j++) next[j]=Math.min(row[j]+1,next[j-1]+1,row[j-1]+(a[i-1]===b[j-1]?0:1));
      row=next;
    }
    return row[b.length];
  };
  const a=flat(String(name));
  return options.map(o=>{const b=flat(o);return {o,d:a.length>2&&b.length>2&&(b.includes(a)||a.includes(b))?1:distance(a,b)};})
    .filter(x=>x.d<=Math.max(2,Math.floor(a.length/3))).sort((x,y)=>x.d-y.d).slice(0,3).map(x=>x.o);
}
const hint=(name,options)=>{const close=near(name,options);return close.length?` Did you mean ${list(close,'or')}?`:'';};

const RESERVED=['original','yours'];
function validate(round) {
  const errors=[], bad=m=>errors.push(m);
  const keys=(o,allowed,where)=>{
    for(const k of Object.keys(o)) if(!allowed.includes(k)) bad(`${where} has an unknown field ${quote(k)}.${hint(k,allowed)} Allowed: ${allowed.join(', ')}.`);
  };
  // Engines count characters differently. UTF-16 length is the strictest, so no runtime refuses what passes here.
  const text=(o,key,max,where,required)=>{
    const v=o[key];
    if(v===undefined && !required) return;
    if(typeof v!=='string' || !v.trim()) bad(`${where} needs "${key}" to be ${required?'':'left out or '}text of 1 to ${max} characters.`);
    else if(v.length>max) bad(`${where} has a "${key}" of ${v.length} characters. The limit is ${max}.`);
    else if(/[\x00-\x1f]/.test(v) || v.search(HIDDEN)>=0) bad(`${where} has a line break or control character in "${key}". Use one line of plain text.`);
  };
  const items=(key,max,fields)=>{
    const v=round[key];
    if(!Array.isArray(v) || !v.length || v.length>max) {
      bad(`"${key}" must be a list of 1 to ${max}${Array.isArray(v)?`, not ${v.length}. More cannot be compared by feel`:''}.`);
      return [];
    }
    const seen=new Set(), names=new Set();
    return v.map((o,i)=>{
      const where=`${key.slice(0,-1)} ${typeof o?.id==='string'?quote(o.id):i+1}`;
      if(!plain(o)) { bad(`${where} must be an object.`);return null; }
      keys(o,fields,where);
      if(typeof o.id!=='string' || !ID.test(o.id)) bad(`${where} needs an "id" of 1 to 40 lowercase letters, digits, "_" or "-", starting with a letter or digit.`);
      else if(RESERVED.includes(o.id)) bad(`${where} uses the reserved id ${quote(o.id)}. The original and what they already had are always available, so do not list them.`);
      else if(seen.has(o.id)) bad(`${where} is listed twice. Ids must be different.`);
      seen.add(o.id);
      text(o,'name',24,where,true);
      const name=typeof o.name==='string'?o.name.trim().toLowerCase():'';
      if(names.has(name) || key==='takes' && RESERVED.includes(name)) bad(`${where} has the name ${quote(o.name)}, which ${names.has(name)?'another one already uses':'is reserved'}. The player could not tell them apart.`);
      if(name) names.add(name);
      return {...o,where};
    }).filter(Boolean);
  };
  if(!plain(round)) return ['The round must be a JSON object with "parts" and "takes".'];
  keys(round,['version','id','ask','from','parts','takes','base','start','restart'],'The round');
  if(round.version!==1) bad(`"version" must be 1, not ${show(round.version)}.`);
  text(round,'ask',160,'The round');
  if(round.restart!==undefined && typeof round.restart!=='boolean') bad('"restart" must be true or left out.');
  const parts=items('parts',6,['id','name','term','notice','dials']), takes=items('takes',4,['id','name','say','set']), owner=new Map();
  for(const p of parts) {
    text(p,'term',32,p.where);text(p,'notice',120,p.where);
    if(!Array.isArray(p.dials) || !p.dials.length) { bad(`${p.where} needs "dials", a list of at least one dial name.`);continue; }
    for(const d of p.dials) {
      if(typeof d!=='string' || !DIAL.test(d)) bad(`${p.where} has an invalid dial name ${show(d)}. Use letters, digits, "_" and ".", starting with a letter or "_", at most 64.`);
      else if(owner.has(d)) bad(`Dial ${d} is in ${owner.get(d)} and ${p.where}. A dial belongs to exactly one part.`);
      else owner.set(d,p.where);
    }
  }
  const value=(where,d,v)=>{
    if(!['number','boolean','string'].includes(typeof v) || typeof v==='number' && !Number.isFinite(v)) bad(`${where} sets ${word(d)} to ${hide(JSON.stringify(v))}. A dial takes a number, true or false, or text.`);
  };
  for(const t of takes) {
    text(t,'say',120,t.where);
    if(!plain(t.set) || !Object.keys(t.set).length) { bad(`${t.where} needs "set" with at least one dial. Without one it is the original.`);continue; }
    for(const [d,v] of Object.entries(t.set)) {
      if(!owner.has(d)) bad(`${t.where} sets ${word(d)}, which belongs to no part.${hint(d,[...owner.keys()])} Add it to the "dials" of the part it changes.`);
      value(t.where,d,v);
    }
  }
  const {base,start}=round, ids=takes.map(t=>t.id);
  if(base!==undefined && !plain(base)) bad('"base" must map dial names to values.');
  else for(const [d,v] of Object.entries(base??{})) {
    if(!DIAL.test(d)) bad(`The base has an invalid dial name ${quote(d)}.`);
    value('The base',d,v);
  }
  if(plain(start)) bad('"start" is now just a take id, such as "heavy". "start.keep" is gone: put values that should stay in "base", or leave "base" out and push fills it from their last answer.');
  else if(start!==undefined && !ids.includes(start)) bad(`"start" is ${show(start)}, which is not a take in this round.${hint(start,ids.map(String))} Use one of: ${ids.map(word).join(', ')}.`);
  return errors;
}
// An engine may write null for a missing limit.
const range=s=>[Number.isFinite(s.min) && `at least ${s.min}`,Number.isFinite(s.max) && `at most ${s.max}`].filter(Boolean).join(' and ');
const absent=(round,dials)=>[...new Set([...round.parts.flatMap(p=>p.dials),...Object.keys(round.base??{})])].filter(d=>!Object.hasOwn(dials,d));
// With `restart` the missing dials are in code the game has not loaded, so nothing is known about them yet.
function needs(s,v) {
  if(!plain(s)) return '';
  if(s.type==='number') return typeof v!=='number'?`a number${range(s) && `, ${range(s)}`}`:v<(s.min??v) || v>(s.max??v)?range(s):'';
  if(s.type==='boolean') return typeof v==='boolean'?'':'true or false';
  if(s.type==='color') return typeof v==='string' && COLOR.test(v)?'':'a color such as "#ff8800"';
  return s.type!=='choice' || s.choices?.includes(v)?'':`one of ${(s.choices??[]).map(show).join(', ')}.${hint(v,(s.choices??[]).map(String))}`.replace(/\.$/,'');
}
function validateLive(round,dials,restart) {
  const names=Object.keys(dials), errors=[];
  if(!names.length && !restart) return ['The game is running but has registered no dials. Register them in the game first, then push again.'];
  const missing=new Map();
  if(!restart) for(const p of round.parts) for(const d of p.dials) if(!Object.hasOwn(dials,d)) missing.set(d,p.id);
  for(const [d,p] of missing) errors.push(`Part "${p}" uses dial ${d}, which the running game has not registered.${hint(d,names)}`);
  const unknown=restart?[]:Object.keys(round.base??{}).filter(d=>!Object.hasOwn(dials,d) && !missing.has(d));
  if(unknown.length) errors.push(`The base names ${list(unknown)}, which the running game has not registered.${hint(unknown[0],names)}`);
  if(missing.size || unknown.length) errors.push(`Registered dials: ${names.map(word).join(', ')}.`);
  const check=(where,set)=>{
    for(const [d,v] of Object.entries(set)) {
      const need=Object.hasOwn(dials,d) && needs(dials[d],v);
      if(need) errors.push(`${where} sets ${d} to ${show(v)}, but the game needs ${need}.`);
    }
  };
  for(const t of round.takes) check(`Take "${t.id}"`,t.set);
  check('The base',round.base??{});
  return errors;
}

// What a dial has before any take: the base, else the original when a running game tells it.
function findIdle({takes,base={}},dials={}) {
  const had=d=>Object.hasOwn(base,d)?base[d]:Object.hasOwn(dials,d)?dials[d]?.original:undefined;
  return takes.filter(t=>Object.entries(t.set).every(([d,v])=>equal(v,had(d))))
    .map(t=>`Take "${t.id}" changes nothing: every value it sets is already ${Object.keys(base).length?'in the base, which is what they have':'the original'}. Change a value or drop this take.`);
}

// ---------- Commands. Each returns {text, data, code}.

async function readInput(file) {
  if(!file) fail('push needs a file, or "-" to read the round from stdin.',{code:2});
  if(file==='-') {
    if(process.stdin.isTTY) fail('push - reads the round from stdin, but nothing is piped in.',{code:2});
    const chunks=[];
    for await(const c of process.stdin) chunks.push(c);
    return decode(Buffer.concat(chunks));
  }
  try { return decode(fs.readFileSync(file)); }
  catch(e) { return fail(`Cannot read ${path.resolve(file)}: ${e.message}`); }
}
function nextId(previous,live) {
  const used=[`r${readJson('cursor.json')?.lastRound}`,previous?.id,live?.round,live?.error?.round,...readReplies().map(r=>r?.round)];
  return 'r'+(1+Math.max(0,...used.map(id=>Number(/^r(\d{1,9})$/.exec(id)?.[1]??0))));
}
async function push(file) {
  const source=await readInput(file);
  let input;
  try { input=JSON.parse(source); }
  catch(e) { fail(source.trim()?`The round is not valid JSON: ${word(e.message)}`:'The round is empty.'); }
  const live=readLive(), on=running(live), previous=readRound();
  let round=plain(input)?{...input,version:input.version??1}:input;
  const last=readReplies().filter(Boolean).at(-1), notes=[];
  // What the agent writes in base goes on top of what they had. Null starts from the original.
  if(plain(round) && round.base===null) delete round.base;
  else if(plain(round) && (round.base===undefined || plain(round.base)) && last?.action==='more' && last.round) {
    const own=round.base??{}, known=live?.dials??{};
    // A value that was the original as well is the game's, such as a boost that ran while they answered.
    const all=Object.entries(last.values).filter(([d,v])=>!(Object.hasOwn(last.originals??{},d) && equal(v,last.originals[d]))), there=all.filter(([d])=>!on || Object.hasOwn(live.dials,d)), gone=all.filter(v=>!there.includes(v)).map(([d])=>word(d));
    // A boost can take a property past its limits for a while. That is no reason to start every take from it.
    const kept=there.filter(([d,v])=>!Object.hasOwn(known,d) || !needs(known[d],v)), refused=there.filter(v=>!kept.includes(v) && !Object.hasOwn(own,v[0]));
    if(refused.length) notes.push(`Left out of what they had: ${refused.map(([d,v])=>`${word(d)} ${show(v)}, because the game needs ${needs(known[d],v)}`).join('. ')}.`);
    if(kept.length) {
      round.base={...Object.fromEntries(kept),...own};
      const over=Object.entries(own).filter(([d,v])=>!equal(v,last.values[d]));
      notes.push(`Starting from what they had: ${kept.map(([d,v])=>`${word(d)} ${show(v)}`).join(', ')}.${over.length?` Your base changes that: ${over.map(([d,v])=>`${word(d)} ${show(v)}${Object.hasOwn(last.values,d)?` instead of ${show(last.values[d])}`:''}`).join(', ')}.`:''}${gone.length?` No longer in the game: ${gone.join(', ')}.`:''}`);
    }
  }
  let errors=validate(round), missing=[];
  const fresh=!!flags.restart || round?.restart===true;
  if(!errors.length) {
    if(on) missing=absent(round,live.dials);
    errors=[...on?validateLive(round,live.dials,fresh):[],...findIdle(round,on?live.dials:{})];
    if(missing.length && !fresh) notes.push(`If ${list(missing)} ${missing.length===1?'is':'are'} in code you just wrote, finish that code first. Then the game needs a reload to get it: ${command('push','<file>','--restart')}`);
  }
  if(errors.length) fail(`The round was not sent. Fix ${errors.length===1?'this':'these'} and push again:\n${[...errors.map(e=>`- ${e}`),...notes].join('\n')}`,{errors});
  if(fresh && missing.length) notes.push(`Not in the running game yet: ${missing.map(d=>d+hint(d,Object.keys(live.dials))).join(', ')}.`.replace(/\?\.$/,'?'));
  if(fresh && on && !missing.length) notes.push('The running game already has every dial in this round, so it needs no reload.');
  const id=nextId(previous,live), from=on && live.round || previous?.id;
  const {version,ask,parts,takes,base,start}=round;
  round={version,id,ask,from,parts,takes,base:Object.keys(base??{}).length?base:undefined,start,restart:fresh && (!on || missing.length>0) || undefined};
  const pending=unread().replies;
  if(pending.length) notes.push(`${pending.at(-1).round===null?'A problem they described':`An answer to ${word(pending.at(-1).round)}`} is still unread, so the next wait returns it at once.`);
  writeJson('cursor.json',{version:1,...readJson('cursor.json'),lastRound:Number(id.slice(1))});
  writeJson('round.json',round);
  const reply=(applied,text,code=0)=>({code,data:{ok:!code,id,from:from??null,running:on,applied,needs_restart:round.restart===true && on && applied!==true,reason:applied===false?text:undefined,notes},text:[text,...notes].join('\n')});
  const next=`Tell the developer it is ready, then run: ${command('wait')}`;
  if(!on) return reply(null,`Round ${id} is written. No game is running, so its dials are unchecked. It loads when the game starts${stalled(live)?' or its window comes back to the front':''}.\n${next}`);
  for(const end=Date.now()+5000;Date.now()<end;await sleep(100)) {
    const now=readLive();
    if(now?.needs_restart===id) return reply(null,`The game has it and is waiting for ${reload(now)}. Round ${id} loads after that, and the developer comes back to what they had. Until then they can still answer the round before it.\nTell the developer new versions are ready and need ${reload(now)}. The game shows them how. Then run: ${command('wait')}`);
    if(now?.round===id) return reply(true,`Round ${id} is live in the game.\n${next}`);
    if(now?.error?.round===id) return reply(false,`The game refused round ${id}: ${word(now.error.reason)}\nThe previous round keeps running. Fix the round and push again.`,1);
  }
  return reply(null,`Round ${id} is written, but the game has not reported it within 5 s. It may be paused, in a background tab or loading. The round stays in place and loads when the game resumes. Check with: ${command('status')}`);
}

const strength=v=>!Number.isFinite(v) || v===1?'':v<0.55?', a lot less':v<1?', a bit less':v<1.6?', a bit more':', a lot more';
function describe(r,round,live,final) {
  if(r.round===null) return `They described a problem from inside the game: ${quote(r.note)}.${final?`\nNext: look at the code for that moment and write down what happens now, beat by beat. If it is a bug, fix that. Otherwise add dials that change nothing yet, then push a first round: ${command('push','<file>')}`:''}`;
  const known=round?.id===r.round && !validate(round).length?round:null;
  const find=(kind,id)=>known?.[kind].find(x=>x.id===id);
  const part=id=>{const p=find('parts',id);return p?p.name+(p.term && p.term.toLowerCase()!==p.name.toLowerCase()?` (${p.term})`:''):word(id);};
  const take=id=>id==='original'?'the original':id==='yours'?'what they already had':find('takes',id)?.name??word(id);
  const from=(p,t)=>`from ${take(t)}${strength(r.amount[p])}`;
  const mix=Object.entries(r.mix), values=Object.entries(r.values), out=[];
  const original=d=>{
    if(Object.hasOwn(r.originals,d)) return r.originals[d];
    const s=live?.round===r.round && Object.hasOwn(live.dials,d) && live.dials[d];
    if(s?.original!==undefined) return s.original;
    const p=known?.parts.find(p=>p.dials.includes(d));
    return p && r.mix[p.id]==='original'?r.values[d]:undefined;
  };
  // Values decide. A dial that only the base sets can differ while every part is original.
  const same=values.some(([d])=>original(d)===undefined)?mix.every(([,t])=>t==='original'):values.every(([d,v])=>equal(v,original(d)));
  // An answer given before the first switch holds what they had. Its mix cannot name that, so the values show it.
  const had=(p,t)=>!r.kept.includes(p) && !strength(r.amount[p]) && ['original','yours'].includes(t) && !!find('parts',p)?.dials.some(d=>{
    const was=original(d), v=t==='yours' && Object.hasOwn(known.base??{},d)?known.base[d]:was;
    return Object.hasOwn(r.values,d) && v!==undefined && !equal(r.values[d],v);
  });
  const yours=mix.every(([p,t])=>t==='yours' && !strength(r.amount[p]) && !had(p,t));
  const empty=r.action==='use' && !(mix.length && values.length);
  if(empty) out.push('They chose a final result, but the answer arrived without the values, so it is unclear what to build.');
  else if(r.action==='use') {
    out.push(same?'The original won. What they chose is identical to how the game was before.':yours?'Build what they already had. The last round added nothing they wanted.':'Build this. They chose it as the final result.');
    if(!same && !yours) out.push(`${mix.map(([p,t])=>had(p,t)?`${part(p)} is as they had it before this round`:t==='original'?`${part(p)} stays original`:`${part(p)} comes ${from(p,t)}`).join('. ')}.`);
  } else if(r.action==='more') {
    out.push('Send another round.');
    const also=mix.filter(([p,t])=>!r.kept.includes(p) && t!=='original' && !had(p,t)).map(([p,t])=>`${part(p)} ${from(p,t)}`);
    for(const [p,t] of mix) if(r.kept.includes(p) || had(p,t) || t==='original') out.push(r.kept.includes(p)?`They kept ${part(p)} ${t==='original'?'as the original':from(p,t)}.`
      :had(p,t)?`${part(p)} is as they had it before this round.`:`${part(p)} is back to original.`);
    if(also.length) out.push(`Also on when they answered, not marked as kept: ${list(also)}. The next round starts with ${also.length===1?'it':'them'} too.`);
  } else out.push('None of these. They want the game put back as it was.');
  if(r.note.trim()) out.push(`In their words: ${quote(r.note)}.`);
  const time=Object.entries(r.seconds).filter(([,s])=>s>0).sort((a,b)=>b[1]-a[1]);
  if(time.length) out.push(`They spent ${list(time.map(([t,s])=>`${Math.round(s)} s on ${take(t)}`))}.`);
  if(r.blind) out.push('They answered blind: names were hidden and the original was shuffled in, so labels did not sway them.');
  if(values.length && r.action!=='none') out.push(`Values they felt when they answered: ${values.map(([d,v])=>{
    const was=original(d), p=known?.parts.find(p=>p.dials.includes(d)), before=Object.hasOwn(known?.base??{},d) && !(p && had(p.id,r.mix[p.id]))?known.base[d]:was;
    const first=was===undefined?'':`, originally ${show(was)}`;
    return `${word(d)} ${show(v)}${before===undefined?'':was!==undefined && equal(before,was)?equal(was,v)?' (unchanged)':` (was ${show(was)})`:equal(before,v)?` (unchanged this round${first})`:` (was ${show(before)} before this round${first})`}`;
  }).join(', ')}.`);
  if(!final) return out.join(' ');
  const stale=round && round.id!==r.round, remove='delete the losing code paths and the Takes hookup from the game', finish=`then run: ${command('clean')}`;
  if(stale) out.push(`This answers round ${word(r.round)}. Round ${word(round.id)} was sent since and has no answer yet.`);
  let next;
  if(empty) next=`change nothing. Ask the developer to answer again in the game, then run: ${command('wait')}`;
  else if(r.action==='use') next=`${r.note.trim()?'Apply their words first. Ask if they conflict with the values. Then ':''}${same?'keep the current defaults':'make those exact values the new defaults'}, ${remove}, ${finish}`;
  else if(r.action==='more') next=`design new takes. The next push starts from exactly those values, so set only what should move. ${r.kept.length?'Leave what they kept alone unless their words point at it':r.note.trim()?'Change what their words point at':'They kept nothing and left no words, so try directions that differ more, or ask one question'}. Then push and wait again.`;
  else next=`leave every default at its original value. Ask the developer what was missing before you send more takes. If they are done with this, ${remove}, ${finish}`;
  out.push(`\nNext: ${stale && !empty?`confirm they want this over round ${word(round.id)}. Change nothing until they say yes. After that: `:''}${next}`);
  return out.join(' ').replace(/ \n/g,'\n');
}
const reload=live=>live.engine==='web'?'a reload':'a restart';
function gameState(live,round) {
  if(!running(live)) return `No game is running. Ask the developer to start it${stalled(live)?' or bring its window to the front':''}.`;
  const name=`${word(live.game??'The game')} is running`;
  if(!round) return `${name}.`;
  if(live.round===round.id) return `${name} with round ${word(round.id)} loaded.`;
  if(live.needs_restart===round.id) return `${name}. It has round ${word(round.id)} and is waiting for ${reload(live)}, because the round uses new code. Ask the developer for it. Until then they can still answer the round before it.`;
  if(live.error?.round===round.id) return `${name} but refused round ${word(round.id)}: ${word(live.error.reason)}`;
  return `${name} but has not loaded round ${word(round.id)} yet.`;
}
async function wait() {
  const seconds=Number(flags.timeout??110);
  if(!(seconds>=0 && seconds<=86400)) fail(`--timeout must be a number of seconds, not ${quote(flags.timeout)}.`,{code:2});
  if(!readRound() && !unread().replies.length && !running(readLive())) fail(`There is no round to answer and no game is running. Send one first: ${command('push','<file>')}`);
  if(!flags.json) process.stderr.write(`Waiting up to ${seconds} s for an answer from inside the game.\n`);
  let live=null, refused=0;
  for(const end=Date.now()+seconds*1000;;) {
    live=readLive()??live;
    const {replies,damaged}=unread(), round=readRound();
    if(replies.length) return answer(replies,damaged,round,live);
    // A dial can be registered a moment after the first refusal, so only a lasting one counts.
    if(running(live) && live.error && live.error.round===round?.id && live.needs_restart!==round.id) {
      refused||=Date.now();
      if(Date.now()-refused>=5000) fail(`${gameState(live,round)}\nThe developer cannot answer it. Fix the round and push again.`);
    } else refused=0;
    const left=end-Date.now();
    if(left<=0) {
      const again=command('wait',...flags.timeout?[`--timeout ${seconds}`]:[]);
      return {code:3,data:{answered:false,running:running(live),round:round?.id??null},
        text:[`No answer after ${seconds} s. This is normal while they play. Nothing is lost: an answer is saved and the next wait returns it.`,
          gameState(live,round),damaged?`${count(damaged,'damaged line')} in replies.jsonl skipped. If the developer says they answered, ask them to answer again.`:'',`Run it again: ${again}`].filter(Boolean).join('\n')};
    }
    await sleep(Math.min(250,left));
  }
}
function answer(replies,damaged,round,live) {
  const last=replies.at(-1), {seq,session,at}=last, many=replies.length>1;
  const text=[
    ...many?[`${replies.length} unread answers, oldest first. The last one governs.`]:[],
    ...replies.map(r=>`${many?`Answer ${r.seq}${r.round===null?'':`, to round ${word(r.round)}`}: `:''}${describe(r,round,live,r===last)}`),
    ...damaged?[`${count(damaged,'damaged line')} in replies.jsonl skipped.`]:[],
    ...replies.map(r=>hide(JSON.stringify(r)))
  ];
  // The cursor moves only once the answer is printed. A killed command then repeats an answer instead of losing it.
  return {text:text.join('\n\n'),data:{answered:true,summary:describe(last,round,live,true),replies},
    after:()=>writeJson('cursor.json',{...readJson('cursor.json'),version:1,seq,session,at})};
}

function status() {
  const live=readLive(), round=readRound(), on=running(live), {replies,damaged}=unread();
  const dials=Object.entries(live?.dials??{}).filter(([,s])=>plain(s));
  const lines=[gameState(live,round)];
  if(!on && live) lines.push(live.at===0?'It was closed. It had these dials.':`It was last seen ${Math.round((Date.now()-live.at)/1000)} s ago with these dials.`);
  if(!round) lines.push('No round has been sent.');
  else if(!on) lines.push(`Round ${word(round.id)} is waiting for it.`);
  if(live) lines.push(dials.length?`Dials:\n${dials.map(([d,s])=>`  ${word(d)}: ${word(s.type)}, original ${show(s.original)}${range(s) && `, ${range(s)}`}${Array.isArray(s.choices)?`, one of ${s.choices.map(show).join(', ')}`:''}`).join('\n')}`:'No dials are registered.');
  if(on) lines.push(live.moment?'The game can replay its moment.':'The game has no replay moment.');
  lines.push(replies.length?`${count(replies.length,'unread answer')}. Read with: ${command('wait')}`:'No unread answer.');
  if(damaged) lines.push(`${count(damaged,'damaged line')} in replies.jsonl.`);
  return {text:lines.join('\n'),data:{running:on,game:live?.game??null,engine:live?.engine??null,round:round?.id??null,applied:on?live.round??null:null,
    needs_restart:on?live.needs_restart??null:null,error:live?.error??null,moment:live?.moment===true,dials:live?.dials??{},unread:replies.length}};
}

// ---------- Relay

const TYPES={html:'text/html; charset=utf-8',htm:'text/html; charset=utf-8',js:'text/javascript; charset=utf-8',mjs:'text/javascript; charset=utf-8',
  css:'text/css; charset=utf-8',json:'application/json',map:'application/json',wasm:'application/wasm',txt:'text/plain; charset=utf-8',xml:'text/xml',
  png:'image/png',jpg:'image/jpeg',jpeg:'image/jpeg',gif:'image/gif',webp:'image/webp',avif:'image/avif',svg:'image/svg+xml',ico:'image/x-icon',
  mp3:'audio/mpeg',ogg:'audio/ogg',opus:'audio/ogg',wav:'audio/wav',m4a:'audio/mp4',flac:'audio/flac',mp4:'video/mp4',webm:'video/webm',
  glb:'model/gltf-binary',gltf:'model/gltf+json',ktx2:'image/ktx2',woff:'font/woff',woff2:'font/woff2',ttf:'font/ttf',otf:'font/otf'};
const gameKey=root=>crypto.createHash('sha256').update(process.platform==='win32'?root.toLowerCase():root).digest('hex').slice(0,16);

function send(res,status,body,headers={}) {
  const json=plain(body), bytes=Buffer.from(json?JSON.stringify(body):body??'');
  res.writeHead(status,{...bytes.length && {'Content-Type':json?TYPES.json:TYPES.txt},...status!==204 && status!==304 && {'Content-Length':bytes.length},...headers});
  res.end(res.req.method==='HEAD'?undefined:bytes);
}
const isLocal=origin=>{const m=/^https?:\/\/([^/]+)/i.exec(origin);return !!m && LOCAL.test(m[1]);};

function checkReply(b) {
  const map=(o,key,value)=>plain(o) && Object.entries(o).every(([k,v])=>key.test(k) && value(v));
  const id=v=>typeof v==='string' && ID.test(v);
  const values=o=>map(o,DIAL,v=>['number','boolean','string'].includes(typeof v)), filled=o=>b.action!=='use' || Object.keys(o).length>0;
  const rules={
    version:b.version===1,session:typeof b.session==='string' && /^[\w-]{1,64}$/.test(b.session),at:Number.isFinite(b.at),round:id(b.round) || b.round===null && b.action==='more',
    action:['use','more','none'].includes(b.action),mix:map(b.mix,ID,id) && filled(b.mix),kept:Array.isArray(b.kept) && b.kept.every(id),
    values:values(b.values) && filled(b.values),originals:values(b.originals),amount:map(b.amount,ID,v=>[0.4,0.7,1.4,1.8].includes(v)),note:typeof b.note==='string' && (b.round!==null || !!b.note.trim()),
    seconds:map(b.seconds,ID,v=>Number.isFinite(v) && v>=0),blind:typeof b.blind==='boolean'
  };
  return Object.keys(rules).filter(k=>!rules[k]);
}
function appendReply(b) {
  makeBox();
  const replies=readReplies().filter(Boolean), again=replies.find(r=>r.session===b.session && r.at===b.at && r.round===b.round);
  if(again) return again.seq; // The page retried after losing the response.
  const seq=(replies.at(-1)?.seq??0)+1, {version,session,at:time,round,action,mix,kept,values,originals,amount,note,seconds,blind}=b;
  const line=JSON.stringify({version,seq,session,at:time,round,action,mix,kept,values,originals,amount,note:note.slice(0,500),seconds,blind});
  // Start on a new line when a crash left the last one unfinished.
  const old=readText('replies.jsonl');
  retry(()=>fs.appendFileSync(at('replies.jsonl'),`${old && !old.endsWith('\n')?'\n':''}${line}\n`));
  return seq;
}
async function post(req,res,url) {
  if(!/^application\/json\s*(;|$)/i.test(req.headers['content-type']??'')) return send(res,415,{error:'Send Content-Type: application/json.'});
  const chunks=[];let size=0, body;
  for await(const c of req) if((size+=c.length)<=BODY) chunks.push(c); // Drained to the end so the client can read the refusal.
  if(size>BODY) return send(res,413,{error:'The body is over 64 KiB.'},{Connection:'close'});
  try { body=JSON.parse(decode(Buffer.concat(chunks))); } catch { /* reported below */ }
  if(!plain(body)) return send(res,400,{error:'The body is not a JSON object.'});
  if(url==='/takes/live') {
    if(body.version!==1 || !Number.isFinite(body.at) || !plain(body.dials)) return send(res,400,{error:'live needs version 1, a numeric "at" and a "dials" object.'});
    writeJson('live.json',body);
    return send(res,204);
  }
  const wrong=checkReply(body);
  if(wrong.length) return send(res,400,{error:`Missing or invalid: ${wrong.join(', ')}.`});
  return send(res,200,{seq:appendReply(body)});
}
function sendFile(req,res,url,root) {
  const no=(status,error)=>send(res,status,{error});
  let name;
  try { name=decodeURIComponent(url); } catch { return no(400,'Bad address.'); }
  const hidden=p=>p.split(/[\\/]/).some(s=>s.startsWith('.'));
  if(/[\\:\0]/.test(name) || hidden(name)) return no(403,'Not served.');
  let file, stat, rel;
  // The real path also catches links out of the folder and Windows short names such as GIT~1.
  try { file=fs.realpathSync.native(path.join(root,name));rel=path.relative(root,file);stat=fs.statSync(file); } catch { return no(404,'Not found.'); }
  if(path.isAbsolute(rel) || hidden(rel)) return no(403,'Not served.');
  if(stat.isDirectory()) {
    if(!fs.existsSync(path.join(file,'index.html'))) return no(404,'There is no index.html here.');
    if(name.endsWith('/')) return sendFile(req,res,`${url}index.html`,root);
    return send(res,307,'',{Location:`/${rel.split(path.sep).map(encodeURIComponent).join('/')}/`});
  }
  if(!stat.isFile()) return no(404,'Not found.');
  const head={'Content-Type':TYPES[path.extname(file).slice(1).toLowerCase()]??'application/octet-stream','Accept-Ranges':'bytes','Cache-Control':'no-cache','X-Content-Type-Options':'nosniff'}, size=stat.size;
  // Audio and video ask for one range when they seek. Several at once, or a file that may have changed, get all of it.
  const [,a,b]=req.method==='GET' && !req.headers['if-range'] && /^bytes=(?=.*\d)(\d*)-(\d*)$/i.exec(req.headers.range??'') || [];
  const range=a!==undefined && !(a && b && +a>+b), start=!range?0:a?+a:Math.max(0,size-b), end=range && a && b?Math.min(+b,size-1):size-1;
  if(range && start>=size) { res.writeHead(416,{...head,'Content-Range':`bytes */${size}`,'Content-Length':0});return res.end(); }
  res.writeHead(range?206:200,{...head,'Content-Length':end-start+1,...range && {'Content-Range':`bytes ${start}-${end}/${size}`}});
  if(req.method==='HEAD' || !size) return res.end();
  fs.createReadStream(file,{start,end}).on('error',()=>res.destroy()).pipe(res);
}
async function handle(req,res,root) {
  const {origin,host='',referer}=req.headers, url=req.url.split(/[?#]/)[0];
  res.setHeader('Takes-Relay',gameKey(root));
  if(!LOCAL.test(host)) return send(res,403,{error:'Open the relay as 127.0.0.1 or localhost.'});
  // A page elsewhere can load files with plain tags, which send no Origin. Its Referer gives it away.
  const embed=req.headers['sec-fetch-site']==='cross-site' && req.headers['sec-fetch-mode']!=='navigate';
  if(origin!==undefined?!isLocal(origin):embed && !isLocal(referer??'')) return send(res,403,{error:'Only pages on this machine may use the relay. Open the game over http://127.0.0.1 or localhost, not as a file.'});
  if(origin) {
    res.setHeader('Access-Control-Allow-Origin',origin);
    res.setHeader('Access-Control-Expose-Headers','ETag, Takes-Relay, Takes-Read');
  }
  res.setHeader('Vary','Origin');
  if(!url.startsWith('/')) return send(res,400,{error:'Bad address.'});
  const posts=url==='/takes/live' || url==='/takes/reply';
  if(req.method==='OPTIONS') return send(res,204,'',{'Access-Control-Allow-Methods':'GET, HEAD, POST','Access-Control-Allow-Headers':'Content-Type, If-None-Match','Access-Control-Max-Age':'600'});
  if(req.method==='POST' && posts) return post(req,res,url);
  if(posts || !['GET','HEAD'].includes(req.method)) return send(res,405,{error:'Method not allowed.'},{Allow:posts?'POST':'GET, HEAD'});
  if(url!=='/takes/round') return sendFile(req,res,url,root);
  const text=readText('round.json'), read=readJson('cursor.json')?.seq, headers={'Cache-Control':'no-cache','Takes-Read':String(Number.isInteger(read)?read:0)};
  if(text===null) return send(res,204,'',headers);
  if(!readRound()) return send(res,503,{error:'round.json cannot be read yet. Try again.'},headers);
  headers.ETag=`"${crypto.createHash('sha256').update(text).digest('hex').slice(0,16)}"`;
  const match=(req.headers['if-none-match']??'').split(',').map(t=>t.trim().replace(/^W\//,''));
  if(match.includes(headers.ETag)) return send(res,304,'',headers);
  return send(res,200,text,{...headers,'Content-Type':TYPES.json});
}
async function serve() {
  const port=Number(flags.port??4747), root=fs.realpathSync.native(game);
  if(!(Number.isInteger(port) && port>=0 && port<65536)) fail(`--port must be a number from 0 to 65535, not ${quote(flags.port)}.`,{code:2});
  const server=http.createServer((req,res)=>handle(req,res,root).catch(e=>{
    if(res.headersSent) res.destroy();else send(res,500,{error:e.message});
  }));
  const error=await new Promise(done=>server.once('error',done).listen(port,'127.0.0.1',()=>done(null)));
  if(error) {
    if(error.code!=='EADDRINUSE') fail(`Cannot listen on port ${port}: ${error.message}. Try --port ${port+1}.`);
    const other=await fetch(`http://127.0.0.1:${port}/takes/round`,{signal:AbortSignal.timeout(1500)}).then(r=>r.headers.get('takes-relay'),()=>null);
    if(other===gameKey(root)) return {text:`A Takes relay for this game already runs at http://127.0.0.1:${port}/. Use that one.`,data:{url:`http://127.0.0.1:${port}/`,already:true}};
    fail(`Port ${port} is taken by ${other?'a Takes relay for a different game':'another program'}. Pick another port, for example: ${command('serve',`--port ${port+1}`)}`);
  }
  const stop=()=>{server.close();server.closeAllConnections();};
  for(const signal of ['SIGINT','SIGTERM','SIGHUP','SIGBREAK']) process.on(signal,stop);
  const url=`http://127.0.0.1:${server.address().port}/`, page=['','public/'].find(d=>fs.existsSync(path.join(root,d,'index.html')));
  const elsewhere=port===4747?'':` From any other address the game needs takes.config({ relay: '${url.slice(0,-1)}' }).`;
  return {text:`Takes relay at ${url} until you press Ctrl+C.\nA game opened at that address needs no relay setting, whatever the port.${elsewhere}\n${page===undefined?'There is no index.html here. Run the game from your own dev server on localhost. Its page can reach this relay.':`Play the game at ${url}${page}`}`,data:{url,already:false}};
}

// ---------- Clean and add

const RUNTIME=/^takes\.(js|mjs|cs|gd)$/i;
const TRACES=[
  /(?<![\w$-])Takes\??\.[A-Za-z_]/,/(?<![\w$.-])takes\??\.(dials|bind|moment|pause|busy|config)\b/,/\b(window|globalThis)\.Takes\b/,/<Takes\w*>/,/\bnew Takes\w*\(/,
  /(?<![\w-])takes(\.min)?\.(js|mjs|gd|cs)\b/i,/(\bfrom|\bimport|\brequire\(|\bimport\()\s*['"][^'"]*\/takes['"]/i,
  /\b(using|namespace)\s+(static\s+)?([\w.]+\.)?Takes\b/,/\baddons\/takes\//i,/(?<![\w-])takes\/(round|live|reply|replies)\b/,
  /(\}\s*|\b(const|let|var)\b[^=]{0,200})=\s*Takes\b(?!\s+\w)/,/\btypeof[\s(]+Takes\b/,/\/root\/Takes\b/,
  /(^|[{};\]])\s*((public|private|protected|internal|static|readonly)\s+)*([\w.]+\.)?Takes\??\s+\w+\s*[;={]/ // A C# field. Prose rarely opens a statement.
];
const SKIP=['node_modules','dist','obj','__pycache__'], SKIP_TOP=['Library','Temp','Logs','UserSettings','Build','Builds','build','out','bin','target','coverage'];
const DOCS=/\.(md|txt|log|csv|rst)$/i, BIG=2*1024*1024;
const binary=bytes=>!wide(bytes) && bytes.subarray(0,8192).includes(0);
function readHead(file) {
  const fd=fs.openSync(file,'r'), head=Buffer.alloc(8192);
  try { return head.subarray(0,fs.readSync(fd,head)); } finally { fs.closeSync(fd); }
}

function search() {
  const found=[], blocked=[], skipped=[];
  let files=0;
  const visit=(dir,rel)=>{
    let entries;
    try { entries=fs.readdirSync(dir,{withFileTypes:true}); } catch { blocked.push(rel);return; }
    for(const e of entries) {
      const full=path.join(dir,e.name), name=rel+e.name;
      if(e.isDirectory()) {
        if(/^(addons|Assets)\/takes$/i.test(name)) found.push({file:`${name}/`,line:null,text:'copied runtime folder'});
        else if(SKIP.includes(e.name) || rel==='' && SKIP_TOP.includes(e.name)) skipped.push(`${name}/`);
        else if(!e.name.startsWith('.')) visit(full,`${name}/`);
      }
      else if(!e.isFile() || DOCS.test(e.name) || full===self) continue;
      else if(RUNTIME.test(e.name)) found.push({file:name,line:null,text:'copied runtime file'});
      else {
        let bytes;
        try {
          const big=fs.statSync(full).size>BIG;
          bytes=big?readHead(full):fs.readFileSync(full);
          if(binary(bytes)) continue;
          if(big) { skipped.push(name);continue; }
        } catch { blocked.push(name);continue; }
        files++;
        decode(bytes).split(/\r?\n/).forEach((text,i)=>{
          if(TRACES.some(t=>t.test(text)) || /\.asmdef$/i.test(e.name) && /"([\w.]+\.)?Takes(\.\w+)*"/.test(text)) found.push({file:name,line:i+1,text:text.trim().slice(0,120)});
        });
      }
    }
  };
  visit(game,'');
  return {found,blocked,skipped,files};
}
function removeBox(on) {
  const stat=fs.lstatSync(box,{throwIfNoEntry:false});
  if(!stat) return {removed:false};
  if(!stat.isDirectory()) return {kept:'.takes is not a plain folder, so it was left alone. Look at it and delete it yourself.'};
  if(on) return {kept:'The game is still running, so .takes/ was left alone. Close the game, wait 6 seconds and run clean again.'};
  const {replies,damaged}=unread(), waiting=replies.length, tail=(readText('replies.jsonl')??'').split('\n').pop();
  if(waiting) return {kept:`.takes/ holds ${count(waiting,'unread answer')}, so it was left alone. Read with: ${command('wait')}`};
  if(damaged || tail.trim() && !parseReply(tail)) return {kept:'.takes/replies.jsonl holds a damaged answer, so .takes/ was left alone. Read that file and ask the developer about any answer you missed. Then delete that one file and run clean again.'};
  const entries=fs.readdirSync(box,{withFileTypes:true});
  const strange=entries.filter(e=>!e.isFile() || !/^\.?(round\.json|live\.json|cursor\.json|replies\.jsonl)([\w.-]*tmp[\w-]*)?$/.test(e.name)).map(e=>e.name);
  if(strange.length) return {kept:`.takes/ holds files this tool did not make, so it was left alone: ${strange.map(word).join(', ')}. Move or delete them, then run clean again.`};
  for(const e of entries) retry(()=>fs.rmSync(at(e.name),{force:true}));
  retry(()=>fs.rmdirSync(box));
  return {removed:true};
}
function clean() {
  const on=running(readLive()), {removed=false,kept}=removeBox(on), {found,blocked,skipped,files}=search();
  const names=all=>all.slice(0,20).map(word).join(', ')+(all.length>20?` and ${all.length-20} more. --json lists all`:'');
  const lines=[kept??(removed?'Deleted .takes/.':'There was no .takes/ folder.')];
  if(found.length) {
    lines.push(`${count(found.length,'leftover')} to remove by hand. If one has nothing to do with this tool, leave it and say so:`);
    lines.push(...found.slice(0,100).map(f=>`  ${word(f.file)}${f.line?`:${f.line}`:''}  ${hide(f.text.replace(/[\x00-\x1f]/g,' '))}`));
    if(found.length>100) lines.push(`  and ${found.length-100} more. --json lists all.`);
  } else lines.push(`No reference to Takes is left in ${count(files,'searched file')}.`);
  if(blocked.length) lines.push(`Could not read: ${names(blocked)}.`);
  if(skipped.length) lines.push(`Not searched, because they are output folders or files over 2 MB: ${names(skipped)}.`);
  return {code:kept || found.length?1:0,text:lines.join('\n'),data:{ok:!kept && !found.length,removed,kept:kept??null,running:on,leftovers:found,unreadable:blocked,notSearched:skipped}};
}

const ENGINES={
  web:{to:()=>fs.existsSync(path.join(game,'src'))?'src':'.',fits:()=>['index.html','package.json','src'].some(f=>fs.existsSync(path.join(game,f))),
    needs:'index.html, package.json or src/',rule:'takes.js goes into src/ when that folder exists, otherwise into the project root.'},
  unity:{to:()=>'Assets/Takes',fits:()=>fs.existsSync(path.join(game,'Assets')),needs:'an Assets folder'},
  godot:{to:()=>'addons/takes',fits:()=>fs.existsSync(path.join(game,'project.godot')),needs:'project.godot'}
};
function add(engine) {
  const plan=Object.hasOwn(ENGINES,engine??'') && ENGINES[engine];
  if(!plan) fail(`add needs an engine: web, unity or godot${engine?`, not ${quote(engine)}`:''}.`,{code:2});
  if(!plan.fits()) fail(`${game} does not look like a ${engine} project: it has no ${plan.needs}. Pass the right folder with --game.`);
  const from=path.join(here,engine), files=[];
  const visit=rel=>{
    for(const e of fs.readdirSync(path.join(from,rel),{withFileTypes:true}))
      if(e.isDirectory()) visit(path.join(rel,e.name));
      else if(e.isFile() && !(rel==='' && e.name==='connect.txt')) files.push(path.join(rel,e.name));
  };
  if(engine==='web') { if(fs.existsSync(path.join(from,'takes.js'))) files.push('takes.js'); }
  else if(fs.existsSync(from)) visit('');
  if(!files.length) fail(`The ${engine} runtime is not next to this tool. Expected it in ${from}. Copy the whole takes folder from the repository this file came from, or run its takes.mjs with --game "${game}".`);
  const to=plan.to(), jobs=files.map(f=>{
    const target=path.join(game,to,f), bytes=fs.readFileSync(path.join(from,f)), exists=fs.existsSync(target);
    return {name:path.join(to,f).replaceAll('\\','/'),target,bytes,state:!exists?'new':fs.statSync(target).isFile() && fs.readFileSync(target).equals(bytes)?'same':'changed'};
  });
  const changed=jobs.filter(j=>j.state==='changed').map(j=>j.name);
  if(changed.length && !flags.force) fail(`Nothing was copied. These files exist and differ: ${changed.join(', ')}. Add --force only if these are an older copy of this runtime. It overwrites them.`,{errors:changed});
  const copied=jobs.filter(j=>j.state!=='same');
  for(const j of copied) { fs.mkdirSync(path.dirname(j.target),{recursive:true});retry(()=>fs.writeFileSync(j.target,j.bytes)); }
  const lines=[copied.length?`Copied ${copied.map(j=>j.name).join(', ')}.${plan.rule?` ${plan.rule}`:''}`:'The runtime is already in place.'];
  const ignore=path.join(game,'.gitignore');
  let ignored=false;
  if(fs.existsSync(ignore) && fs.readFileSync(ignore).includes(0)) lines.push('Warning: .gitignore is saved as UTF-16, which Git cannot read, so it was left alone. Save it as UTF-8 and add .takes/ to it.');
  else if(fs.existsSync(ignore)) {
    const text=fs.readFileSync(ignore,'utf8'), eol=text.includes('\r\n')?'\r\n':'\n';
    if(!/^\s*(\*\*)?\/?\.takes\/?\s*$/m.test(text)) {
      fs.appendFileSync(ignore,`${text && !text.endsWith('\n')?eol:''}.takes/${eol}`);
      ignored=true;lines.push('Added .takes/ to .gitignore.');
    }
  }
  const snippet=path.join(from,'connect.txt'), connect=fs.existsSync(snippet)?decode(fs.readFileSync(snippet)).trim():null;
  lines.push(connect?`Connect it:\n\n${connect}`:`There is no ${engine}/connect.txt next to this tool. The top of the copied runtime explains how to connect it.`);
  return {text:lines.join('\n'),data:{ok:true,copied:copied.map(j=>j.name),unchanged:jobs.length-copied.length,ignored,connect}};
}

// ---------- Main

const COMMANDS={push:{run:push,args:1,only:['restart']},wait:{run:wait,only:['timeout']},status:{run:status},serve:{run:serve,only:['port']},clean:{run:clean},add:{run:add,args:1,only:['force']}};

function openGame(folder) {
  try { game=fs.realpathSync(path.resolve(folder)); } catch { fail(`The game folder does not exist: ${path.resolve(folder)}`); }
  if(!fs.statSync(game).isDirectory()) fail(`--game must be a folder: ${game}`);
  const home=path.relative(game,fs.realpathSync(os.homedir()));
  if(path.dirname(game)===game || !home.startsWith('..') && !path.isAbsolute(home)) fail(`${game} is not a game project. Pass the project folder with --game.`);
  box=path.join(game,'.takes');
}
async function main() {
  let name, rest;
  try {
    const parsed=parseArgs({allowPositionals:true,options:{game:{type:'string'},timeout:{type:'string'},port:{type:'string'},force:{type:'boolean'},restart:{type:'boolean'},json:{type:'boolean'},help:{type:'boolean',short:'h'}}});
    flags=parsed.values;[name,...rest]=parsed.positionals;
  } catch(e) { fail(`${e.message}\n\n${USAGE}`,{code:2}); }
  if(flags.help || name==='help') return {text:USAGE,data:{usage:USAGE}};
  const chosen=Object.hasOwn(COMMANDS,name??'') && COMMANDS[name];
  if(!chosen) fail(`${name?`Unknown command ${quote(name)}.${hint(name,Object.keys(COMMANDS))}\n\n`:''}${USAGE}`,{code:2});
  const extra=['timeout','port','force','restart'].find(o=>flags[o]!==undefined && !chosen.only?.includes(o));
  if(extra) fail(`${name} does not take --${extra}.`,{code:2});
  if(rest.length>(chosen.args??0)) fail(`${name} got too many arguments: ${rest.map(word).join(' ')}. Put paths with spaces in quotes.`,{code:2});
  openGame(flags.game??'.');
  return chosen.run(...rest);
}
const print=(stream,text)=>new Promise((done,no)=>stream.write(text+'\n',e=>e?no(e):done()));
process.stdout.on('error',()=>{});
try {
  const {text,data,code=0,after}=await main();
  process.exitCode=code;
  await print(process.stdout,flags.json?hide(JSON.stringify(data,null,2)):text);
  after?.();
} catch(e) {
  process.exitCode=e instanceof Failure?e.code:1;
  const json=flags?.json ?? process.argv.includes('--json');
  if(json) await print(process.stdout,hide(JSON.stringify({ok:false,error:e.message,errors:e.errors},null,2)));
  else await print(process.stderr,e instanceof Failure?e.message:`takes failed: ${e.message}`);
}
