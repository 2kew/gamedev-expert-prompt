// Runs the Unity runtime tests in a throwaway project. Usage: node tests/takes_unity/run.mjs <play|edit|photos|editor|build|il2cpp|player> [exe folder]
// UNITY names another Editor. INPUT_SYSTEM=1 adds the Input System package and UGUI=1 adds uGUI.
// SETUP is any of New,Old,Both (input), Linear,Gamma and Urp, separated by commas. photos opens an Editor window. The first run imports a project, which takes minutes.
import {execFile, spawn, spawnSync} from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';

const here=path.dirname(fileURLToPath(import.meta.url)), root=path.resolve(here,'../..');
const project=path.join(root,'.local/takes-unity/project'), logs=path.join(root,'.local/takes-unity/logs');
const unity=process.env.UNITY??'C:/Program Files/Unity/Hub/Editor/6000.3.25f1/Editor/Unity.exe';
const [mode='play',build='mono-dev']=process.argv.slice(2);
const at=(...p)=>path.join(project,...p);

function prepare() {
  for(const d of ['Assets/Takes','Assets/TakesTests']) fs.rmSync(at(d),{recursive:true,force:true});
  fs.mkdirSync(at('Packages'),{recursive:true});fs.mkdirSync(at('ProjectSettings'),{recursive:true});fs.mkdirSync(logs,{recursive:true});
  fs.cpSync(path.join(root,'skills/takes/unity'),at('Assets/Takes'),{recursive:true,filter:f=>path.basename(f)!=='connect.txt'});
  // Tools goes outside the test assemblies, so -executeMethod finds it in Assembly-CSharp-Editor.
  for(const d of ['Play','Editor','Game','Tools']) fs.cpSync(path.join(here,d),at('Assets/TakesTests',d==='Tools'?'Tools/Editor':d),{recursive:true});
  fs.copyFileSync(path.join(root,'skills/takes/cases.json'),at('cases.json'));
  const dependencies={'com.unity.test-framework':'1.6.0','com.unity.modules.imgui':'1.0.0','com.unity.modules.uielements':'1.0.0','com.unity.modules.physics':'1.0.0','com.unity.modules.screencapture':'1.0.0','com.unity.modules.imageconversion':'1.0.0',
    ...process.env.INPUT_SYSTEM?{'com.unity.inputsystem':'1.20.0'}:{},...process.env.UGUI?{'com.unity.ugui':'2.0.0'}:{},
    ...process.env.SETUP?.includes('Urp')?{'com.unity.render-pipelines.universal':'17.3.0'}:{}};
  fs.writeFileSync(at('Packages/manifest.json'),JSON.stringify({dependencies},null,2));
  const scene=at('Assets/Main.unity');
  if(!fs.existsSync(scene)) fs.writeFileSync(scene,'%YAML 1.1\n%TAG !u! tag:unity3d.com,2011:\n');
  if(!fs.existsSync(at('ProjectSettings/EditorBuildSettings.asset'))) fs.writeFileSync(at('ProjectSettings/EditorBuildSettings.asset'),
    '%YAML 1.1\n%TAG !u! tag:unity3d.com,2011:\n--- !u!1045 &1\nEditorBuildSettings:\n  m_ObjectHideFlags: 0\n  serializedVersion: 2\n  m_Scenes:\n  - enabled: 1\n    path: Assets/Main.unity\n  m_configObjects: {}\n');
}
const log=name=>path.join(logs,`${name}.log`);
function editor(name,...args) {
  // Batch mode draws no GUI, so the photos need a window.
  const r=spawnSync(unity,[...name==='photos'?[]:['-batchmode'],'-projectPath',project,'-logFile',log(name),...args],{stdio:'inherit'});
  const text=fs.existsSync(log(name))?fs.readFileSync(log(name),'utf8'):'';
  const errors=[...new Set(text.match(/^.*(error CS\d+|warning CS\d+.*Takes|No valid Unity Editor license|BUILD .*).*$/gm)??[])];
  if(errors.length) console.log(errors.join('\n'));
  console.log(`${name}: Unity exit ${r.status}, log ${log(name)}`);
  return r.status;
}
function tests(platform,name=platform) {
  const results=path.join(logs,`${name}.xml`);
  fs.rmSync(results,{force:true});
  const status=editor(name,...platform==='PlayMode'?[]:['-nographics'],...name==='photos'?['-testFilter','ScreenTests.Photos']:[],'-runTests','-testPlatform',platform,'-testResults',results);
  if(!fs.existsSync(results)) return 1;
  const xml=fs.readFileSync(results,'utf8'), run=/<test-run[^>]*>/.exec(xml)[0], n=k=>Number(new RegExp(` ${k}="(\\d+)"`).exec(run)[1]);
  for(const [,name,rest] of xml.matchAll(/<test-case [^>]*fullname="([^"]*)"[^>]*result="Failed"[^>]*>([\s\S]*?)<\/test-case>/g))
    console.log(`FAILED ${name}\n${/<message><!\[CDATA\[([\s\S]*?)\]\]>/.exec(rest)?.[1]}${/<stack-trace><!\[CDATA\[([\s\S]*?)\]\]>/.exec(rest)?.[1]}`);
  console.log(`${name}: ${n('passed')} passed, ${n('failed')} failed, ${n('skipped')} skipped`);
  const ran=n('passed')+n('failed');
  if(!ran) console.log('No tests ran.');
  return status || n('failed') || !ran?1:0;
}

