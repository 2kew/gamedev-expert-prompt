// Runs RuntimeTests.cs without starting the Unity Editor: node tests/takes_unity/offline.mjs [e2e | photos | part of a test name]
// Needs dotnet and the files of an installed Editor (UNITY). Uses Unity's compiler, then runs on Unity's Mono and on .NET.
import {execFile, spawn, spawnSync} from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {fileURLToPath} from 'node:url';

const here=path.dirname(fileURLToPath(import.meta.url)), root=path.resolve(here,'../..'), out=path.join(root,'.local/takes-unity/offline',['e2e','photos'].includes(process.argv[2])?process.argv[2]:'run');
const data=path.join(path.dirname(process.env.UNITY??'C:/Program Files/Unity/Hub/Editor/6000.3.25f1/Editor/Unity.exe'),'Data');
const nunit=path.join(data,'Resources/PackageManager/BuiltInPackages/com.unity.ext.nunit/net40/unity-custom/nunit.framework.dll');
const sources=d=>fs.readdirSync(d).filter(f=>f.endsWith('.cs')).map(f=>path.join(d,f));

fs.mkdirSync(path.join(out,'Assets'),{recursive:true});
fs.copyFileSync(path.join(root,'skills/takes/cases.json'),path.join(out,'cases.json'));
fs.copyFileSync(nunit,path.join(out,'nunit.framework.dll'));
const refs=[path.join(data,'NetStandard/ref/2.1.0/netstandard.dll'),path.join(data,'NetStandard/compat/2.1.0/shims/netfx/mscorlib.dll'),nunit];
fs.writeFileSync(path.join(out,'offline.rsp'),['-nostdlib+','-langversion:9','-target:exe','-debug:portable','-nowarn:CS0649,CS0414,CS1701','-define:UNITY_EDITOR,UNITY_EDITOR_WIN,TAKES_INPUT_SYSTEM,ENABLE_INPUT_SYSTEM,TAKES_OFFLINE',`-out:"${path.join(out,'offline.exe')}"`,
  ...refs.map(r=>`-r:"${r}"`),...[...sources(path.join(root,'skills/takes/unity')).filter(f=>!/TakesScreen|TakesDevices/.test(f)),...['RuntimeTests','OverlayTests'].map(f=>path.join(here,'Play',f+'.cs')),...sources(path.join(here,'Offline'))].map(f=>`"${f}"`)].join('\n'));
const built=spawnSync('dotnet',[path.join(data,'DotNetSdkRoslyn/csc.dll'),'-noconfig','-nologo','@'+path.join(out,'offline.rsp')],{encoding:'utf8'});
if(built.stdout) console.log(built.stdout);
if(built.status) process.exit(1);
fs.copyFileSync(path.join(out,'offline.exe'),path.join(out,'offline.dll'));
fs.writeFileSync(path.join(out,'offline.runtimeconfig.json'),JSON.stringify({runtimeOptions:{tfm:'net8.0',framework:{name:'Microsoft.NETCore.App',version:'8.0.0'}}}));

const mono=path.join(data,'MonoBleedingEdge/bin/mono.exe');
if(process.argv[2]==='e2e') { await endToEnd();process.exit(); }
if(process.argv[2]==='photos') { await photos();process.exit(); }

// Pictures of every state without Unity, to look at. Needs Python with Pillow for the letter widths, and Chrome.
async function photos() {
  const to=path.join(root,'.local/takes-unity/photos'), widths=path.join(out,'widths.txt');
  fs.mkdirSync(to,{recursive:true});
  const measured=spawnSync('python',['-c',`from PIL import ImageFont as F
import sys
with open(sys.argv[1],'w') as o:
  for f in ('arial.ttf','arialbd.ttf'):
    t=F.truetype('C:/Windows/Fonts/'+f,1000);o.write(' '.join(str(round(t.getlength(chr(c)))) for c in [*range(256),0x2026])+'\\n')`,widths],{encoding:'utf8'});
  if(measured.status) throw new Error(measured.stderr);
  const drawn=spawnSync('dotnet',[path.join(out,'offline.dll'),'photos',widths,to],{encoding:'utf8',cwd:out});
  if(drawn.status) throw new Error(drawn.stdout+drawn.stderr);
  const chrome=process.env.CHROME??'C:/Program Files/Google/Chrome/Application/chrome.exe';
  await Promise.all([['states','1610,5360'],['phone','1610,1750'],['short','1625,1510'],['tiny','1140,980'],['scaled','1800,990']].map(([name,size])=>new Promise(done=>execFile(chrome,['--headless=new','--disable-gpu','--hide-scrollbars',`--user-data-dir=${path.join(out,'chrome-'+name)}`,`--window-size=${size}`,`--screenshot=${path.join(to,name+'.png')}`,path.join(to,name+'.html')],{timeout:30000},done))));
  console.log(fs.readdirSync(to).filter(f=>f.endsWith('.png')).map(f=>path.join(to,f)).join('\n'));
}

