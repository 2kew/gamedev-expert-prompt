// Offline asset generation: set GUIDE_CHROME and make playwright-core available
// as for tests/desk.test.js, then run node tools/render_comparisons.cjs.
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const {pathToFileURL} = require('node:url');
const {chromium} = require('playwright-core');

async function main() {
  if (!process.env.GUIDE_CHROME) throw new Error('Set GUIDE_CHROME to your Chrome executable');
  const browser = await chromium.launch({
    executablePath: process.env.GUIDE_CHROME,
    args: ['--disable-gpu', '--force-color-profile=srgb']
  });
  try {
    const page = await browser.newPage({offline:true});
    const errors = [];
    page.on('pageerror', e => errors.push(e.message));
    await page.goto(pathToFileURL(path.resolve(__dirname,'../labs/fog.html')).href);
    await page.waitForSelector('[data-view]:enabled');
    const files = await page.evaluate(render);
    if (errors.length) throw new Error(errors.join('\n'));
    const root = path.resolve(__dirname,'../assets/comparisons');
    fs.mkdirSync(root,{recursive:true});
    const stage = fs.mkdtempSync(path.join(root,'.render-'));
    for (const [name,data] of Object.entries(files)) {
      const bytes = Buffer.from(data.split(',')[1],'base64');
      if (!bytes.length || bytes.length > 256 * 1024) throw Error(name+' invalid image size');
      fs.writeFileSync(path.join(stage,name+'.jpg'),bytes);
      console.log(name,bytes.length,'bytes');
    }
    for (const name of Object.keys(files)) fs.renameSync(path.join(stage,name+'.jpg'),path.join(root,name+'.jpg'));
    fs.rmdirSync(stage);
  } finally {
    await browser.close();
  }
}