const takes=(...args)=>new Promise(done=>execFile(process.execPath,[path.join(root,'skills/takes/takes.mjs'),...args,'--game',project],{encoding:'utf8'},
  (e,out,err)=>{console.log(`$ takes ${args.join(' ')} -> exit ${e?.code??0}\n${out}${e?err:''}`);done(e?.code??0);}));
async function endToEnd(name,exe,args) {
  fs.rmSync(at('.takes'),{recursive:true,force:true});
  const file=log(`e2e-${name}`), child=spawn(exe,[...args,'-pilot','-logFile',file],{stdio:'ignore'});
  const ended=new Promise(done=>child.on('exit',done)), live=at('.takes/live.json');
  for(const end=Date.now()+240000;!fs.existsSync(live) && Date.now()<end && child.exitCode===null;) await new Promise(r=>setTimeout(r,200));
  const parts=[{id:'freeze',name:'Freeze on hit',term:'hitstop',dials:['demo_hitstop_ms']},{id:'move',name:'Movement',dials:['demo_speed','demo_trail','demo_sound','demo_tint']}];
  const round=(n,takes)=>{const f=path.join(logs,`round${n}.json`);fs.writeFileSync(f,JSON.stringify({version:1,parts,takes}));return f;};
  let bad=await takes('push',round(1,[{id:'heavy',name:'Heavy',set:{demo_hitstop_ms:110,demo_speed:8.5,demo_sound:'thud'}},{id:'quick',name:'Quick',set:{demo_trail:true,demo_tint:'#ffc53d'}}]));
  bad||=await takes('wait','--timeout','20');
  bad||=await takes('push',round(2,[{id:'slow',name:'Slow arm',set:{demo_speed:3}}]));
  bad||=await takes('wait','--timeout','20');
  const timer=setTimeout(()=>child.kill(),20000);
  const code=await ended;clearTimeout(timer);
  const said=fs.readFileSync(file,'utf8').split(/\r?\n/).filter(l=>/^PILOT|Exception/.test(l));
  console.log(said.join('\n'));
  console.log(`game exit ${code}, live.json at ${JSON.parse(fs.readFileSync(live,'utf8')).at}`);
  return bad || code!==0 || said.some(l=>/Exception/.test(l))?1:0;
}

if(mode!=='player') prepare();
if(process.env.SETUP && editor('setup','-nographics','-quit','-executeMethod','TakesBatch.Setup','-setup',process.env.SETUP)) process.exit(1);
if(mode==='photos') { process.exitCode=tests('PlayMode','photos');console.log(at('Photos')); }
else if(mode==='play') process.exitCode=tests('PlayMode');
else if(mode==='edit') process.exitCode=tests('EditMode');
else if(mode==='build') process.exitCode=editor('build','-nographics','-quit','-executeMethod','TakesBatch.Mono');
else if(mode==='il2cpp') process.exitCode=editor('il2cpp','-nographics','-quit','-executeMethod','TakesBatch.Il2cpp');
else if(mode==='editor') process.exitCode=await endToEnd('editor',unity,['-batchmode','-nographics','-projectPath',project,'-executeMethod','TakesBatch.Play']);
else if(mode==='player') process.exitCode=await endToEnd(build,at('Builds',build,'TakesTest.exe'),['-batchmode','-nographics','-takes',project]);
else throw new Error(`Unknown mode ${mode}`);