// The real command line tool against the real runtime, with a scripted developer (Offline/Pilot.cs).
async function endToEnd() {
  const game=path.join(out,'game');
  fs.rmSync(game,{recursive:true,force:true});fs.mkdirSync(path.join(game,'Assets'),{recursive:true});
  const child=spawn(mono,['--debug',path.join(out,'offline.exe'),'pilot',game],{stdio:['ignore','pipe','inherit']}), ended=new Promise(done=>child.on('close',done));
  let said='';child.stdout.on('data',d=>{said+=d;process.stdout.write(d);});
  const check=(good,what)=>{console.log(`${good?'ok':'FAILED'}: ${what}`);if(!good) process.exitCode=1;};
  const takes=(...args)=>new Promise(done=>execFile(process.execPath,[path.join(root,'skills/takes/takes.mjs'),...args,'--game',game],(e,text,error)=>{
    console.log(`$ takes ${args.map(a=>path.basename(a)).join(' ')} -> exit ${e?.code??0}\n${text}${e?error:''}`);if(e) process.exitCode=1;done(args.includes('--json')?JSON.parse(text||'{}'):text);}));
  const parts=[{id:'freeze',name:'Freeze on hit',term:'hitstop',dials:['hitstop_ms']},{id:'shake',name:'Camera kick',dials:['shake_px','sound']}];
  const round=(name,all)=>{const f=path.join(out,name);fs.writeFileSync(f,JSON.stringify({version:1,parts,takes:all}));return f;};
  while(!fs.existsSync(path.join(game,'.takes/live.json'))) await new Promise(r=>setTimeout(r,50));
  await takes('push',round('first.json',[{id:'heavy',name:'Heavy',set:{hitstop_ms:110,shake_px:9,sound:'thud'}},{id:'quick',name:'Quick',set:{hitstop_ms:35}}]));
  await takes('wait','--timeout','8');
  await takes('push',round('second.json',[{id:'soft',name:'Softer',set:{shake_px:2.5}}]));
  await takes('wait','--timeout','8');
  parts.push({id:'dodge',name:'Dodge',dials:['dodge_ms']});
  const third=await takes('push',round('third.json',[{id:'roll',name:'Roll',set:{dodge_ms:180}}]),'--restart','--json');
  check(third.ok && third.needs_restart===true && third.applied===null,'push --restart waits for a restart and is not refused');
  const waiting=await takes('status','--json');
  check(waiting.needs_restart===third.id && waiting.error===null,'status says which round waits');
  fs.writeFileSync(path.join(game,'restart'),'');
  await takes('wait','--timeout','10');
  if(await ended) process.exitCode=1;
  const last=fs.readFileSync(path.join(game,'.takes/replies.jsonl'),'utf8').trim().split('\n').map(l=>JSON.parse(l)).at(-1);
  check(said.includes(`waiting for a restart with ${third.id}, still on r2: 77 2.5 thud`),'the round before it keeps playing');
  check(said.includes(`restarted ${third.id} on yours 0: 77 2.5 thud`),'after the restart they are on their own mix');
  check(last.round===third.id && last.action==='use' && last.values.dodge_ms===180 && last.values.hitstop_ms===77,'the answer has the new dial and their mix');
  check(said.includes('stopped 0: 0 0 tick'),'the originals are back');
  await takes('status');
}

// Each shard is its own process, because the culture and the expected log lines are shared inside one.
const SHARDS=Math.min(8,Math.max(2,os.cpus().length>>1)); // They mostly wait for files.
const run=(exe,args,shard)=>new Promise(done=>{
  let text='';
  const child=spawn(exe,[...args,shard,SHARDS,...process.argv.slice(2)].map(String),{cwd:out});
  for(const s of [child.stdout,child.stderr]) s.on('data',d=>text+=d);
  child.on('error',e=>done({code:e.message,text}));
  child.on('close',(code,signal)=>done({code:code??signal,text}));
});
const suite=async(name,exe,args)=>{
  // Under load Windows has sent the output of several Mono processes through one pipe, so count the totals of all shards together.
  const parts=await Promise.all([...Array(SHARDS).keys()].map(n=>run(exe,args,n))), text=parts.map(p=>p.text).join('\n');
  const totals=[...text.matchAll(/TOTAL (\d+) (\d+) (\d+)/g)].map(m=>m.slice(1).map(Number)), sum=i=>totals.reduce((n,t)=>n+t[i],0), codes=parts.map(p=>p.code).filter(Boolean);
  console.log([`${name}: ${sum(0)} passed, ${sum(1)} failed, ${sum(2)} skipped`,text.replace(/^.*TOTAL \d+ \d+ \d+.*$/gm,'').replace(/(\r?\n){2,}/g,'\n').trim()].filter(Boolean).join('\n'));
  if(totals.length!==SHARDS) console.log(`${name}: ${totals.length} of ${SHARDS} groups reported a result.`);
  if(codes.length) console.log(`${name}: exit codes ${codes.join(', ')}.`);
  if(codes.length || sum(1) || totals.length!==SHARDS || !sum(0) && process.argv.length<3) process.exitCode=1;
};
await Promise.all([suite('.NET','dotnet',[path.join(out,'offline.dll')]),suite("Unity's Mono",mono,['--debug',path.join(out,'offline.exe')])]);