function render() {
  const W = 424, H = 256, scale = 2;
  const navy = '#081224', mint = '#83ffdc', white = '#f6fbff', coral = '#ff9986';
  const files = {};
  let c, seed;
  const rand = () => (seed = (1664525*seed+1013904223)>>>0)/4294967296;
  function surface(w,h,s=1) {
    const canvas = document.createElement('canvas');
    canvas.width=w*s;
    canvas.height=h*s;
    const ctx=canvas.getContext('2d');
    ctx.scale(s,s);
    return ctx;
  }
  function rect(color,x,y,w,h) {
    c.fillStyle=color;
    c.fillRect(x,y,w,h);
  }
  function path(points) {
    c.beginPath();
    c.moveTo(points[0],points[1]);
    for(let i=2;i<points.length;i+=2) c.lineTo(points[i],points[i+1]);
  }
  function poly(color,...points) {
    path(points);
    c.fillStyle=color;
    c.fill();
  }
  function line(color,width,...points) {
    path(points);
    c.strokeStyle=color;
    c.lineWidth=width;
    c.stroke();
  }
  function oval(color,x,y,w,h=w,angle=0) {
    c.beginPath();
    c.ellipse(x,y,w,h,angle,0,Math.PI*2);
    c.fillStyle=color;
    c.fill();
  }
  function stops(g,colors) {
    colors.forEach((color,i)=>g.addColorStop(i/(colors.length-1),color));
    return g;
  }
  const vertical = (y,a,...colors)=>stops(c.createLinearGradient(0,y,0,a),colors);
  const across = (x,a,...colors)=>stops(c.createLinearGradient(x,0,a,0),colors);
  function glow(x,y,w,h,color) {
    c.save();
    c.translate(x,y);
    c.scale(w,h);
    const g=c.createRadialGradient(0,0,0,0,0,1);
    g.addColorStop(0,color);
    g.addColorStop(1,color.slice(0,7)+'00');
    rect(g,-1,-1,2,2);
    c.restore();
  }
  function text(str,x,y,color,size=17,align='center') {
    c.fillStyle=color;
    c.textAlign=align;
    c.font='bold '+size+'px "Segoe UI", sans-serif';
    c.fillText(str,x,y);
  }
  function tag(title,suffix='',accent=mint) {
    c.font='bold 18px "Segoe UI", sans-serif';
    const n=c.measureText(title).width, extra=suffix?'  ·  '+suffix:'';
    c.fillStyle='#071123ed';
    c.beginPath();
    c.roundRect(10,10,n+c.measureText(extra).width+24,32,7);
    c.fill();
    text(title,22,32,white,18,'left');
    text(extra,22+n,32,accent,18,'left');
  }
  function pair(name,draw,rows=1,height=H) {
    const result=surface(2*W+4,height*rows+4*(rows-1));
    result.fillStyle=navy;
    result.fillRect(0,0,result.canvas.width,result.canvas.height);
    result.imageSmoothingQuality='high';
    for (let i=0;i<rows*2;i++) {
      c=surface(W,height,scale);
      seed=772;
      draw(i);
      result.drawImage(c.canvas,(W+4)*(i%2),(height+4)*Math.floor(i/2),W,height);
    }
    files[name]=result.canvas.toDataURL('image/jpeg',rows === 2 ? .78 : .92);
  }

  // The hillside, bell tower and sea are seen only through the arcade.
  function coast() {
    rect(vertical(0,148,'#4178a7','#ffb779','#ffeaab','#f7ab75'),0,0,W,151);
    glow(272,57,77,73,'#fff8bc');
    oval('#fffede',269,64,14);
    for(let i=0;i<46;i++) {
      const x=rand()*W,y=rand()*90;
      poly('#fffbc63a',x,y,x+rand()*72,y-.5,x+12,y-1-rand()*3);
    }
    for(let j=0;j<3;j++) {
      const y=76+j*16;
      const ridge=[0,146];
      for(let x=0;x<W;x+=4) {
        const top=y+9*Math.sin(x/17+j)+17*Math.cos(x/39+j)+rand()*4;
        ridge.push(x,top);
      }
      poly(['#cf84817a','#ab647a88','#704d7199'][j],...ridge,W,146);
    }
    rect(vertical(111,143,'#ffdf9c','#d88f75'),100,111,210,32);
    for(let i=0;i<80;i++) rect('#fff5b899',120+rand()*180,111+rand()*28,rand()*12,.8);
    function tower(x,y,w,h,wall,roof) {
      rect(wall,x,y,w,143-y);
      rect(roof,x,y,w*.4,143-y);
      poly(roof,x-3,y,x+w*.55,y-h,x+w+3,y);
      poly('#ffbf77',x+w*.55,y-h,x+w+3,y,x+w,y);
      line(roof,1,x+w*.55,y-h-7,x+w*.55,y-h);
      for(let j=0;j<3;j++) rect('#ffd998',x+w*.55,y+4+j*11,2,5);
    }
    tower(175,77,16,25,'#ae6661','#71475e');
    tower(196,92,10,19,'#b4665e','#70415a');
    for(let x=112;x<309;x+=13) {
      const y=132-25*Math.abs(x-237)/100-rand()*17;
      tower(x,y,16,6+rand()*8,'#944f59','#533454');
    }
    for(const [x,y] of [[218,60],[229,55],[224,67]]) line('#793b40',1,x-4,y-2,x,y,x+3,y-3);
    for(const x of [145,162,200,271,284,296]) {
      const top=78+rand()*30;
      poly('#40334b',x-7,138,x-4,top+14,x,top,x+5,top+18,x+8,138);
    }
    rect('#854051',107,133,209,9);
    rect('#ffd488',107,132,209,1.5);
    for (let x=111;x<318;x+=17) rect('#884858',x,125,4,10);
    rect('#6e3b4b',110,124,210,2);
    rect('#ffc671',110,123,210,1);
    glow(239,122,86,38,'#ffb54888');
  }

  function masonry() {
    // A continuous arch mask keeps the daylight out of the walls.
    c.save();
    c.beginPath();
    c.rect(0,0,W,167);
    c.moveTo(131,169);
    c.arc(214,105,83,Math.PI,2*Math.PI);
    c.lineTo(297,169);
    c.clip('evenodd');
    rect('#101428',0,0,W,170);
    for(let j=0;j<11;j++) for(let x=-(j%2)*23;x<W;x+=46) {
      const y=j*16;
      const shade=['#273046','#21283f','#303347','#22263a'][Math.floor(rand()*4)];
      rect(shade,x+1,y+1,45,15);
      rect('#b8c0de22',x+2,y+1,42,.7);
      rect('#030b2055',x+1,y+11,45,5);
    }
    glow(11,105,90,129,'#060c1df5');
    glow(427,110,109,152,'#070d22');
    c.restore();
    for(let i=0;i<21;i++) {
      const a=Math.PI+i*Math.PI/21,b=a+Math.PI/21-.009;
      const point=(angle,r)=>[214+Math.cos(angle)*r,105+Math.sin(angle)*r];
      poly(i%2?'#51434a':'#393343',...point(a,84),...point(b,84),...point(b,102),...point(a,102));
      poly('#b16446',...point(a,82),...point(b,82),...point(b,87),...point(a,87));
      line('#ffbc68',1.6,...point(a,82),...point(b,82));
      line('#957166',1,...point(a,101),...point(b,101));
    }
    poly('#ac6544',202,0,227,0,221,26,208,26);
    poly('#643f40',207,0,225,0,220,23,211,23);
    poly('#ffc66b',210,13,215,6,220,13,215,20);
    for(const x of [22,377]) {
      glow(x+13,86,53,73,'#e8602677');
      rect('#050e22',x-5,58,36,62);
      oval('#080e21',x+13,58,18,18);
      for(let j=0;j<3;j++) {
        const top=j===1?47:54;
        rect(vertical(53,113,'#a84626','#ffc768','#e47839'),x+j*10,top,6,112-top);
      }
      for(let j=0;j<3;j++) rect('#492435',x,67+j*17,27,3);
      rect('#5b3c42',x-8,114,42,4);
      rect('#d27436',x-8,114,42,1);
    }
  }

  function pillar(x,flip,bounce) {
    c.save();
    c.translate(x,0);
    c.scale(flip,1);
    const stone=across(-24,22,'#0c1428','#2d3042','#414052','#201e34','#6b4240');
    rect(stone,-18,0,35,165);
    for(let y=5;y<160;y+=23) {
      rect('#080d22a6',-18,y,35,1.8);
      rect('#ffffff23',-18,y+2,35,1);
    }
    for(const [y,w,h] of [[61,20,6],[67,25,6],[73,21,4],[140,20,5],[145,23,12],[157,27,10],[167,31,8]]) {
      rect('#101126',-w,y,w*2,h);
      rect(stone,-w,y,w*2,h-1.5);
      rect('#fd9750',w-4,y,4,h-1.5);
      rect('#ffbf7d88',-w,y,w*2,1.3);
      rect('#080a2177',-w,y+h-3,w*2,3);
    }
    rect('#fca35b',15,77,2,63);
    if (bounce) glow(0,154,39,87,'#fb7f38a6');
    c.restore();
  }

  function lamp(x,y,s) {
    c.save();
    c.translate(x,y);
    c.scale(s,s);
    glow(0,0,72,83,'#eb50166b');
    glow(0,0,36,43,'#ff952593');
    rect('#26132b',-10,-13,20,28);
    rect('#ffb431',-8,-11,16,23);
    rect('#fff7bc',-5,-11,10,22);
    poly('#301629',-14,-12,0,-21,14,-12);
    line('#ffb35a',1.4,-14,-12,0,-21,14,-12);
    rect('#ffa72b',-12,13,24,2);
    for(const dx of [-6,5]) rect('#bb5020',dx,-11,1.5,22);
    glow(0,1,22,24,'#ffdb51aa');
    oval('#fffde6',0,3,4,9);
    c.restore();
  }

  function stairs(bounce,ao) {
    for(let i=0;i<5;i++) {
      const y=137+i*7,w=86+i*6;
      rect(across(214-w,214+w,'#393047','#96534b','#56334a','#231f36'),214-w,y,w*2,7);
      rect(across(214-w,214+w,'#854648','#ffcd77','#f89851','#905149'),214-w,y,w*2,2.4);
      if (bounce) rect('#ff8e4059',214-w,y+3,w*2,4);
      if (ao) rect(vertical(y+2,y+7,'#130718bb','#08091800','#110c2288'),214-w,y+2,w*2,5);
      for(let x=214-w+8+i%2*18;x<214+w;x+=40) line('#160f2688',1,x+1,y,x,y+7);
    }
  }

  function paving() {
    rect(vertical(161,H,'#49415a','#27334a','#14253b'),0,161,W,H-161);
    for(let row=0;row<5;row++) {
      const y=[162,174,188,207,230,260][row];
      const h=[12,14,19,23,30][row];
      for(let x=-135+row%2*46;x<525;x+=75) {
        const edge=(x,dy)=>214+(x-214)*(y+dy-90)/110;
        const a=edge(x,0), b=edge(x+75,0);
        poly(rand()>.5?'#749bc427':'#060b2027',a,y,b,y,edge(x+75,h),y+h,edge(x,h),y+h);
        line('#0a1026',1.3,edge(x,h),y+h,a,y,b,y);
        line('#b7c8da60',.7,a+1,y+1,b-1,y+1);
      }
    }
    glow(212,170,146,62,'#ffc071aa');
    for(const x of [96,333]) glow(x,181,90,39,'#fa692abc');
  }

  // Reflect the facade about the foot of the steps. Only sample masonry,
  // lights and stair treads, never flip the sky or draw over foreground props.
  function reflections() {
    const source=surface(W,H,scale);
    source.drawImage(c.canvas,0,0,W,H);
    c.save();
    c.beginPath();
    c.rect(0,173,W,H-173);
    c.clip();
    c.globalCompositeOperation='screen';
    for(let dy=0;dy<H-173;dy+=.5) {
      const dx=Math.sin(dy*9)*1.8+Math.sin(dy*2)*2;
      c.globalAlpha=.53+Math.sin(dy*16)*.11;
      c.drawImage(source.canvas,0,(171-dy*.72)*scale,W*scale,2,dx,173+dy,W,.55);
    }
    c.globalAlpha=1;
    for(const x of [101,141,246,288,332]) {
      const radius=x===246?39:16;
      glow(x,211,radius,76,'#ff9726c4');
      glow(x,195,radius*.44,60,'#ffcc5796');
      for(let j=0;j<40;j++) {
        const y=177+(j*31%78);
        const width=radius*(.4+.32*Math.sin(j*12.4));
        rect('#ffcf79a1',x-width/2+Math.sin(j*5)*4,y,width,.5+j%3*.4);
      }
    }
    c.restore();
  }

  function rays() {
    c.save();
    c.globalCompositeOperation='screen';
    // Slits in the opening project parallel bundles, fading at the floor.
    for (const [x,y,w] of [[227,28,7],[245,37,23],[270,59,10],[283,75,4]]) {
      const end=x-(190-y)*.79;
      const beam=vertical(y,199,'#fffacd60','#ffe9a9e3','#ffd575ae','#fa994600');
      c.globalAlpha=.2;
      for(let offset=-2;offset<=2;offset++) {
        poly(beam,x+offset,y,x+w+offset,y,end+w*1.65+offset,198,end+offset,198);
      }
      c.globalAlpha=1;
      poly('#fff9d03b',x,y,x+w*.13,y,end+3,190,end,190);
      glow(end+w,175,w*2,7,'#ffe4867a');
    }
    for(let j=0;j<85;j++) {
      const y=70+j*37%103;
      oval('#fffed9b3',248-(y-34)*.79+Math.sin(j*155)*35,y,.4+j%4*.21);
    }
    c.restore();
  }

  function crate(x,y,s,flip,bounce,ao) {
    c.save();
    c.translate(x,y);
    c.scale(s*flip,s);
    if(ao) {
      glow(4,0,68,15,'#050417fa');
      glow(5,-1,52,7,'#030415');
    }
    const trim=across(-30,25,'#563336','#945032','#df8242');
    poly('#ffb855',-31,-49,-16,-56,39,-56,24,-49);
    poly('#88432c',24,-49,39,-56,39,-8,24,0);
    poly('#422032',28,-44,36,-49,36,-12,28,-7);
    rect(vertical(-47,0,'#301d30','#622f2c','#23162a'),-31,-49,55,49);
    for(let i=0;i<6;i++) rect('#b85f357a',-27+i*8,-44,7,41);
    for(const v of [-31,18]) rect(trim,v,-49,6,49);
    for(const v of [-49,-6]) {
      rect(trim,-31,v,55,6);
      rect('#ffa954',-31,v,55,1);
      for (const u of [-28,21]) oval('#2a1827',u,v+3,1.2);
    }
    line(trim,7,-25,-6,18,-43);
    line('#ef9845',1,-26,-9,15,-44);
    line('#ffcc76',1.5,24,-1,24,-49,39,-56,39,-8);
    if (bounce) {
      c.save();
      path([-31,0,-31,-49,24,-49,39,-56,39,-8,24,0]);
      c.clip();
      glow(1,-13,52,42,'#ff8a36a3');
      c.restore();
    }
    if (ao) rect(vertical(-13,0,'#0e0a1800','#0c081bbb'),-31,-13,55,13);
    c.restore();
  }

  function castShadows(soft) {
    // Sample the same caster against a point or an extended source.
    const layer=surface(W,H,scale);
    const scene=c;
    c=layer;
    c.globalCompositeOperation='lighter';
    const count=soft?35:1;
    c.globalAlpha=.83/count;
    for(let i=0;i<count;i++) {
      const p=soft?Math.sin(i*2.4)*Math.sqrt(i/count):0;
      const q=soft?Math.cos(i*2.4)*Math.sqrt(i/count):0;
      poly('#04081b',21,192,81,199,56+p*23,242+q*17,-36,234+q*17);
      poly('#04081b',298,184,362,192,410+p*22,236+q*19,342+p*22,231+q*19);
      poly('#04081b',115,188,154,188,136+p*15,216+q*11,96+p*15,215+q*11);
    }
    c=scene;
    c.drawImage(layer.canvas,0,0,W,H);
  }

  function arcade(effect,on) {
    const ao=effect==='occlusion'?on:true;
    const bounce=effect==='bounce'?on:true;
    coast();
    masonry();
    paving();
    stairs(bounce,ao);
    if(effect==='shafts'&&on) rays();
    for(const [x,flip] of [[101,1],[327,-1]]) {
      pillar(x,flip,bounce);
      line('#28152a',2,x,73,x,96);
      lamp(x,110,1);
    }
    for(const x of [141,287]) {
      rect('#442032',x-12,160,24,12);
      rect('#ef9947',x-13,159,26,2);
      lamp(x,149,.74);
    }
    if(effect==='reflections'&&on) reflections();
    for(let i=0;i<690;i++) {
      rect(i%4?'#1017293a':'#f1d6b34c',rand()*W,173+rand()*85,1+rand()*9,.25+rand()*.63);
    }
    if(ao) {
      for(const x of [101,327]) glow(x,175,62,11,'#070719f5');
      rect(vertical(172,180,'#14091f99','#14091f00'),130,172,168,8);
    }
    castShadows(effect==='shadows'?on:true);
    crate(52,199,1.2,1,bounce,ao);
    crate(40,132,.77,1,bounce,ao);
    crate(133,188,.55,1,bounce,ao);
    crate(331,192,1,-1,bounce,ao);
    for(const side of [1,-1]) {
      c.save();
      c.translate(side===1?0:W,0);
      c.scale(side,1);
      for(let i=0;i<135;i++) {
        const x=rand()*95, y=rand()*45*(1-x/100);
        oval(i%3?'#0a1729':'#14283a',x,y,rand()*10,rand()*5,rand()*3);
      }
      for(let i=0;i<72;i++) {
        const x=rand()*72;
        oval(i%3?'#081324':'#163043',x,H-rand()*(1-x/74)*61,rand()*24,3+rand()*3,rand()*2-1.7);
      }
      c.restore();
    }
    const vignette=c.createRadialGradient(214,124,102,214,124,255);
    rect(stops(vignette,['#070c2000','#070c2066']),0,0,W,H);
  }

  for(const [effect,title] of Object.entries({
    reflections:'Wet reflections',shafts:'Light shafts',occlusion:'Ambient occlusion',
    bounce:'Diffuse bounce',shadows:'Shadows'
  })) pair(effect,i=>{
    arcade(effect,i===1);
    tag(title,(effect==='shadows'?['Hard','Soft']:['Off','On'])[i],i?mint:'#d7e4f5');
  });

  pair('fog',i=>{
    const view=['distance','height','local','light'][i];
    const canvas=document.querySelector('[data-view="'+view+'"] canvas');
    c.drawImage(canvas,0,0,W,239);
    tag(['Distance fog','Height fog','Local fog volume','Volumetric lighting'][i]);
  },2,239);

  // Use the lab's exact clear frame, without showing any unselected effects.
  const strength=document.querySelector('#strength');
  const setStrength=value=>{
    strength.value=value;
    strength.dispatchEvent(new Event('input'));
  };
  for (const [key,label] of [['distance','Distance fog'],['height','Height fog'],['local','Local fog volume']]) {
    pair(key,i=>{
      setStrength(i?100:0);
      c.drawImage(document.querySelector('[data-view="'+key+'"] canvas'),0,0,W,239);
      tag(label,i?'On':'Off',i?mint:'#d7e4f5');
    },1,239);
  }

  function night() {
    rect(vertical(0,172,'#0b1636','#255074','#8e8bb2'),0,0,W,174);
    for(let i=0;i<125;i++) oval('#e9f6ffab',rand()*W,rand()*110,rand()*.95);
    glow(357,44,63,63,'#66dae875');
    oval('#ffefa8',357,44,17);
    for(let j=0;j<3;j++) {
      const ridge=[0,180];
      for(let x=0;x<=W+16;x+=16) {
        const y=93+j*26+Math.sin(x*.044+j)*12-rand()*19;
        ridge.push(x,y);
      }
      poly(['#436391','#233e68','#152944'][j],...ridge,W,180);
    }
    for(let i=0;i<42;i++) {
      const x=rand()*W,y=130+rand()*37;
      for(let j=0;j<3;j++) {
        const w=5+j*3;
        poly('#0d2039',x-w,y+18+j*10,x,y+j*6,x+w,y+18+j*10);
      }
    }
    rect(vertical(120,175,'#09152a00',navy),0,120,W,55);
    rect(navy,0,174,W,82);
  }
  function ledge(x,y,w) {
    rect(vertical(y,y+52,'#283d5d',navy),x,y,w,175-y);
    for(let j=0;j<2;j++) for(let i=0;i<w-25;i+=29) {
      rect('#07152a77',x+i,y+6+15*j,27,13);
      rect('#758eb24c',x+i,y+6+15*j,27,2);
    }
    rect('#2eaa97',x,y,w,6);
    rect(mint,x,y,w,2);
    for(let i=4;i<w-5;i+=9) {
      poly('#128981',x+i,y+5,x+i+4,y+9+i%7,x+i+8,y+5);
      if(i%5<2) poly(mint,x+i-4,y,x+i-6,y-6,x+i+1,y);
    }
  }
  function jumper(x,y) {
    c.save();
    c.translate(x,y);
    c.lineJoin='round';
    c.lineCap='round';
    const suit='#071429';
    glow(0,-16,35,32,'#62ffd9a8');
    line(suit,6,-2,-12,-10,-6,-16,-8);
    line(suit,6,-2,-12,6,-10,9,-3);
    line(suit,5,-1,-22,9,-17,14,-23);
    line(suit,6,-3,-21,-13,-19,-17,-14);
    poly(suit,-5,-25,7,-23,2,-9,-10,-10);
    poly('#ff8d49',3,-25,-5,-21,-16,-25,-33,-23,-24,-29,-16,-30);
    line('#ffcc6c',2,-31,-24,-18,-29,-5,-25);
    oval(suit,5,-31,10,9.5);
    line(mint,1.5,-4,-35,2,-40,10,-39,14,-35);
    rect(mint,5,-33,10,4);
    rect('#ffffff',10,-33,3,4);
    c.restore();
  }
  function timing(buffer,miss) {
    const accent=miss?coral:mint;
    const ground=buffer?291:112;
    const delay=(miss?150:60)*(buffer?-1:1);
    const input=ground+delay*1.44;
    const start=buffer?ground-144:ground;
    const floor=buffer?136:109;
    night();
    if(buffer) ledge(266,floor,158);
    else {
      ledge(0,floor,ground);
      ledge(358,floor,66);
    }
    // X is proportional to elapsed time. The runner is shown at the
    // instant of the button press, with the resulting path ahead.
    function feet(x) {
      if(buffer) {
        if(x<=ground) return 92+44*((x-43)/(ground-43))**2;
        return miss?floor:floor-78*(1-((x-393)/102)**2);
      }
      const drop=109+.00105*(x-ground)**2;
      if(x<=input||miss) return drop;
      const t=(x-input)/(367-input);
      return 117*(1-t)+floor*t-236*t*(1-t);
    }
    const first=buffer?43:ground;
    const last=buffer?402:miss?343:367;
    function trail(from,to,color) {
      const points=[];
      for(let x=from;x<to;x++) points.push(x,feet(x));
      points.push(to,feet(to));
      c.setLineDash([5,5]);
      line(color,3,...points);
      c.setLineDash([]);
    }
    trail(first,input,'#eef5ffcd');
    trail(input,last,accent);
    const bottom=feet(input);
    line('#ccf4ffaf',1.5,ground,floor,ground,201);
    oval(white,ground,floor,5);
    oval('#16223b',ground,floor,2);
    line(accent,1.8,input,bottom,input,miss?219:168);
    if(!miss) line(accent,1.8,input,190,input,219);
    jumper(input,bottom-3);
    oval(accent,input,bottom,4);
    // Keep the ground event, validity interval and input on one time axis.
    line('#8caac5',2,16,201,404,201);
    poly('#aac3de',410,201,399,195,399,207);
    text('Time',398,188,'#d0e2f8',14,'right');
    rect('#163d42',start,193,144,16);
    rect(mint,start,199,144,4);
    for(const x of [start,start+144]) rect(mint,x-1,191,2,20);
    text('100 ms grace',start+72,186,mint,16);
    text(buffer?'Land':'Leave edge',ground+(buffer?9:-9),186,white,16,buffer?'left':'right');
    oval(navy,input,201,8);
    oval(accent,input,201,5);
    text('Press '+(delay>0?'+':'−')+Math.abs(delay)+' ms',input,239,accent,18);
    tag(buffer?'Jump buffer':'Coyote time',miss?(buffer?'Too early':'Too late'):'Accepted',accent);
  }
  pair('coyote',i=>timing(false,i===1));
  pair('buffer',i=>timing(true,i===1));
  return files;
}
main().catch(error=>{ console.error(error); process.exitCode=1; });
