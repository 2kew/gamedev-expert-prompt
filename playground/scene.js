// Pixel art is drawn on a low-resolution grid. Static layers are cached independently.
function createScene(canvas) {
  'use strict';
  const W = 480, H = 270, S = 24, base = 209;
  canvas.width = W;
  canvas.height = H;
  const ctx = canvas.getContext('2d', {alpha:false});
  ctx.imageSmoothingEnabled = false;
  let g = ctx, seed = 4981;
  function random() {
    seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
    return seed / 4294967296;
  }
  const int = n => Math.floor(random() * n);
  function box(x,y,w,h,c) {
    g.fillStyle = c;
    g.fillRect(Math.round(x),Math.round(y),Math.round(w),Math.round(h));
  }
  function line(x,y,x2,y2,c,w=1) {
    const len = Math.max(Math.abs(x2-x),Math.abs(y2-y),1);
    for (let i=0;i<=len;i++) box(x+(x2-x)*i/len,y+(y2-y)*i/len,w,w,c);
  }
  function disc(x,y,r,c) {
    for (let j=-r;j<=r;j++) {
      const dx = Math.round(Math.sqrt(r*r-j*j));
      box(x-dx,y+j,dx*2+1,1,c);
    }
  }
  function layer(width, height, draw) {
    const image = document.createElement('canvas');
    image.width = width; image.height = height;
    g = image.getContext('2d');
    draw();
    g = ctx;
    return image;
  }
  function gradient(y, height, colors) {
    const grad = g.createLinearGradient(0,y,0,y+height);
    colors.forEach((color,i) => grad.addColorStop(i/(colors.length-1),color));
    box(0,y,W,height,grad);
  }
  function star(x,y,c) {
    box(x-1,y,3,1,c); box(x,y-2,1,5,c);
  }
  function cloud(x,y,w,tone,light) {
    for (let i=0;i<Math.round(w/4);i++) {
      const u = random(), h = Math.round((.3+random()*.7) * Math.sin(u*Math.PI) * w/9);
      const dx = x+Math.floor(u*w);
      box(dx,y-h,6+int(18),h+1,tone);
      if (random()<.3) box(dx,y-h-2,7+int(8),3,tone);
    }
    box(x-10,y,w+30,2,light);
    for (let i=0;i<6;i++) box(x+int(w*1.4)-20,y+int(6)+2,4+int(25),1,light);
  }
  const sky = layer(W,H,() => {
    gradient(0,169,['#302967','#6246a2','#a761bf','#ef88ae','#ffae80','#ffe0a0']);
    for (let i=0;i<115;i++) {
      const x=int(W), y=int(101);
      if (i%22===0) star(x,y,'#fff0e1');
      else box(x,y,1,1,random()<.45?'#ffebdc':'#c698d7');
    }
    const glow = g.createRadialGradient(317,105,25,317,105,125);
    glow.addColorStop(0,'#ffb75ab0'); glow.addColorStop(1,'#fe647000');
    box(174,0,300,168,glow);
    for(let j=-42;j<=42;j++) {
      const d=Math.floor(Math.sqrt(42*42-j*j));
      if ([12,21,22,30,31,37,38,39].includes(j)) continue;
      box(317-d,105+j,d*2+1,1,j<1?'#fff5c8':j<22?'#ffe4a4':'#ffd187');
    }
    cloud(-25,67,136,'#8552ab','#bd70bb');
    cloud(39,88,119,'#cb72b1','#ff9eac');
    cloud(170,64,52,'#b069b7','#e38cbb');
    cloud(371,79,148,'#ad60ac','#f78bb2');
    cloud(348,98,83,'#e781a8','#ffbb9f');
    cloud(203,115,77,'#fa9b9c','#ffbf99');
    cloud(-12,111,65,'#ee89aa','#ffb9ab');
    for(let i=0;i<17;i++) box(int(W),100+int(44),6+int(34),1,'#ffd3af80');
    gradient(166,104,['#ffb483','#ef83a0','#a3579b','#402866']);
    for(let i=0;i<460;i++) {
      const y=int(86), x=int(500)-20;
      box(x,y+166,3+int(21),1,Math.abs(x-310)<14+y*.45?'#ffdf9c':'#ffbdb048');
    }
  });
  function pine(x,y,h,c,lit) {
    box(x-1,y-h,2,h,c);
    for(let j=0;j<6;j++) {
      const b=y-h+Math.round(h*(.23+.13*j)), r=Math.ceil(h*(.052+.018*j));
      for(let i=0;i<r;i++) {
        const start=b-r*2+i*2;
        box(x-i,start,i*2+1,Math.max(1,b-start),c);
        if (lit && i%2===1) box(x+i,start,1,2,lit);
      }
      box(x-r,b,3,1,c); box(x+r-2,b,3,1,c);
    }
  }
  function mountains(height, spread, ridge, color, accent, trees) {
    return layer(1050,270,()=>{
      let points = [...ridge];
      while(points.at(-1)[0]<1100) points.push([points.at(-1)[0]+25+int(56),height-int(spread)]);
      for (let k=0;k<points.length-1;k++) {
        const [x,y]=points[k], [end,b]=points[k+1];
        for(let j=x;j<end;j+=2) {
          const top = Math.round(y + (b-y)*(j-x)/(end-x))+int(4);
          box(j,top,2,167-top,color);
          if(b>y && j<x+(end-x)*.69) box(j,top,2,Math.min(167-top,int(7)+(end-j)*.21),accent);
          if(trees && j%4===0) pine(j,top+4,5+int(13),color);
        }
      }
    });
  }
  const far = mountains(159,63,[[0,120],[62,78],[118,137],[184,89],[243,142],[270,123],[312,156],[370,120],[420,81],[484,125]],'#b467a2','#e988a9',false);
  const mid = mountains(163,38,[[0,129],[66,109],[136,154],[174,130],[228,163],[258,147],[320,165],[357,146],[392,148],[469,96]],'#785093','#995b9c',false);
  function tower(x,y,h,w,c,accent) {
    box(x,y-h,w,h,c); box(x,y-h-4,w*.7,5,c);
    for (let j=0;j<4;j++) box(x+int(w-3),y-h-3-int(8),3,9,c);
    box(x+w-2,y-h,2,h,accent);
    box(x-2,y-h+5,w+4,3,c);
    for(let i=0;i<h-15;i+=12) {
      box(x+3,y-h+10+i,2,5,'#412f6c');
      if (random()>.5) box(x+3,y-h+10+i,1,3,'#ffbc94');
    }
  }
  const near = layer(1050,300,()=>{
    for(let i=0;i<3;i++) {
      const x=68+337*i;
      tower(x,180,68,16,'#553a7c','#99629b');
      tower(x+22,176,42,10,'#553a7c','#99629b');
      tower(x-11,180,44,10,'#553a7c','#99629b');
      box(x+7,86,1,28,'#563373');
      box(x+8,87,13,4,'#dd6895'); box(x+18,89,7,4,'#dc6995');
    }
    for(let x=0;x<1050;x+=2) {
      const h=Math.max(0,Math.cos((x-27)/71)*37+12, Math.cos((x-112)/29)*12);
      if(h<2) continue;
      box(x,181-h,2,h+4,'#4a3271');
      if(x%6===0) pine(x,185-h,9+int(21),'#4a3271');
      if(x%8===0) box(x,183+int(8),10,1,'#663c7c');
    }
  });
  // Broken basalt, sunlit turf, trailing roots and luminous little flowers.
  const land = layer(1400,400,()=>{
    for(const [index,[left,right,y]] of Motion.platforms.entries()) {
      const x=Math.round(left*S), end=Math.round(right*S), top=base-y*S;
      const depth=index>=Motion.mainCount?20:180;
      box(x,top,end-x,depth,'#1a1632');
      for (let k=x;k<end-5;) {
        const w=Math.min(8+int(18),end-k-1), len=Math.min(depth,8+int(60));
        box(k,top+4,w,len,'#2b2045');
        box(k,top+4,w,Math.min(len,8+int(15)),'#49305c');
        box(k,top+6,2,len-5,'#573564');
        for(let j=0;j<5;j++) box(k+int(w-2),top+9+int(len-8),2+int(3),int(6),'#201935');
        k+=w+1;
      }
      for(let j=x;j<end;j+=3) {
        box(j,top,3,5+int(8),'#274156');
        box(j,top,3,3+int(6),'#236065');
        box(j,top,3,2+int(3),'#46917c');
        if(random()<.13) {
          const h=12+int(31);
          box(j,top+3,1,h,'#215355');
          for(let k=0;k<h;k+=4) box(j+(int(2)?0:-2),top+k+3,3,3,k%8===0?'#236864':'#308576');
        }
        if(random()<.5) box(j,top-1-int(3),1+int(2),4,'#74b084');
        if(random()<.1) {
          const h=4+int(6);
          box(j,top-h,1,h,'#458476'); box(j-1,top-h,3,2,int(2)?'#ffd386':'#ff7b83');
        }
      }
      box(x-1,top,end-x+2,2,'#94c783');
      for(let k=x;k<end;k+=5) box(k,top,2+int(4),1,'#e4e898');
    }
  });
  const grove = layer(1400,320,()=>{
    for(const [left,right,y] of Motion.platforms.slice(0,Motion.mainCount)) {
      const top=base-y*S;
      for(let i=0;i<6;i++) {
        const x=left*S+int(51);
        pine(x,top+4,27+int(60),'#232047','#3b305b');
      }
      for(let j=left*S;j<right*S-7;j+=4) {
        if (Math.cos(j*.052) > -.28) {
          disc(j,top-1,3+int(8),'#183146');
          box(j,top-int(9),3,3,'#23515b');
        }
      }
    }
    pine(12,base,118,'#1c1938','#3e2a51');
    pine(46,base,82,'#241d40','#513050');
    pine(459,base-24,101,'#1c1938','#513050');
  });
  const palette = {X:'#211830',w:'#fff8df',s:'#c6b3ce',b:'#79618c',n:'#372b4d',d:'#15162a',c:'#65fbe7',t:'#19acac',r:'#fc5945',o:'#ffab59',p:'#a63249',y:'#ffda89'};
  const head = [
    '  XX        XX  ',
    '  XwX      XwX  ',
    '  XwwXXXXXXwwX  ',
    '  XswwwwwwwwwX  ',
    ' XswwwwwwwwwwwX ',
    ' XswwwwwwwwwwwX ',
    ' XswwwXXXXXXXXX ',
    ' XsswXddddddddX ',
    '  XswXddccddccX ',
    '  XssXddccddccX ',
    '   XbsXddddddX  ',
    '    XssXXXXXX   ',
    '     XXXXXXX    '];
  function sprite(rows,x,y) {
    rows.forEach((r,i)=>[...r].forEach((key,j)=>{if(palette[key]) box(x+j,y+i,1,1,palette[key]);}));
  }
  function hero(x,y,p,bend,t,ghost) {
    const dir=p.strike?.facing || p.face || 1;
    const airborne=Math.abs(p.vy)>.1 || p.jump;
    const run=!airborne && Math.abs(p.vx)>.2;
    const phase=Math.sin((p.stride || t*3)*3.8);
    const bounce=Math.round(bend*20)+(run?Math.round(Math.abs(phase)*2):airborne?0:Math.round(Math.sin(t*3)*.65));
    g.save(); g.translate(Math.round(x),Math.round(y)); g.scale(dir,1);
    if (ghost) g.globalAlpha = .68;
    for (const i of [-1,1]) {
      const dx=Math.round(i*(run?phase*6:airborne?5:3));
      const up=airborne?(i===1?4:1):run?Math.max(0,i*Math.cos(p.stride*3.8)*4):0;
      line(i*2-2,-11+bounce,dx-2,-5-up,'#181528',5);
      box(dx-2,-5-up,6,5,'#181528'); box(dx-1,-4-up,4,2,'#ae93ac');
      box(dx-1,-2-up,5,1,'#fff6d9');
    }
    g.translate(run?2:0,bounce);
    for(let i=0;i<19;i++) {
      const wave=Math.sin(t*8-i*.37)*1.7;
      box(-5-i,-21+wave+(run||airborne?0:i*.23),2,i>15?2:4,ghost?'#5ce7f1':'#ff6647');
      box(-5-i,-21+wave+(run||airborne?0:i*.23),2,1,ghost?'#ddffff':'#ffbc61');
    }
    sprite(['  XXXXXXXXX  ',' XswnnnnnswX ',' XswXttttXwX ',' XssXnnnnXsX ','  XXXyoyyXX  ','    XnnnX    ','   XXnnnXX   '],-7,-17);
    sprite(head,-8,-31);
    box(-6,-19,13,3,ghost?'#53dbed':'#fb563d'); box(-4,-19,10,1,ghost?'#bcfaff':'#ffad50');
    if (!p.strike) {
      line(4,-11,11,-5,'#17182c',3); line(5,-11,12,-4,'#a7c9de',1);
    }
    g.restore();
  }
  function flag(x,y,t) {
    box(x-3,y-4,7,4,'#544268'); box(x,y-38,2,35,'#30203d');
    box(x,y-38,1,34,'#d49173'); disc(x+1,y-39,2,'#ffe293');
    for(let i=0;i<20;i++) {
      const yy=y-36+Math.sin(i*.3-t*5)*1.7;
      box(x+2+i,yy,1,11-i*.34,'#c4385a');
      box(x+2+i,yy,1,8-i*.3,'#ff5947');
      box(x+2+i,yy,1,1,'#ffb355');
    }
  }
  function dummy(x,y,hit) {
    box(x-6,y-3,13,3,'#2b182d'); box(x-4,y-4,9,2,'#db8862');
    box(x-2,y-29,5,26,'#482039'); box(x-1,y-29,2,25,'#d68255');
    box(x-13,y-20,27,4,'#49253b'); box(x-12,y-20,25,2,'#e09b5b');
    for(const [r,c] of [[11,'#321e37'],[10,'#9e4d43'],[9,'#ffe3ab'],[7,'#d04047'],[5,'#fff7d2'],[3,'#ed5144']])
      disc(x,y-20,r,hit?'#fff8d4':c);
  }
  function drawTrail(trace,x,y,scale,color) {
    let prev = null;
    for(const f of trace.frames) {
      if(f.x > trace.distance) break;
      const xx=x+f.x*scale, yy=y-f.y*scale;
      if (!prev || Math.hypot(xx-prev[0],yy-prev[1]) >= 6) {
        box(xx-1,yy-1,2,2,color);
        prev = [xx,yy];
      }
    }
  }
  function render(p,c,t,preview,demo,reduced) {
    const jitter = !reduced && p.hit && !demo ? c.shake*Math.max(0,1-p.hit.age*8) : 0;
    const cx = demo ? 0 : Math.round(p.camera*S+Math.sin(t*150)*jitter);
    const cy = demo ? 0 : Math.round(p.cameraY*S+Math.sin(t*213)*jitter);
    g.drawImage(sky,0,0);
    for(const [l,f] of [[far,.12],[mid,.23],[near,.42]]) g.drawImage(l,-Math.round(cx*f),Math.round(cy*f*.48));
    if (!reduced) {
      for(let i=0;i<5;i++) {
        const x=Math.round((240+i*11+t*5)%540)-18, y=Math.round(79+Math.sin(i*2.7)*6+3*Math.sin(i+t));
        line(x-3,y-1,x,y+1,'#562f63'); line(x,y+1,x+3,y-Math.round(Math.sin(t*4+i)),'#562f63');
      }
    }
    if (demo) {
      g.drawImage(land,20,180,230,90,0,180,230,90);
      g.drawImage(land,20,180,250,90,230,180,250,90);
      const scale = Math.min(S, 385/Math.max(demo.A.frames.at(-1).x,demo.B.frames.at(-1).x),125/Math.max(demo.A.peak,demo.B.peak));
      for(const slot of ['B','A']) {
        const trace = demo[slot], f = trace.frames[Math.min(demo.tick,trace.frames.length-1)];
        const color = slot==='A'?'#d9c1ff':'#75ffde';
        drawTrail(trace,56,base-12,scale,color);
        const x=56+f.x*scale, y=base-f.y*scale;
        hero(x,y,f,f.bend,t,slot==='B');
        const tagY = y-(slot==='A'?45:59);
        box(x-6,tagY,13,11,color);
        g.font='bold 9px monospace'; g.fillStyle='#191531';g.fillText(slot,Math.round(x-2),Math.round(tagY+9));
      }
      return;
    }
    g.drawImage(grove,-cx,cy); g.drawImage(land,-cx,cy);
    for (const i of [0,1,3,5]) {
      const [,end,height]=Motion.platforms[i];
      flag((end-.8)*S-cx,base-height*S+cy,t);
    }
    Motion.targets.forEach(([x,yy],i)=>{
      dummy((x+Motion.offset(p,i))*S-cx,base-yy*S+cy,p.hit?.index===i && p.hit.age<.08);
    });
    const x=p.x*S-cx, y=base-p.y*S+cy;
    if (preview && p.floor !== null && !p.strike && Math.abs(p.vx)<.1) {
      g.save(); g.translate(Math.round(x),Math.round(y)); g.scale(p.face,1);
      drawTrail(preview,0,-12,S,'#fffce6b0'); g.restore();
    }
    if (p.floor!==null) box(x-10,y,20,2,'#122039af');
    hero(x,y,p,Motion.pose(p,c),t,false);
    if(p.strike) {
      const a=p.strike, progress=(a.age-c.startup/1000)/.125, reach=c.reach*S;
      g.save();g.translate(Math.round(x),Math.round(y)-14);g.scale(a.facing,1);
      // Bring the blade forward during wind-up and hold it on the impact frame.
      const angle = progress<0 ? -1.9*Math.min(1,-progress*4) :
        a.hit && p.hit?.age===0 ? 0 : Math.min(1,progress)*1.35;
      if(progress>=0 && progress<1) {
        for(let i=0;i<36;i++) {
          const arc=angle-i/30;
          box(Math.cos(arc)*reach,Math.sin(arc)*reach*.65,4-i*.09,4-i*.09,i<18?'#fffdd9':'#86fff4');
        }
      }
      line(4,0,Math.cos(angle)*reach,Math.sin(angle)*reach*.65,'#48738e',3);
      line(4,0,Math.cos(angle)*reach,Math.sin(angle)*reach*.65,'#d3ffff',2);
      g.restore();
    }
    if (!reduced) {
      for(let i=0;i<28;i++) {
        const x=(i*113+t*(3+i%4))%W, y=114+(i*51)%118+Math.sin(i+t)*6;
        box(x,y,1+i%2,1,'#ffeaa1b0');
      }
      if(p.landing) for(let i=0;i<9;i++) {
        const u=p.landing.elapsed*6;
        box(x+(i-4)*(2+u*6),y-u*(i%3+1)*4,3,2,'#ffe6aea0');
      }
      if(p.hit && p.hit.age<.22) {
        const i=p.hit.index, u=p.hit.age/.22;
        for(let j=0;j<12;j++) {
          const a=j*2.4;
          box(Motion.targets[i][0]*S-cx+Math.cos(a)*(12+25*u),base-Motion.targets[i][1]*S-20+cy+Math.sin(a)*(10+21*u),3,3,'#fff0ac');
        }
      }
    }
  }
  // Static field guide cover, using the same palette, terrain and sprite as the lab.
  render.cover = () => {
    g.drawImage(sky,0,0);
    for (const layer of [far,mid,near]) g.drawImage(layer,0,0);
    g.drawImage(grove,-48,0); g.drawImage(land,-48,0);
    flag(408,base-24,1.5);
    for (let i=0;i<=26;i++) {
      const u=i/26;
      box(239+133*u,base-12-24*u-264*u*(1-u),2,2,'#99ffdf');
    }
    hero(295,base-75,{vy:1,face:1},0,0.6,false);
  };
  return render;
}
